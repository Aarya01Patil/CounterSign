import { MoonIcon, SunIcon } from "lucide-react";
import { MotionConfig, motion } from "motion/react";
import { StrictMode, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { Field, Loading, Mark, Problem, ToastProvider } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, onSignedOut, useApi, useHash, type Status } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Audit } from "@/pages/audit";
import { Home } from "@/pages/home";
import { Labels } from "@/pages/labels";
import { Queue } from "@/pages/queue";
import { Shadow } from "@/pages/shadow";
import "./index.css";

const saved = localStorage.getItem("theme");
document.documentElement.classList.toggle("dark", saved ? saved === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);

const NAV = [["queue", "Tickets"], ["shadow", "Shadow mode"], ["labels", "Label review"], ["audit", "Audit log"]];

type Theme = { dark: boolean; toggle: () => void };

function ThemeButton({ dark, toggle }: Theme) {
  return <button onClick={toggle} aria-label={dark ? "Use light colours" : "Use dark colours"} className="grid size-10 place-items-center rounded-lg text-[#cfe3da] hover:bg-white/10 hover:text-white">
    {dark ? <SunIcon className="size-5" /> : <MoonIcon className="size-5" />}</button>;
}

function Header({ page, status, signOut, theme }: { page: string; status: Status; signOut: () => void; theme: Theme }) {
  return (
    <header className="relative z-20 bg-pine text-white">
      <div className="mx-auto flex max-w-[1360px] flex-wrap items-center gap-x-7 px-4 sm:px-6">
        <a href="#/" aria-label="Countersign, home" className="flex items-center gap-2.5 py-3 font-heading text-xl font-extrabold"><Mark /><span className="translate-y-px">Countersign</span></a>
        <nav aria-label="Pages" className="order-3 -mx-4 flex w-screen overflow-x-auto px-2 [scrollbar-width:none] md:order-none md:mx-0 md:w-auto md:px-0">
          {NAV.map(([key, name]) => (
            <a key={key} href={`#/${key}`} aria-current={page === key ? "page" : undefined}
              className={cn("relative px-2.5 py-3 whitespace-nowrap sm:px-3.5 md:py-5", page === key ? "text-white" : "text-[#b9d4c9] hover:text-white")}>
              {name}
              {page === key && <motion.span layoutId="nav" className="absolute inset-x-2 bottom-0 h-1 rounded-t bg-sun" transition={{ type: "spring", stiffness: 420, damping: 36 }} />}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm text-[#b9d4c9]">
          <span className="hidden lg:block">Planner: <b className="font-semibold text-white">{status.planner ?? "keyword rules (no AI key)"}</b></span>
          <span className="hidden sm:block">{status.directory === "simulated" ? "Simulated company" : status.writes ? "Live test tenant" : "Test tenant, read only"}</span>
          {status.sign_in && status.user && <button onClick={signOut} className="rounded-md border border-white/30 px-2.5 py-1 text-white hover:bg-white/10">Sign out {status.user}</button>}
          <ThemeButton {...theme} />
        </div>
      </div>
    </header>
  );
}

function SignIn({ done }: { done: () => void }) {
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await api("/api/login", { code }); done(); } catch (error) { setProblem((error as Error).message); }
  };
  return (
    <form onSubmit={submit} className="panel mx-auto mt-[8vh] grid max-w-md gap-5">
      <h1 className="text-2xl">Sign in to review</h1>
      <Field label="Your approver code"><Input type="password" required autoFocus autoComplete="current-password" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
      {problem && <p role="alert" className="text-bad">{problem}</p>}
      <Button type="submit">Sign in</Button>
    </form>
  );
}

function App() {
  const [page = "", id] = useHash();
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"));
  const toggle = () => {
    document.documentElement.classList.toggle("dark", !dark);
    localStorage.setItem("theme", dark ? "light" : "dark");
    setDark(!dark);
  };
  const { data: status, setData, error, reload } = useApi<Status>("/api/status");
  useEffect(() => { onSignedOut(() => setData((s) => s && { ...s, user: null })); }, [setData]);
  useEffect(() => { if (!id) scrollTo(0, 0); }, [page, id]);
  if (error) return <div className="p-6"><Problem message={error} retry={reload} /></div>;
  if (!status) return <Loading />;
  const signOut = async () => { await api("/api/logout", {}).catch(() => {}); reload(); };
  const view = !page ? <Home signedIn={!!status.user} dark={dark} />
    : !status.user ? <SignIn done={reload} />
      : page === "shadow" ? <Shadow />
        : page === "labels" ? <Labels canReview={status.label_review} />
          : page === "audit" ? <Audit />
            : <Queue id={id} status={status} />;
  return (
    <>
      <button className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-card focus:px-4 focus:py-2"
        onClick={() => document.getElementById("main")?.focus()}>Skip to content</button>
      <Header page={page} status={status} signOut={signOut} theme={{ dark, toggle }} />
      <main id="main" tabIndex={-1} className={cn("overflow-x-clip", page && "mx-auto max-w-[1360px] p-4 sm:p-6")}>{view}</main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode><MotionConfig reducedMotion="user"><ToastProvider><App /></ToastProvider></MotionConfig></StrictMode>,
);
