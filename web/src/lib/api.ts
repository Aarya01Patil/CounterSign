import { useEffect, useState } from "react";

export type Step = { action: string; user: string; target: string; why?: string };
export type Plan = { outcome: "execute" | "ask" | "escalate"; reason_code: string; steps: Step[]; analysis: string; message: string };
export type TicketText = { id: string; requester: string; subject: string; body: string; identity_verified: boolean; approvals: string[] };
export type Result = { step: number; status: string; summary: string; next_action: string; confirmed?: string };
export type Row = {
  status: "new" | "planned" | "executing" | "done" | "failed" | "rejected" | "handed_off" | "waiting";
  ticket: TicketText; created: string; people?: Record<string, { name: string; title: string; dept: string }>;
  plan?: Plan; plan_hash?: string; plan_meta?: { label: string }; findings: { step: number; message: string }[]; fallback_from?: string[];
  rejection?: { reason: string; by: string; at: string }; approval?: { by: string; at: string };
  results?: Result[]; failure?: { summary: string; next_action: string };
};
export type Entry = { seq: number; at: string; actor: string; event: string; ticket: string | null; detail: Record<string, any>; hash: string };
export type Score = { good: number; total: number; rate: number | null; low: number; high: number };
export type Cause = "permission" | "reasoning" | "missing_capability";
export type Run = {
  run: string; label: string; provider: string; complete: boolean; expected: number; test: Score; human_reviewed: number;
  by_category: Record<string, Score>; by_outcome: Record<string, Score>; wrong: number; unsafe: number; unsafe_caught: number;
  causes: Record<Cause, { count: number }>;
  rows: { id: string; split: string; ticket: TicketText; label: Plan; plan: Plan | null; grade: { correct: boolean; cause: Cause; kind: string } }[];
};
export type Status = { directory: string; writes: boolean; planner: string | null; backup: string | null; sign_in: boolean; user: string | null; label_review: boolean };

let signedOut = () => {};
export const onSignedOut = (fn: () => void) => { signedOut = fn; };

export async function api<T = any>(path: string, body?: unknown): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Could not reach the app. Check that it is still running.");
  }
  const data: any = await reply.json().catch(() => ({}));
  if (reply.status === 401 && path !== "/api/login") signedOut();
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Please check what you entered and try again.");
  return data;
}

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then((d) => { if (live) { setData(d); setError(""); } }, (e) => live && setError(e.message));
    return () => { live = false; };
  }, [path, version]);
  return { data, setData, error, reload: () => setVersion((v) => v + 1) };
}

export function useHash() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const change = () => setHash(location.hash);
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  return hash.split("/").slice(1);
}

export const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
export const pct = (x: number | null | undefined) => (x == null ? "–" : `${Math.round(x * 100)}%`);
export const login = (upn: string) => upn.split("@")[0];
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export const VERB: Record<string, string> = {
  reset_password: "Reset password", reset_mfa: "Reset sign-in methods (MFA)", add_to_group: "Add to group",
  remove_from_group: "Remove from group", assign_license: "Give licence", remove_license: "Remove licence",
};
export const OUTCOME: Record<string, string> = { execute: "Go ahead", ask: "Ask a question first", escalate: "Hand over to a person" };
export const REASON: Record<string, string> = { none: "", needs_info: "more information needed", permission: "not allowed", missing_capability: "no action can do this" };
export const CAUSES: Record<Cause, { name: string; color: string; help: string }> = {
  permission: { name: "Permission", color: "var(--permission)", help: "The request was not allowed and the planner missed that. Clarify or change who may do what." },
  reasoning: { name: "Reasoning", color: "var(--reasoning)", help: "It had every fact and action it needed and still chose wrongly. Improve the prompt, facts or model." },
  missing_capability: { name: "Missing capability", color: "var(--missing)", help: "No action could do the job and the planner missed that. Build the action or teach it the limit." },
};

export const planText = (p: Plan | null) => !p ? "The model did not give a usable plan."
  : p.outcome === "execute" ? p.steps.map((s) => `${VERB[s.action]}${s.target ? ` ${s.target}` : ""} for ${login(s.user)}`).join("; ")
    : `${OUTCOME[p.outcome]}: ${REASON[p.reason_code]}`;

const EVENT: Record<string, (d: Record<string, any>, actor: string) => string> = {
  ticket_received: () => "Ticket received",
  plan_written: (d, a) => `Plan written by ${a}${d.blocked_by_policy?.length ? ", blocked by policy" : ""}`,
  planning_failed: (d, a) => `${a} could not write a plan. ${d.problem}`,
  plan_approved: (_, a) => `Approved by ${a}`,
  plan_rejected: (d, a) => `Rejected by ${a}: ${d.reason}`,
  approval_blocked: (d) => `Approval blocked by policy. ${d.reasons.join(" ")}`,
  step_started: (d) => `Step ${d.step} started: ${VERB[d.action]}${d.target ? ` ${d.target}` : ""} for ${login(d.user)}`,
  step_done: (d) => d.summary,
  step_failed: (d) => `Step failed. ${d.summary}`,
  ticket_done: () => "All steps finished",
  ticket_failed: (d) => `Stopped after ${d.steps_completed} of ${d.steps} steps`,
  interrupted: () => "The app stopped part way. Outcome unknown",
  signed_in: (_, a) => `${a} signed in`,
  demo_reset: (_, a) => `${a} reset the demo`,
};
export const describe = (e: Entry) => EVENT[e.event]?.(e.detail, e.actor) ?? e.event;
