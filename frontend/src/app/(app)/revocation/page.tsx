"use client";
import { ShieldX } from "lucide-react";
import { Badge, Button, Card, Empty, PageHeader, Spinner, Table, useFeedback } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { actionLabel, fmtTime, inr } from "@/lib/format";

export default function Revocation() {
  const perms = useGet<Obj[]>("/permissions", 10000);
  const agents = useGet<Obj[]>("/agents?scope=mine", 10000);
  const creds = useGet<Obj[]>("/credentials", 10000);
  const act = useAct(); const { confirm } = useFeedback();

  const revokePerm = async (p: Obj) => { if (await confirm({ title: "Revoke this permission?", body: `${p.agent_name}'s next request will be blocked immediately.`, confirmLabel: "Revoke permission", danger: true })) act(() => api(`/permissions/${p.id}/revoke`, { body: {} }), "Permission revoked"); };
  const deactivate = async (a: Obj) => { if (await confirm({ title: `Deactivate ${a.name}?`, body: "All of its credentials and permissions are revoked, and it is deactivated on-chain. This cannot be undone.", confirmLabel: "Deactivate agent", danger: true })) act(() => api(`/agents/${a.id}/deactivate`, { body: {} }), `${a.name} deactivated`); };
  const revokeCred = async (c: Obj) => { if (await confirm({ title: "Revoke this credential?", body: `${c.agent_name} will fail identity checks with it immediately.`, confirmLabel: "Revoke credential", danger: true })) act(() => api(`/credentials/${c.id}/revoke`, { body: { reason: "revoked by owner" } }), "Credential revoked"); };

  const activePerms = perms.data?.filter((p) => p.state === "active") ?? [];
  const activeAgents = agents.data?.filter((a) => a.status === "active") ?? [];
  const activeCreds = creds.data?.filter((c) => c.status === "active") ?? [];
  const history = [
    ...(perms.data?.filter((p) => p.state === "revoked").map((p) => ({ kind: "Permission", name: `${p.agent_name}: ${p.allowed_actions.map(actionLabel).join(", ")}`, at: p.revoked_at })) ?? []),
    ...(creds.data?.filter((c) => c.status === "revoked").map((c) => ({ kind: "Credential", name: c.agent_name, at: c.revoked_at })) ?? []),
    ...(agents.data?.filter((a) => a.status === "inactive").map((a) => ({ kind: "Agent", name: a.name, at: a.updated_at })) ?? []),
  ].sort((a, b) => String(b.at).localeCompare(String(a.at)));
  if (perms.isLoading || agents.isLoading) return <Spinner />;
  return (
    <>
      <PageHeader title="Revocation" sub="Cut off access. Revocation applies to the very next request, and approvals already waiting are re-checked and blocked." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Active permissions" pad={false}>
          {!activePerms.length ? <Empty title="No active permissions" /> : <ul className="divide-y divide-line/70">{activePerms.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm"><div><p className="font-semibold">{p.agent_name}</p><p className="text-xs text-ink-faint">{p.allowed_actions.length} actions · limit {inr(p.max_spend)}</p></div><Button variant="danger" onClick={() => revokePerm(p)}>Revoke</Button></li>))}</ul>}
        </Card>
        <Card title="Your agents" pad={false}>
          {!activeAgents.length ? <Empty title="No active agents" /> : <ul className="divide-y divide-line/70">{activeAgents.map((a) => (
            <li key={a.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm"><div><p className="font-semibold">{a.name}</p><p className="text-xs text-ink-faint">{a.capabilities.length} capabilities</p></div><Button variant="danger" onClick={() => deactivate(a)}>Deactivate</Button></li>))}</ul>}
        </Card>
        <Card title="Active credentials" pad={false}>
          {!activeCreds.length ? <Empty title="No active credentials" /> : <ul className="divide-y divide-line/70">{activeCreds.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm"><div><p className="font-semibold">{c.agent_name}</p><p className="text-xs text-ink-faint">expires {fmtTime(c.expires_at)}</p></div><Button variant="danger" onClick={() => revokeCred(c)}>Revoke</Button></li>))}</ul>}
        </Card>
        <Card title="Revocation history" pad={false}>
          {!history.length ? <Empty icon={<ShieldX className="h-5 w-5" />} title="Nothing revoked yet" /> : <div className="max-h-80 overflow-y-auto"><Table head={["Type", "Subject", "When"]}>{history.slice(0, 40).map((h, i) => <tr key={i}><td className="px-3 py-2"><Badge tone="bad">{h.kind}</Badge></td><td className="px-3 py-2">{h.name}</td><td className="px-3 py-2 text-xs">{fmtTime(h.at as string)}</td></tr>)}</Table></div>}
        </Card>
      </div>
    </>
  );
}
