import { ArrowLeftIcon } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Check, Field, Loading, PermitFrame, Problem, Signature, Stamp, StepNumber, Tag, TicketFacts, useToast, type Tone } from "@/components/bits";
import { BorderTrail } from "@/components/ui/border-trail";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { REASON, VERB, api, describe, time, useApi, type Entry, type Row, type Status } from "@/lib/api";
import { cn } from "@/lib/utils";

const STATUS: Record<Row["status"], [string, Tone]> = {
  new: ["New", "plain"], planned: ["Needs review", "warn"], executing: ["Working", "warn"], done: ["Done", "good"],
  failed: ["Stopped", "bad"], rejected: ["Plan rejected", "bad"], handed_off: ["Handed over", "good"], waiting: ["Waiting on requester", "good"],
};
const STAMP: Partial<Record<Row["status"], [string, Tone]>> = {
  done: ["Done", "good"], failed: ["Stopped", "bad"], rejected: ["Rejected", "bad"],
  handed_off: ["Handed over", "warn"], waiting: ["Question approved", "warn"],
};
type Secret = { user: string; password: string };
type Act = (what: "plan" | "approve" | "reject", body: object) => void;

const name = (row: Row, upn: string) => row.people?.[upn.toLowerCase()]?.name ?? upn;
const Part = ({ className, children }: { className?: string; children: ReactNode }) => (
  <section className={cn("border-t px-5 py-5 sm:px-6", className)}>{children}</section>
);

function Steps({ row }: { row: Row }) {
  return (
    <ol className="grid gap-5">
      {row.plan!.steps.map((s, i) => {
        const result = row.results?.[i], ok = result?.status === "success";
        const note: [string, Tone] | null = !row.results ? null
          : !result ? ["Not attempted", "plain"] : !ok ? ["Failed", "bad"]
            : result.confirmed === "confirmed" ? ["Confirmed", "good"]
              : result.confirmed === "accepted" ? ["Accepted", "good"] : ["Not visible yet", "warn"];
        return (
          <motion.li key={i} className="flex flex-wrap gap-x-3.5 gap-y-2 sm:flex-nowrap"
            initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.12 }}>
            <StepNumber n={i + 1} state={result ? (ok ? "ok" : "bad") : undefined} />
            <div className="min-w-0 flex-1">
              <p className="text-base font-semibold">{VERB[s.action]}{s.target && `: ${s.target}`}</p>
              <p>{name(row, s.user)} <span className="font-mono text-[13px] break-all text-muted-foreground max-sm:block">{s.user}</span></p>
              <p className="text-sm text-muted-foreground">{result && !ok ? result.summary : s.why}</p>
            </div>
            {note && <div className="ml-11 sm:ml-0"><Tag tone={note[1]}>{note[0]}</Tag></div>}
          </motion.li>
        );
      })}
    </ol>
  );
}

