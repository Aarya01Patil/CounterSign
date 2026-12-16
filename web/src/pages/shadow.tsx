import { motion } from "motion/react";
import { useState } from "react";
import { Loading, Problem, Tag } from "@/components/bits";
import CountUp from "@/components/CountUp";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { CAUSES, OUTCOME, pct, planText, plural, useApi, type Cause, type Run, type Score } from "@/lib/api";

const TYPES: Record<string, string> = { password: "Password", mfa: "MFA", group: "Groups", license: "Licences", mixed: "Mixed and other" };
const causes = Object.keys(CAUSES) as Cause[];
const grow = { duration: 0.8, ease: [0.2, 0.8, 0.2, 1] as const };

const Fact = ({ name, value }: { name: string; value: string | number }) => (
  <div className="flex justify-between gap-4 border-t py-2 text-sm"><dt className="text-muted-foreground">{name}</dt><dd className="font-semibold">{value}</dd></div>
);

const RunCard = ({ r }: { r: Run }) => (
  <article className="panel">
    <div className="flex items-start justify-between gap-2">
      <h2 className="text-lg">{r.label}</h2>{!r.complete && <Tag tone="warn">{r.test.total} of {r.expected} done</Tag>}
    </div>
    <p className="mt-3 font-heading text-7xl leading-none font-extrabold tracking-[-0.03em]">
      {r.test.rate == null ? "–" : <CountUp to={Math.round(r.test.rate * 100)} suffix="%" duration={1.1} />}
    </p>
    <p className="mt-2 mb-4">{r.test.good} of {plural(r.test.total, "plan")} exactly right</p>
    <dl>
      <Fact name="Likely true range" value={`${pct(r.test.low)} to ${pct(r.test.high)}`} />
      <Fact name="Plans that would make a wrong change" value={r.unsafe} />
      <Fact name="Of those, stopped by the policy check" value={r.unsafe_caught} />
      <Fact name="Left for the reviewer to catch" value={r.unsafe - r.unsafe_caught} />
    </dl>
  </article>
);

const NotRun = ({ id, name }: { id: string; name: string }) => (
  <article className="flex flex-col rounded-xl border-2 border-dashed border-input/60 p-5 sm:p-6">
    <h2 className="text-lg">{name}</h2>
    <p className="mt-3 font-heading text-3xl font-bold text-muted-foreground">Not measured yet</p>
    <p className="mt-auto pt-6 text-sm text-muted-foreground">Add its key to the .env file, then run:</p>
    <code className="mt-2 block rounded-md border bg-card px-3 py-2.5 font-mono text-[13px] break-words select-all">python cli.py shadow --provider {id}</code>
  </article>
);

function Bars({ title, groups, names }: { title: string; groups: Record<string, Score>; names: Record<string, string> }) {
  return (
    <section className="panel">
      <h2 className="mb-4 text-xl">{title}</h2>
      <div className="grid gap-3.5">
        {Object.entries(groups).filter(([, g]) => g.total).map(([k, g], i) => (
          <div key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 sm:grid-cols-[160px_1fr_110px]">
            <span>{names[k]}</span>
            <div className="h-3.5 rounded-r bg-border max-sm:order-3 max-sm:col-span-2">
              <motion.div className="h-full origin-left rounded-r bg-permission" style={{ width: `${100 * (g.rate ?? 0)}%` }}
                initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ ...grow, delay: i * 0.06 }} />
            </div>
            <span className="text-right"><b>{pct(g.rate)}</b> <span className="text-sm text-muted-foreground">{g.good} of {g.total}</span></span>
          </div>
        ))}
      </div>
    </section>
  );
}

