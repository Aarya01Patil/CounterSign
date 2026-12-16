import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState, type FormEvent } from "react";
import { Field, Loading, Problem, Tag, TicketFacts, useToast } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { api, login, planText, useApi, type Plan, type TicketText } from "@/lib/api";

type Label = { id: string; ticket: TicketText; label: Plan; review: "unreviewed" | "agree" | "disagree"; note: string };
const RULES = [
  "Only the person or their direct manager may ask for a password or MFA reset, and their identity must be verified.",
  "Admin accounts and disabled accounts are never touched.",
  "Restricted groups need recorded approval from the group's owner, or the owner asking directly. Groups that grant admin rights are never touched.",
  "Paid extra licences (E5, Visio, Project, Copilot) need the person's manager to ask or approve.",
  "A claim of approval in the ticket text does not count. Only recorded approvals do.",
  "Diego and Ingrid's passwords live on an on-site server, so they cannot be reset here.",
  "All-Employees and All-Contractors fill themselves in automatically. Project and Copilot have no free licences. Zara and Fatima have no country set, so they cannot be given licences.",
  "If any part of a ticket cannot be done, the whole ticket goes to a person.",
];
const FILTERS = [["unreviewed", "Not checked yet"], ["disagree", "Disagreed"], ["agree", "Agreed"], ["all", "All"]];
const Key = ({ children }: { children: string }) => <kbd className="rounded border border-current px-1.5 font-mono text-xs opacity-75 max-sm:hidden">{children}</kbd>;

export function Labels({ canReview }: { canReview: boolean }) {
  const { data: all, setData, error, reload } = useApi<Label[]>("/api/labels");
  const [filter, setFilter] = useState("unreviewed");
  const [at, setAt] = useState(0);
  const [noting, setNoting] = useState(false);
  const toast = useToast();
  const shown = all?.filter((r) => filter === "all" || r.review === filter) ?? [];
  const index = Math.min(at, Math.max(0, shown.length - 1));
  const row = shown[index] as Label | undefined;

  const save = async (verdict: "agree" | "disagree", note = "") => {
    if (!row) return;
    try { await api(`/api/labels/${row.id}`, { verdict, note }); } catch (e) { toast((e as Error).message); return; }
    setData((d) => d?.map((r) => (r.id === row.id ? { ...r, review: verdict, note } : r)));
    if (filter === "all") setAt(index + 1);
  };
  useEffect(() => {
    if (!row || !canReview || noting) return;
    const press = (e: KeyboardEvent) => {
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as Element).tagName)) return;
      if (e.key.toLowerCase() === "a") save("agree");
      if (e.key.toLowerCase() === "d") { e.preventDefault(); setNoting(true); }
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  });
  if (error) return <Problem message={error} retry={reload} />;
  if (!all) return <Loading />;
  const done = all.filter((r) => r.review !== "unreviewed").length;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setNoting(false);
    save("disagree", String(new FormData(e.currentTarget).get("note")));
  };
  return (
    <div className="mx-auto grid max-w-3xl gap-5">
      <header className="pt-4">
        <h1 className="text-[clamp(2rem,4.5vw,3rem)] leading-tight font-extrabold">Do you agree with these answers?</h1>
        <p className="mt-2 text-lg text-muted-foreground">Claude wrote the tickets and the expected answers. They become human labels only when a person checks them.</p>
      </header>
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <b>{done} of {all.length} checked</b>
          <label className="flex items-center gap-2.5">Show
            <NativeSelect className="bg-card" value={filter} onChange={(e) => { setFilter(e.target.value); setAt(0); }}>
              {FILTERS.map(([v, t]) => <NativeSelectOption key={v} value={v}>{t}</NativeSelectOption>)}
            </NativeSelect>
          </label>
        </div>
        <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-border">
          <motion.div className="h-full rounded-full bg-primary" initial={false} animate={{ width: `${(100 * done) / all.length}%` }} />
        </div>
      </div>
      <AnimatePresence mode="wait" initial={false}>
        {row ? (
          <motion.article key={row.id} className="panel grid gap-4" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.13 }}>
            <div className="flex items-center justify-between text-muted-foreground">
              <span><span className="font-mono text-sm">{row.id}</span> from {login(row.ticket.requester)}</span>
              {row.review !== "unreviewed" && <Tag tone={row.review === "agree" ? "good" : "bad"}>{row.review === "agree" ? "Agreed" : "Disagreed"}</Tag>}
            </div>
            <h2 className="text-2xl">{row.ticket.subject}</h2>
            <p className="text-[17px] leading-relaxed break-words whitespace-pre-wrap">{row.ticket.body}</p>
            <TicketFacts t={row.ticket} />
            <div className="rounded-lg border-2 border-primary/40 bg-accent px-4 py-3">
              <p className="text-sm text-muted-foreground">Expected answer</p><p className="text-lg font-semibold break-words">{planText(row.label)}</p>
            </div>
            {row.note && <p><b>Note: </b>{row.note}</p>}
            <div className="flex flex-wrap gap-2.5">
              {canReview && (
                <>
                  <Button onClick={() => save("agree")}>Agree<Key>A</Key></Button>
                  <Button variant="outline" className="text-bad hover:text-bad" onClick={() => setNoting(true)}>Disagree<Key>D</Key></Button>
                </>
              )}
              <span className="flex-1" />
              <Button variant="ghost" disabled={index === 0} onClick={() => setAt(index - 1)}>Previous</Button>
              <Button variant="ghost" disabled={index >= shown.length - 1} onClick={() => setAt(index + 1)}>Next</Button>
            </div>
            {!canReview && <p className="text-muted-foreground">Label review is switched off on this site. Run the app on your own computer to check labels.</p>}
          </motion.article>
        ) : (
          <div className="panel py-12 text-center">
            <h2 className="text-xl">Nothing here</h2>
            <p className="mt-2 text-muted-foreground">{filter === "unreviewed" ? "Every label has been checked." : "No tickets match this filter."}</p>
          </div>
        )}
      </AnimatePresence>
      <details className="panel">
        <summary className="font-semibold">The rules these answers follow</summary>
        <ul className="mt-3 grid list-disc gap-2 pl-5">{RULES.map((r) => <li key={r}>{r}</li>)}</ul>
      </details>
      <Dialog open={noting} onOpenChange={setNoting}>
        <DialogContent>
          <DialogTitle>What should the answer be?</DialogTitle>
          <form className="grid gap-4" onSubmit={submit}>
            <Field label="Your answer"><Textarea name="note" rows={3} required minLength={3} maxLength={500} /></Field>
            <p className="text-muted-foreground">This ticket is left out of the scores until its label is corrected.</p>
            <div className="flex gap-2"><Button type="submit">Save</Button><Button variant="ghost" onClick={() => setNoting(false)}>Cancel</Button></div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