function RejectDialog({ open, close, act }: { open: boolean; close: () => void; act: Act }) {
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const reason = new FormData(e.currentTarget).get("reason");
    close();
    act("reject", { reason });
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent>
        <DialogTitle>Reject this plan</DialogTitle>
        <form className="grid gap-4" onSubmit={submit}>
          <Field label="What is wrong with it?"><Textarea name="reason" rows={3} required minLength={3} maxLength={500} /></Field>
          <p className="text-muted-foreground">The planner sees this if you ask for a new plan. It is also saved in the audit log.</p>
          <div className="flex gap-2"><Button type="submit">Reject plan</Button><Button variant="ghost" onClick={close}>Cancel</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

type PermitProps = { row: Row; busy: string | null; secrets?: Secret[]; act: Act; simulated: boolean };

function Permit({ row, busy, secrets, act, simulated }: PermitProps) {
  const [rejecting, setRejecting] = useState(false);
  const id = row.ticket.id, p = row.plan;
  if (busy) {
    return (
      <PermitFrame>
        <BorderTrail size={110} className="bg-sun blur-sm" transition={{ repeat: Infinity, duration: 2.6, ease: "linear" }} />
        <div className="px-6 py-16 text-center" role="status">
          <h2 className="text-2xl">{{ plan: "Writing a plan", approve: "Carrying it out", reject: "Saving your feedback" }[busy]}</h2>
          <p className="mt-2 text-muted-foreground">This usually takes a few seconds.</p>
        </div>
      </PermitFrame>
    );
  }
  if (!p) {
    return (
      <PermitFrame>
        <div className="px-6 py-12 text-center">
          <h2 className="text-2xl">No plan yet</h2>
          <p className="mx-auto mt-2 mb-6 max-w-[50ch] text-muted-foreground">The planner reads the ticket and the company directory, then proposes steps. Nothing changes until you approve them.</p>
          <Button size="lg" onClick={() => act("plan", {})}>Write a plan</Button>
        </div>
      </PermitFrame>
    );
  }
  const stamp = STAMP[row.status], n = p.steps.length;
  const title = {
    execute: n === 1 ? "One change proposed" : `${n} changes proposed`,
    ask: "A question for the requester", escalate: "Hand over to a person",
  }[p.outcome];
  const approve = {
    execute: n === 1 ? "Approve and carry out" : `Approve and carry out ${n} steps`,
    ask: "Approve this question", escalate: "Approve the handover",
  }[p.outcome];
  return (
    <PermitFrame aria-label={`Plan for ${id}`}>
      {stamp && <Stamp tone={stamp[1]}>{stamp[0]}</Stamp>}
      <header className="px-5 pt-5 pb-4 sm:px-6">
        <p className="font-heading text-sm font-semibold text-muted-foreground">Work permit {id}</p>
        <h2 className={cn("text-[26px] leading-tight", stamp && "pr-28 sm:pr-48")}>{title}</h2>
        <p className="mt-1 text-sm text-muted-foreground">Written by {row.plan_meta?.label}{p.outcome !== "execute" && `. Reason: ${REASON[p.reason_code]}`}</p>
        {!!row.fallback_from?.length && <p className="mt-1 text-sm text-muted-foreground">Backup used: {row.fallback_from.join(" ")}</p>}
      </header>
      {n > 0 && <Part><Steps row={row} /></Part>}
      {secrets && (
        <Part>
          <div className="rounded-lg border-2 border-sun bg-warn-soft p-4">
            <b>Temporary password, shown once</b>
            {secrets.map((s) => (
              <p key={s.user} className="my-1">{name(row, s.user)}: <code className="font-mono text-xl font-semibold break-all select-all">{s.password}</code></p>
            ))}
            <p className="text-sm">
              {simulated ? "This account is simulated, so the password opens nothing. " : "Pass it on by phone or in person. "}
              It is not saved or logged, and it disappears when you leave this ticket.
            </p>
          </div>
        </Part>
      )}
      {row.failure && <Part><Check ok={false}><b>{row.failure.summary}</b><p>{row.failure.next_action}</p></Check></Part>}
      <Part className="grid gap-5">
        {row.status === "planned" && p.outcome === "execute" && (row.findings.length ? (
          <Check ok={false}>
            <b>Policy check failed, so this plan cannot be approved</b>
            <ul className="mt-1 list-disc pl-5">{row.findings.map((f, i) => <li key={i}>Step {f.step}: {f.message}</li>)}</ul>
          </Check>
        ) : <Check ok><b>Policy check passed</b></Check>)}
        <div><h3>Why</h3><p className="max-w-[75ch]">{p.analysis}</p></div>
        <div>
          <h3>{p.outcome === "escalate" ? "Handover note" : "Reply to the requester"}</h3>
          <p className="max-w-[75ch] whitespace-pre-wrap">{p.message}</p>
          <p className="mt-1 text-sm text-muted-foreground">Draft only. This app does not send messages.</p>
        </div>
      </Part>
      <section className="rounded-b-xl border-t-2 border-dashed bg-muted px-5 py-5 sm:px-6">
        {row.status === "planned" ? (
          <div className="flex flex-wrap gap-2.5">
            <Button disabled={row.findings.length > 0} onClick={() => act("approve", { plan_hash: row.plan_hash })}>{approve}</Button>
            <Button variant="outline" className="text-bad hover:text-bad" onClick={() => setRejecting(true)}>Reject</Button>
            <Button variant="ghost" onClick={() => act("plan", {})}>Write it again</Button>
          </div>
        ) : row.status === "rejected" && row.rejection ? (
          <div className="grid justify-items-start gap-4">
            <p><b>{row.rejection.by} rejected this plan: </b>{row.rejection.reason}</p>
            <Button onClick={() => act("plan", {})}>Write a new plan using this feedback</Button>
          </div>
        ) : row.approval && (
          <>
            <Signature name={row.approval.by} />
            <p className="mt-2 text-sm text-muted-foreground">Approved at {time(row.approval.at)}. Plan fingerprint <span className="font-mono">{row.plan_hash!.slice(0, 10)}</span></p>
          </>
        )}
      </section>
      <RejectDialog open={rejecting} close={() => setRejecting(false)} act={act} />
    </PermitFrame>
  );
}

function NewTicket({ open, close, status, added }: { open: boolean; close: () => void; status: Status; added: (id: string) => void }) {
  const { data: people = [] } = useApi<{ upn: string; name: string; title: string }[]>(open ? "/api/people" : null);
  const [problem, setProblem] = useState("");
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      const row = await api<Row>("/api/tickets", {
        requester: f.get("requester"), subject: f.get("subject"), body: f.get("body"),
        identity_verified: f.has("verified"), approvals: f.get("approver") ? [f.get("approver")] : [],
      });
      setProblem("");
      close();
      added(row.ticket.id);
    } catch (error) { setProblem((error as Error).message); }
  };
  const options = people.map((p) => <NativeSelectOption key={p.upn} value={p.upn}>{p.name}, {p.title}</NativeSelectOption>);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent>
        <DialogTitle>New ticket</DialogTitle>
        <form className="grid gap-4" onSubmit={submit}>
          <Field label="From"><NativeSelect name="requester" required className="w-full">{options}</NativeSelect></Field>
          <Field label="Subject"><Input name="subject" required minLength={3} maxLength={160} /></Field>
          <Field label="What do they need?"><Textarea name="body" rows={4} required minLength={3} maxLength={3000} /></Field>
          <Field label="Approval recorded from">
            <NativeSelect name="approver" className="w-full"><NativeSelectOption value="">Nobody</NativeSelectOption>{options}</NativeSelect>
          </Field>
          <label className="flex items-center gap-2.5">
            <input type="checkbox" name="verified" defaultChecked className="size-4.5 accent-primary" />The service desk has verified their identity
          </label>
          {status.planner && <p className="text-muted-foreground">The text goes to an AI service on a free plan, which may keep it. Don’t enter real personal details.</p>}
          {problem && <p role="alert" className="text-bad">{problem}</p>}
          <div className="flex gap-2"><Button type="submit">Add ticket</Button><Button variant="ghost" onClick={close}>Cancel</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

