import { DownloadIcon } from "lucide-react";
import { Check, Loading, Problem } from "@/components/bits";
import { buttonVariants } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { describe, useApi, type Entry } from "@/lib/api";
import { cn } from "@/lib/utils";

const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

export function Audit() {
  const { data, error, reload } = useApi<{ entries: Entry[]; check: { ok: boolean; entries: number; broken_at: number } }>("/api/audit");
  if (error) return <Problem message={error} retry={reload} />;
  if (!data) return <Loading />;
  const { entries, check } = data;
  return (
    <div className="grid min-w-0 gap-5">
      <header className="flex flex-wrap items-center justify-between gap-4 pt-4">
        <h1 className="text-[clamp(2rem,4.5vw,3rem)] leading-tight font-extrabold">Audit log</h1>
        <a href="/api/audit/export" className={cn(buttonVariants({ variant: "outline" }), "bg-card")}><DownloadIcon />Download</a>
      </header>
      <div className={cn("rounded-xl p-5", check.ok ? "bg-good-soft" : "bg-bad-soft")}>
        <Check ok={check.ok}>
          <b className="text-lg">{check.ok ? `All ${check.entries} entries are intact` : `The log was altered at entry ${check.broken_at}`}</b>
          <p className="text-foreground">Each entry carries a fingerprint of the one before it, so editing or removing an earlier entry shows up here.</p>
        </Check>
      </div>
      <div className="min-w-0 rounded-xl border bg-card p-2 sm:p-4">
        <Table>
          <TableHeader>
            <TableRow>{["#", "When", "Ticket", "What happened", "Fingerprint"].map((t) => <TableHead key={t}>{t}</TableHead>)}</TableRow>
          </TableHeader>
          <TableBody>
            {entries.map((e) => (
              <TableRow key={e.seq}>
                <TableCell className="text-muted-foreground">{e.seq}</TableCell>
                <TableCell>{when(e.at)}</TableCell>
                <TableCell>{e.ticket ? <a className="text-link" href={`#/queue/${e.ticket}`}>{e.ticket}</a> : "–"}</TableCell>
                <TableCell className="min-w-64 whitespace-normal">{describe(e)}</TableCell>
                <TableCell className="font-mono text-[13px] text-muted-foreground">{e.hash.slice(0, 10)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