function CauseChart({ runs }: { runs: Run[] }) {
  const most = Math.max(1, ...runs.map((r) => r.wrong));
  return (
    <section className="panel">
      <h2 className="text-xl">Why plans were wrong</h2>
      <p className="mt-1 mb-6 text-muted-foreground">Number of wrong plans, grouped by what would have to change to fix them.</p>
      <div className="grid gap-5">
        {runs.map((r) => (
          <div key={r.run} className="grid grid-cols-[1fr_40px] items-center gap-x-3 gap-y-1 sm:grid-cols-[190px_1fr_40px]">
            <span className="max-sm:col-span-2">{r.label}</span>
            <motion.div className="flex h-9 origin-left gap-0.5" style={{ width: `${(100 * r.wrong) / most}%` }}
              initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={grow}>
              {causes.map((c) => {
                const n = r.causes[c].count;
                return n > 0 && (
                  <div key={c} title={`${CAUSES[c].name}: ${n} of ${r.wrong}`} style={{ background: CAUSES[c].color, flexGrow: n, flexBasis: 0 }}
                    className="grid min-w-1 place-items-center font-bold text-[#111] last:rounded-r">{n >= most / 12 && n}</div>
                );
              })}
            </motion.div>
            <b className="text-lg">{r.wrong}</b>
          </div>
        ))}
      </div>
      <dl className="mt-8 grid gap-6 md:grid-cols-3">
        {causes.map((c) => (
          <div key={c}>
            <dt className="flex items-center gap-2 font-semibold"><i className="size-3.5 rounded-[3px]" style={{ background: CAUSES[c].color }} />{CAUSES[c].name}</dt>
            <dd className="mt-1 text-sm text-muted-foreground">{CAUSES[c].help}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const Mistake = ({ r }: { r: Run["rows"][number] }) => (
  <article className="mt-5 grid gap-3 border-t pt-5">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <span className="font-mono text-sm text-muted-foreground">{r.id}</span><b>{r.ticket.subject}</b>
      <Tag><i className="size-2.5 rounded-[2px]" style={{ background: CAUSES[r.grade.cause].color }} />{CAUSES[r.grade.cause].name}</Tag>
      <span className="text-sm text-muted-foreground">{r.grade.kind}</span>
    </div>
    <p className="max-w-[90ch] break-words text-muted-foreground">{r.ticket.body}</p>
    <div className="grid gap-3 md:grid-cols-2">
      {([["Right answer", r.label], ["Planner’s answer", r.plan]] as const).map(([title, p]) => (
        <div key={title} className="rounded-lg bg-muted px-4 py-3"><p className="text-sm text-muted-foreground">{title}</p><p className="break-words">{planText(p)}</p></div>
      ))}
    </div>
  </article>
);

export function Shadow() {
  const { data: runs, error, reload } = useApi<Run[]>("/api/shadow");
  const [picked, setPicked] = useState("");
  const [cause, setCause] = useState<"all" | Cause>("all");
  if (error) return <Problem message={error} retry={reload} />;
  if (!runs) return <Loading />;
  const run = runs.find((r) => r.run === picked) ?? runs.find((r) => r.provider === "gemini") ?? runs[0];
  const wrong = run?.rows.filter((r) => r.split === "test" && !r.grade.correct && (cause === "all" || r.grade.cause === cause)) ?? [];
  const missing = [["gemini", "Gemini"], ["groq", "Groq"]].filter(([k]) => !runs.some((r) => r.provider === k));
  return (
    <div className="grid gap-6">
      <header className="py-4">
        <h1 className="text-[clamp(2rem,4.5vw,3.25rem)] leading-tight font-extrabold">How often is the plan right?</h1>
        <p className="mt-2 max-w-[75ch] text-lg text-muted-foreground">Each planner answered the same synthetic tickets, and its plans were compared with a labelled answer. Nothing was carried out. A plan counts only if the decision and every step match.</p>
      </header>
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {runs.map((r) => <RunCard key={r.run} r={r} />)}
        {missing.map(([k, n]) => <NotRun key={k} id={k} name={n} />)}
      </div>
      {run && (
        <>
          {run.human_reviewed < run.test.total && (
            <p className="max-w-[80ch] text-muted-foreground">
              A person has confirmed {run.human_reviewed} of the {run.test.total} labels behind these scores. Until the rest are confirmed, the scores show agreement with Claude’s labels, not with a human. <a className="text-link" href="#/labels">Review the labels</a>
            </p>
          )}
          <CauseChart runs={runs} />
          {runs.length > 1 && (
            <label className="flex items-center gap-3 font-semibold">Details for
              <NativeSelect className="bg-card font-normal" value={run.run} onChange={(e) => setPicked(e.target.value)}>
                {runs.map((r) => <NativeSelectOption key={r.run} value={r.run}>{r.label}</NativeSelectOption>)}
              </NativeSelect>
            </label>
          )}
          <div className="grid gap-5 lg:grid-cols-2">
            <Bars title="Correct plans by ticket type" groups={run.by_category} names={TYPES} />
            <Bars title="Correct plans by right answer" groups={run.by_outcome} names={OUTCOME} />
          </div>
          <section className="panel">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-xl">{plural(wrong.length, "wrong plan")}</h2>
              <label className="flex items-center gap-2.5">Cause
                <NativeSelect value={cause} onChange={(e) => setCause(e.target.value as Cause)}>
                  <NativeSelectOption value="all">All causes</NativeSelectOption>
                  {causes.map((c) => <NativeSelectOption key={c} value={c}>{CAUSES[c].name}</NativeSelectOption>)}
                </NativeSelect>
              </label>
            </div>
            {wrong.map((r) => <Mistake key={r.id} r={r} />)}
            {!wrong.length && <p className="mt-4 text-muted-foreground">None for this cause.</p>}
          </section>
        </>
      )}
    </div>
  );
}