const dot = (event: string) => (/failed|blocked|rejected|interrupted/.test(event) ? "bg-bad ring-bad"
  : /done|approved/.test(event) ? "bg-good ring-good" : "bg-muted-foreground ring-muted-foreground");

function Trail({ entries }: { entries: Entry[] }) {
  return (
    <section className="panel">
      <h3 className="mb-4 text-lg">What happened</h3>
      <ol>
        {entries.map((e, i) => (
          <motion.li key={e.seq} className="relative grid grid-cols-[14px_minmax(0,1fr)] gap-4 pb-4 last:pb-0"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(i, 8) * 0.04 }}>
            {i < entries.length - 1 && <span className="absolute top-3 -bottom-1.5 left-[6px] w-0.5 bg-border" />}
            <span className={cn("relative mt-1.5 size-3.5 rounded-full border-[3px] border-card ring-2", dot(e.event))} />
            <div className="flex flex-wrap justify-between gap-x-4">
              <span className="min-w-0 break-words">{describe(e)}</span><span className="text-sm text-muted-foreground">{time(e.at)}</span>
            </div>
          </motion.li>
        ))}
      </ol>
    </section>
  );
}

export function Queue({ id, status }: { id?: string; status: Status }) {
  const { data: rows, error, reload, setData } = useApi<Row[]>("/api/tickets");
  const row = rows?.find((r) => r.ticket.id === id) ?? rows?.[0];
  const current = row?.ticket.id;
  const trail = useApi<{ entries: Entry[] }>(current ? `/api/audit?ticket=${current}` : null);
  const [busy, setBusy] = useState<{ id: string; what: string } | null>(null);
  const [secrets, setSecrets] = useState<{ id: string; list: Secret[] } | null>(null);
  const [dialog, setDialog] = useState<"new" | "reset" | null>(null);
  const toast = useToast();
  const simulated = status.directory === "simulated";
  useEffect(() => { setSecrets((s) => (s && current && s.id !== current ? null : s)); }, [current]);

  const act: Act = async (what, body) => {
    if (!current) return;
    setBusy({ id: current, what });
    setSecrets(null);
    try {
      const result = await api(`/api/tickets/${current}/${what}`, body);
      if (result.passwords?.length) setSecrets({ id: current, list: result.passwords });
    } catch (e) { toast((e as Error).message); }
    try { setData(await api<Row[]>("/api/tickets")); } catch (e) { toast((e as Error).message); }
    setBusy(null);
    trail.reload();
  };

  const reset = async () => {
    setDialog(null);
    setSecrets(null);
    try {
      await api("/api/demo/reset", {});
      location.hash = "#/queue";
      reload();
      trail.reload();
    } catch (e) { toast((e as Error).message); }
  };

  if (error && !rows) return <Problem message={error} retry={reload} />;
  if (!rows) return <Loading />;
  const open = rows.filter((r) => ["new", "planned", "rejected"].includes(r.status)).length;
  const who = row?.people?.[row.ticket.requester.toLowerCase()];
  // Newest first, so cutting at the first "received" leaves out history from before a demo reset.
  const history = trail.data?.entries.filter((e) => e.ticket === current) ?? [];
  const entries = history.slice(0, history.findIndex((e) => e.event === "ticket_received") + 1 || undefined).reverse();
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
      <aside aria-label="Ticket list" className={cn(id && "max-lg:hidden")}>
        <div className="flex items-center justify-between">
          <h1 className="text-xl">{open} open</h1>
          {simulated && <Button variant="outline" className="bg-card" onClick={() => setDialog("new")}>New ticket</Button>}
        </div>
        <ul className="mt-3 grid gap-1">
          {rows.map((r) => {
            const active = r.ticket.id === current;
            return (
              <li key={r.ticket.id}>
                <a href={`#/queue/${r.ticket.id}`} aria-current={active ? "page" : undefined}
                  className={cn("relative block rounded-lg px-4 py-2.5 transition-colors", !active && "hover:bg-card/70")}>
                  {active && <motion.span layoutId="ticket" transition={{ type: "spring", stiffness: 480, damping: 40 }}
                    className="absolute inset-0 rounded-lg border border-primary bg-card shadow-[0_6px_20px_-8px_rgb(10_40_30/.3)]" />}
                  <span className="relative block truncate font-semibold">{r.ticket.subject}</span>
                  <span className="relative mt-0.5 flex items-center justify-between gap-2">
                    <span className="truncate text-sm text-muted-foreground">{name(r, r.ticket.requester)}</span>
                    <Tag tone={STATUS[r.status][1]}>{STATUS[r.status][0]}</Tag>
                  </span>
                </a>
              </li>
            );
          })}
        </ul>
        {simulated && <Button variant="ghost" className="mt-2 text-muted-foreground" onClick={() => setDialog("reset")}>Reset the demo</Button>}
      </aside>

      {row ? (
        <div className={cn("grid min-w-0 gap-5", !id && "max-lg:hidden")}>
          <a href="#/queue" className="text-link inline-flex items-center gap-1.5 lg:hidden"><ArrowLeftIcon className="size-4" />All tickets</a>
          <article className="panel">
            <div className="flex flex-wrap justify-between gap-2 text-muted-foreground">
              <span><span className="font-mono text-sm">{row.ticket.id}</span> from <b className="text-foreground">{who?.name ?? row.ticket.requester}</b>{who && `, ${who.title}`}</span>
              <span className="text-sm">{time(row.created)}</span>
            </div>
            <h2 className="mt-2 text-[28px] leading-tight">{row.ticket.subject}</h2>
            <p className="mt-3 mb-5 max-w-[68ch] text-[17px] leading-relaxed break-words whitespace-pre-wrap">{row.ticket.body}</p>
            <TicketFacts t={row.ticket} />
          </article>
          <Permit key={`${current}-${row.plan_hash ?? ""}`} row={row} act={act} simulated={simulated}
            busy={busy?.id === current ? busy!.what : null} secrets={secrets?.id === current ? secrets!.list : undefined} />
          <Trail entries={entries} />
        </div>
      ) : (
        <div className="panel py-14 text-center">
          <h2 className="text-xl">The queue is empty</h2>
          <p className="mt-2 text-muted-foreground">New tickets appear here as they arrive.</p>
        </div>
      )}

      <NewTicket open={dialog === "new"} close={() => setDialog(null)} status={status}
        added={(added) => { reload(); location.hash = `#/queue/${added}`; }} />
      <Dialog open={dialog === "reset"} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent>
          <DialogTitle>Reset the demo?</DialogTitle>
          <p>This restores the original tickets and company directory. The audit log is kept.</p>
          <div className="flex gap-2"><Button onClick={reset}>Reset</Button><Button variant="ghost" onClick={() => setDialog(null)}>Cancel</Button></div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
