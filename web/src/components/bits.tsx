// Small shared pieces, including the parts that make up a work permit.
import { CheckIcon, XIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { TicketText } from "@/lib/api";
import { login } from "@/lib/api";
import { cn } from "@/lib/utils";

export type Tone = "good" | "warn" | "bad" | "plain";
const TONES: Record<Tone, string> = {
  good: "bg-good-soft text-good", warn: "bg-warn-soft text-warn", bad: "bg-bad-soft text-bad",
  plain: "border-border bg-muted text-muted-foreground",
};
export const Tag = ({ tone = "plain", children }: { tone?: Tone; children: ReactNode }) =>
  <Badge className={cn("h-6 rounded-md px-2 font-semibold", TONES[tone])}>{children}</Badge>;

export const Mark = ({ size = 30 }: { size?: number }) => (
  <svg viewBox="0 0 32 32" width={size} height={size} aria-hidden="true">
    <rect width="32" height="32" rx="7" fill="#f7c948" />
    <path d="M8 17l5 5 11-12" fill="none" stroke="#0a3b30" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export const PermitFrame = ({ className, children, ...rest }: { className?: string; children: ReactNode; "aria-label"?: string }) => (
  <article className={cn("relative rounded-xl border bg-card shadow-[0_2px_4px_rgb(10_40_30/.06),0_18px_40px_-18px_rgb(10_40_30/.25)]", className)} {...rest}>
    <div className="hazard h-2.5 rounded-t-[11px]" />
    {children}
  </article>
);

export function Stamp({ tone = "good", children }: { tone?: Tone; children: ReactNode }) {
  const color = { good: "text-good", warn: "text-warn", bad: "text-bad", plain: "" }[tone];
  return (
    <motion.div className={cn("pointer-events-none absolute top-7 right-4 z-10 rounded-lg border-3 border-current bg-card px-3 py-1 font-heading text-lg font-extrabold sm:right-6 sm:text-xl", color)}
      initial={{ scale: 2.2, opacity: 0, rotate: -14 }} animate={{ scale: 1, opacity: 1, rotate: -7 }}
      transition={{ type: "spring", stiffness: 520, damping: 24 }}>{children}</motion.div>
  );
}

/** A name that appears as if it were being written. */
export const Signature = ({ name }: { name: string }) => (
  <span className="inline-block min-w-52 border-b-2 border-foreground/70 pr-6 pl-1">
    <motion.span className="-mx-2 inline-block px-2 pt-1 font-hand text-[34px] leading-none"
      initial={{ clipPath: "inset(-20% 100% -20% 0%)" }} animate={{ clipPath: "inset(-20% 0% -20% 0%)" }}
      transition={{ duration: 0.9, ease: [0.45, 0, 0.3, 1] }}>{name}</motion.span>
  </span>
);

export const StepNumber = ({ n, state }: { n: number; state?: "ok" | "bad" }) => (
  <span className={cn("grid size-8 shrink-0 place-items-center rounded-full border-2 font-heading font-bold transition-colors duration-300",
    !state && "border-foreground", state === "ok" && "border-good bg-good text-card", state === "bad" && "border-bad bg-bad text-card")}>
    {state === "ok" ? <CheckIcon className="size-4.5" strokeWidth={3.5} /> : state === "bad" ? <XIcon className="size-4.5" strokeWidth={3.5} /> : <span className="translate-y-px">{n}</span>}
  </span>
);

export const Check = ({ ok, children }: { ok: boolean; children: ReactNode }) => (
  <div className={cn("flex gap-2.5", ok ? "text-good" : "text-bad")}>
    {ok ? <CheckIcon className="mt-0.5 size-5 shrink-0" strokeWidth={3} /> : <XIcon className="mt-0.5 size-5 shrink-0" strokeWidth={3} />}
    <div className="min-w-0">{children}</div>
  </div>
);

export const TicketFacts = ({ t }: { t: TicketText }) => (
  <div className="flex flex-wrap gap-2">
    <Tag tone={t.identity_verified ? "good" : "plain"}>{t.identity_verified ? "Identity verified" : "Identity not verified"}</Tag>
    {t.approvals.length ? t.approvals.map((a) => <Tag key={a} tone="good">Approval recorded: {login(a)}</Tag>) : <Tag>No approvals recorded</Tag>}
  </div>
);

export const Field = ({ label, children }: { label: string; children: ReactNode }) =>
  <label className="grid gap-1.5 font-semibold [&_input]:font-normal [&_select]:font-normal [&_textarea]:font-normal">{label}{children}</label>;

export const Problem = ({ message, retry }: { message: string; retry: () => void }) => (
  <div className="panel mx-auto max-w-xl py-12 text-center" role="alert">
    <h2 className="text-xl">This page could not load</h2>
    <p className="mt-2 mb-5 text-muted-foreground">{message}</p>
    <Button onClick={retry}>Try again</Button>
  </div>
);

export const Loading = () => <p role="status" className="p-6 text-muted-foreground">Loading…</p>;

const ToastContext = createContext<(message: string) => void>(() => {});
export const useToast = () => useContext(ToastContext);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState("");
  const timer = useRef(0);
  const show = useCallback((text: string) => {
    setMessage(text);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setMessage(""), 7000);
  }, []);
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-6 z-60 flex justify-center">
        <AnimatePresence>
          {message && <motion.div key={message} className="max-w-xl rounded-lg bg-foreground px-4 py-3 text-background shadow-lg"
            initial={{ y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 12, opacity: 0 }}>{message}</motion.div>}
        </AnimatePresence>
      </div>
    </ToastContext>
  );
}
