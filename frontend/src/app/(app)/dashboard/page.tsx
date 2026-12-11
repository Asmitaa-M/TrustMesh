"use client";
import Link from "next/link";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Bot, ClipboardCheck, Link2, ShieldCheck, ShieldX, TimerReset, UserCheck, Siren } from "lucide-react";
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, Stat } from "@/components/ui";
import { useGet, useNow } from "@/lib/hooks";
import { countdown, fmtTime, actionLabel, inr } from "@/lib/format";
import { Obj } from "@/lib/api";

const COLORS: Record<string, string> = { LOW: "#34D399", MEDIUM: "#FBBF24", HIGH: "#FB923C", CRITICAL: "#F87171" };

export default function Dashboard() {
  const { data: d, error, isLoading, refetch } = useGet("/dashboard/stats", 10000);
  const now = useNow();
  if (isLoading) return <Spinner />;
  if (error || !d) return <ErrorBox error={error} retry={refetch} />;
  const dist = Object.entries(d.risk_distribution as Record<string, number>).map(([k, v]) => ({ name: k, value: v }));
  const hasRisk = dist.some((x) => x.value > 0);
  return (
    <>
      <PageHeader title="Dashboard" sub="Your agents, what they may do, and what needs your attention." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Registered agents" value={d.agents_total} icon={<Bot className="h-4 w-4" />} />
        <Stat label="Verified agents" value={d.agents_verified} icon={<UserCheck className="h-4 w-4" />} tone="ok" hint={`${d.agents_total - d.agents_verified} not verified`} />
        <Stat label="Active permissions" value={d.permissions_active} icon={<ShieldCheck className="h-4 w-4" />} />
        <Stat label="Revoked agents" value={d.agents_revoked} icon={<ShieldX className="h-4 w-4" />} tone={d.agents_revoked ? "bad" : "info"} hint={`${d.permissions_revoked} permissions revoked`} />
        <Stat label="Pending approvals" value={d.approvals_pending} icon={<ClipboardCheck className="h-4 w-4" />} tone={d.approvals_pending ? "warn" : "info"} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Risk distribution">
          {hasRisk ? (
            <div className="h-52"><ResponsiveContainer><BarChart data={dist}><XAxis dataKey="name" stroke="#6573A0" fontSize={12} tickLine={false} /><YAxis allowDecimals={false} stroke="#6573A0" fontSize={12} tickLine={false} width={28} />
              <Tooltip cursor={{ fill: "rgba(76,125,255,.08)" }} contentStyle={{ background: "#0F1A3A", border: "1px solid #1E2B57", borderRadius: 8 }} />
              <Bar dataKey="value" radius={[6, 6, 0, 0]}>{dist.map((e) => <Cell key={e.name} fill={COLORS[e.name]} />)}</Bar></BarChart></ResponsiveContainer></div>
          ) : <Empty title="No risk assessments yet" body="Every agent request is scored. Run a request or the security lab to see results." action={<Link href="/lab" className="text-sm font-semibold text-brand-cyan hover:underline">Open the security lab</Link>} />}
        </Card>

        <Card title="Recent security alerts" action={<Link href="/audit" className="text-xs text-brand-cyan hover:underline">All events</Link>}>
          {d.alerts.length === 0 ? <Empty icon={<Siren className="h-5 w-5" />} title="No alerts" body="Warnings and critical events appear here." /> : (
            <ul className="space-y-2">{d.alerts.map((a: Obj) => (
              <li key={a.id} className="rounded-lg border border-line bg-navy-900/60 p-2.5 text-sm">
                <div className="flex items-center justify-between gap-2"><span className="font-semibold">{a.event_type.replace(/_/g, " ").toLowerCase().replace(/^./, (c: string) => c.toUpperCase())}</span><Badge tone={a.severity === "critical" ? "bad" : "warn"}>{a.severity}</Badge></div>
                <p className="mt-0.5 text-xs text-ink-faint">{fmtTime(a.created_at)}</p>
              </li>))}</ul>
          )}
        </Card>

        <Card title="Blockchain activity" action={<Link2 className="h-4 w-4 text-ink-faint" />}>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-ink-faint">Anchored events</dt><dd className="text-2xl font-bold text-ok">{d.chain.anchored_events}</dd></div>
            <div><dt className="text-ink-faint">Awaiting anchor</dt><dd className={`text-2xl font-bold ${d.chain.pending_events ? "text-warn" : "text-ink"}`}>{d.chain.pending_events}</dd></div>
            <div><dt className="text-ink-faint">Transactions</dt><dd className="text-2xl font-bold">{d.chain.transactions}</dd></div>
            <div><dt className="text-ink-faint">Simulated bookings</dt><dd className="text-2xl font-bold">{d.bookings}</dd></div>
          </dl>
          <p className="mt-3 text-xs text-ink-faint">Only hashes and event types are recorded on-chain. No personal data.</p>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Latest agent interactions" className="lg:col-span-2" action={<Link href="/interact" className="text-xs text-brand-cyan hover:underline">Open</Link>}>
          {d.latest_interactions.length === 0 ? <Empty title="No interactions yet" body="Ask an agent to do something from the Agent interaction page." action={<Link href="/interact" className="text-sm font-semibold text-brand-cyan hover:underline">Start an interaction</Link>} /> : (
            <ul className="divide-y divide-line/70">{d.latest_interactions.map((i: Obj) => (
              <li key={i.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                <span className="font-semibold">{i.requester?.name}</span><span className="text-ink-faint">asked</span><span>{i.target?.name}</span><span className="text-ink-faint">to</span><span>{actionLabel(i.action).toLowerCase()}{i.amount ? ` for ${inr(i.amount)}` : ""}</span>
                <span className="ml-auto flex items-center gap-2">{i.risk && <Badge>{i.risk.category}</Badge>}<Badge>{i.status}</Badge></span>
              </li>))}</ul>
          )}
        </Card>
        <Card title="Permission expiry" action={<TimerReset className="h-4 w-4 text-ink-faint" />}>
          {d.expiring_permissions.length === 0 ? <Empty title="No active permissions" body="Grant an agent a time-limited permission." action={<Link href="/permissions" className="text-sm font-semibold text-brand-cyan hover:underline">Grant permission</Link>} /> : (
            <ul className="space-y-2">{d.expiring_permissions.map((p: Obj) => (
              <li key={p.permission_id} className="flex items-center justify-between rounded-lg bg-navy-900/60 px-3 py-2 text-sm"><span>{p.agent}</span><span className="font-mono text-brand-cyan">{countdown(p.expires_at, now)}</span></li>))}</ul>
          )}
        </Card>
      </div>
    </>
  );
}
