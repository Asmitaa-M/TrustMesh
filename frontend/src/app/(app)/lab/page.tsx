"use client";
import { useEffect, useState } from "react";
import { CheckCircle2, FlaskConical, Play, XCircle } from "lucide-react";
import Trace from "@/components/Trace";
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner, useFeedback } from "@/components/ui";
import { useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { useQueryClient } from "@tanstack/react-query";

export default function Lab() {
  const list = useGet<Obj[]>("/demo/scenarios");
  const qc = useQueryClient(); const { toast } = useFeedback();
  const [results, setResults] = useState<Record<number, Obj>>({});
  const [running, setRunning] = useState<number | "all" | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => { if (list.data && !open) setOpen(null); }, [list.data, open]);

  const run = async (id: number) => {
    setRunning(id);
    try { const r = await api<Obj>(`/demo/scenarios/${id}/run`, { body: {} }); setResults((p) => ({ ...p, [id]: r })); setOpen(id); }
    catch (e) { toast("bad", (e as Error).message); } finally { setRunning(null); qc.invalidateQueries(); }
  };
  const runAll = async () => {
    setRunning("all");
    try {
      const r = await api<{ passed: number; total: number; results: Obj[] }>("/demo/scenarios/run-all", { body: {} });
      setResults(Object.fromEntries(r.results.map((x) => [x.id, x]))); toast(r.passed === r.total ? "ok" : "bad", `${r.passed} of ${r.total} scenarios behaved as expected`);
    } catch (e) { toast("bad", (e as Error).message); } finally { setRunning(null); qc.invalidateQueries(); }
  };
  if (list.isLoading) return <Spinner />;
  if (list.error || !list.data) return <ErrorBox error={list.error} retry={list.refetch} />;
  const done = Object.values(results);
  return (
    <>
      <PageHeader title="Security lab" sub="Eight attacks and edge cases, run through the real services and smart contracts. Each shows what was expected, what actually happened, and the full trace."
        action={<Button onClick={runAll} loading={running === "all"}><Play className="h-4 w-4" />Run all 8</Button>} />
      <p className="mb-4 rounded-lg border border-warn/30 bg-warn/5 p-3 text-sm text-ink-dim">The lab creates the demo agents if needed, and before each scenario it revokes your booking agent&apos;s earlier permissions so every run starts clean. Bookings stay simulated.</p>
      {done.length > 0 && <div className="mb-4 flex items-center gap-2 text-sm"><Badge tone={done.every((d) => d.passed) ? "ok" : "bad"}>{done.filter((d) => d.passed).length} of {done.length} passed</Badge></div>}
      <div className="space-y-3">{list.data.map((s) => {
        const r = results[s.id];
        return (
          <Card key={s.id}>
            <div className="flex flex-wrap items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-700"><FlaskConical className="h-4 w-4 text-brand-cyan" /></span>
              <div className="min-w-[200px] flex-1"><p className="font-semibold">Test {s.id}: {s.name}</p><p className="text-sm text-ink-dim">{s.desc}</p></div>
              {r && (r.passed ? <Badge tone="ok">passed</Badge> : <Badge tone="bad">failed</Badge>)}
              <Button variant="subtle" onClick={() => run(s.id)} loading={running === s.id} disabled={running !== null}>Run test</Button>
            </div>
            <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2"><div><span className="text-ink-faint">Expected: </span>{s.expected}</div>{r && <div className="flex items-start gap-1.5"><span className="text-ink-faint">Actual:</span>{r.passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-bad" />}<b>{r.actual}</b></div>}</div>
            {r && <p className="mt-1 text-sm text-ink-dim">{r.notes}</p>}
            {r && <><button className="mt-2 text-sm font-medium text-brand-cyan hover:underline" onClick={() => setOpen(open === s.id ? null : s.id)}>{open === s.id ? "Hide trace" : "Show trace"}</button>{open === s.id && <div className="mt-3"><Trace steps={r.steps} /></div>}</>}
          </Card>);
      })}</div>
    </>
  );
}
