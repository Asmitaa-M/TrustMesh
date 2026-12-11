"use client";
import { RefreshCw } from "lucide-react";
import { Badge, Button, Card, CopyText, ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { API_URL, api, Obj } from "@/lib/api";

const Row = ({ k, children }: { k: string; children: React.ReactNode }) => <div className="flex items-start justify-between gap-4 border-b border-line/60 py-2 text-sm last:border-0"><dt className="text-ink-dim">{k}</dt><dd className="text-right">{children}</dd></div>;

export default function Settings() {
  const { data: s, error, isLoading, refetch } = useGet("/system/status", 10000);
  const act = useAct();
  if (isLoading) return <Spinner />;
  if (error || !s) return <ErrorBox error={error} retry={refetch} />;
  const b: Obj = s.blockchain;
  return (
    <>
      <PageHeader title="System status" sub="What is running, what is connected, and what this prototype does and does not claim." action={<Button variant="subtle" onClick={() => refetch()}><RefreshCw className="h-4 w-4" />Refresh</Button>} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Services"><dl>
          <Row k="API"><Badge tone="ok">ok</Badge> <a className="ml-2 text-brand-cyan hover:underline" href={`${API_URL}/docs`} target="_blank" rel="noreferrer">Swagger docs</a></Row>
          <Row k="Database">{s.database.url} · {s.database.agents} agents · {s.database.events} events</Row>
          <Row k="Blockchain"><Badge tone={b.connected ? "ok" : "bad"}>{b.connected ? "connected" : "offline"}</Badge></Row>
          <Row k="Language model"><Badge tone={s.llm.enabled ? "ok" : "mute"}>{s.llm.enabled ? s.llm.provider : "not configured"}</Badge></Row>
          <Row k="Demo mode"><Badge tone={s.demo_mode ? "warn" : "mute"}>{s.demo_mode ? "on" : "off"}</Badge></Row>
          <Row k="Audit chain"><Badge tone={s.audit_chain.intact ? "ok" : "bad"}>{s.audit_chain.intact ? `intact (${s.audit_chain.events} events)` : "broken"}</Badge></Row>
        </dl>
          <p className="mt-3 text-xs text-ink-faint">{s.llm.note}</p></Card>
        <Card title="Blockchain">
          {!b.connected ? <div className="space-y-2 text-sm"><p className="text-bad">{b.error}</p><p className="text-ink-dim">Enforcement continues off-chain. New audit events are marked pending and anchored later with “Sync pending”.</p></div> : (
            <dl><Row k="Network">{b.network} (chain ID {b.chain_id})</Row><Row k="Block height"><span className="font-mono">{b.block_number}</span></Row><Row k="RPC"><span className="font-mono text-xs">{b.rpc_url}</span></Row>
              <Row k="Audit relayer"><CopyText text={b.relayer_address} chars={8} /></Row>
              {Object.entries(b.contracts as Record<string, string>).map(([k, v]) => <Row key={k} k={k}><CopyText text={v} chars={12} /></Row>)}
              <Row k="Demo signing">{b.custodial_demo_signing ? <Badge tone="warn">on (public test wallets only)</Badge> : <Badge tone="mute">off</Badge>}</Row></dl>)}
          <Button className="mt-3" variant="subtle" onClick={() => act(() => api("/audit/sync", { body: {} }), "Sync requested")}>Sync pending events</Button>
        </Card>
        <Card title="What this prototype claims" className="lg:col-span-2">
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-ink-dim">
            <li>Real Ed25519 signatures protect credentials, and real smart-contract calls record agents, permissions and audit hashes.</li>
            <li>{s.compliance_note}</li>
            <li>Hotels and bookings are synthetic. No real payment is made at any point.</li>
            <li>Demo wallets use publicly known test keys and must never hold real funds.</li>
            <li>Authorization is always decided by deterministic rules. A language model, if configured, only words explanations.</li>
            <li>It has not had an independent security audit.</li>
          </ul>
        </Card>
      </div>
    </>
  );
}
