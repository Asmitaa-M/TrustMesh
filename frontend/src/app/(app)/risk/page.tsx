"use client";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Gauge } from "lucide-react";
import { Badge, Card, Empty, ErrorBox, Field, PageHeader, Select, Spinner, Stat } from "@/components/ui";
import { useGet } from "@/lib/hooks";
import { Obj } from "@/lib/api";
import { actionLabel, fmtTime, inr } from "@/lib/format";

const BAR: Record<string, string> = { LOW: "bg-ok", MEDIUM: "bg-warn", HIGH: "bg-orange-400", CRITICAL: "bg-bad" };

export default function Risk() {
  const [cat, setCat] = useState("");
  const sum = useGet("/risk/summary", 10000);
  const list = useGet<Obj[]>(`/risk/assessments${cat ? `?category=${cat}` : ""}`, 10000);
  const [open, setOpen] = useState<string | null>(null);
  if (sum.isLoading) return <Spinner />;
  if (sum.error || !sum.data) return <ErrorBox error={sum.error} retry={sum.refetch} />;
  const s = sum.data;
  return (
    <>
      <PageHeader title="Risk intelligence" sub="Every request gets a 0–100 score from transparent rules. The score can block a request or demand approval; a language model, if enabled, only helps explain it." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Assessments" value={s.total} icon={<Gauge className="h-4 w-4" />} />
        <Stat label="Average score" value={s.avg_score} icon={<Gauge className="h-4 w-4" />} />
        <Stat label="Medium" value={s.distribution.MEDIUM} icon={<Gauge className="h-4 w-4" />} tone="warn" />
        <Stat label="High" value={s.distribution.HIGH} icon={<Gauge className="h-4 w-4" />} tone="bad" />
        <Stat label="Critical" value={s.distribution.CRITICAL} icon={<Gauge className="h-4 w-4" />} tone="bad" />
      </div>
      <Card title="Average risk over time" className="mt-4">
        {s.trend.length < 2 ? <Empty title="Not enough data for a trend" body="Run a few requests, or the security lab, to build a trend." /> : (
          <div className="h-56"><ResponsiveContainer><LineChart data={s.trend}><CartesianGrid stroke="#1E2B57" vertical={false} /><XAxis dataKey="bucket" stroke="#6573A0" fontSize={11} tickLine={false} /><YAxis domain={[0, 100]} stroke="#6573A0" fontSize={11} tickLine={false} width={30} />
            <Tooltip contentStyle={{ background: "#0F1A3A", border: "1px solid #1E2B57", borderRadius: 8 }} /><Line type="monotone" dataKey="avg_score" name="Average score" stroke="#8B5CF6" strokeWidth={2} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div>
        )}
      </Card>
      <Card title="Assessments" className="mt-4" pad={false} action={<div className="w-36"><Field label=""><Select aria-label="Filter by category" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All categories</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option></Select></Field></div>}>
        {list.isLoading ? <Spinner /> : !list.data?.length ? <Empty title="No assessments" body="Scores appear after an agent makes a request." /> : (
          <ul className="divide-y divide-line/70">{list.data.map((r) => (
            <li key={r.id} className="px-4 py-3">
              <button className="flex w-full flex-wrap items-center gap-3 text-left" onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id}>
                <div className="w-32"><div className="h-2 overflow-hidden rounded bg-navy-700"><div className={`h-full ${BAR[r.category]}`} style={{ width: `${r.score}%` }} /></div><p className="mt-1 text-xs"><span className="font-bold tabular-nums">{r.score}</span> <span className="text-ink-faint">/ 100</span></p></div>
                <Badge>{r.category}</Badge><span className="text-sm font-semibold">{r.agent_name}</span><span className="text-sm text-ink-dim">{actionLabel(r.action ?? "")}{r.amount ? ` · ${inr(r.amount)}` : ""}</span>
                <span className="ml-auto text-xs text-ink-faint">{r.decision_label} · {fmtTime(r.created_at)}</span></button>
              {open === r.id && (
                <div className="mt-3 space-y-2 rounded-lg bg-navy-900/70 p-3 text-sm">
                  <p>{r.explanation} <Badge tone="mute">{r.explanation_source === "llm" ? "worded by an LLM" : "rule-based wording"}</Badge></p>
                  <p className="text-xs text-ink-faint">Recommended action: <span className="text-ink">{r.recommended_action.replace(/_/g, " ").toLowerCase()}</span></p>
                  {r.anomalies.length === 0 ? <p className="text-ink-dim">No anomalies detected.</p> : <ul className="space-y-1">{r.anomalies.map((a: Obj) => <li key={a.rule} className="flex gap-2 text-xs"><span className="w-8 shrink-0 font-bold text-warn">+{a.weight}</span><span className="text-ink-dim">{a.description}</span></li>)}</ul>}
                </div>)}
            </li>))}</ul>
        )}
      </Card>
    </>
  );
}
