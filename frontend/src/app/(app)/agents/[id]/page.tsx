"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { API_URL, api, Obj } from "@/lib/api";
import { Badge, Button, Card, CopyText, Empty, ErrorBox, Field, Input, Modal, PageHeader, Spinner, Textarea, useFeedback } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { ACTIONS, SERVICE_CAPS, capLabel, fmtTime, inr } from "@/lib/format";

function EditModal({ agent, onClose }: { agent: Obj; onClose: () => void }) {
  const act = useAct();
  const [name, setName] = useState(agent.name);
  const [desc, setDesc] = useState(agent.description);
  const [caps, setCaps] = useState<string[]>(agent.capabilities);
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    if (name.trim().length < 2) return setErr("Name must be at least 2 characters.");
    if (!caps.length) return setErr("Keep at least one capability.");
    setErr(null);
    const r = await act(() => api(`/agents/${agent.id}`, { method: "PATCH", body: { name: name.trim(), description: desc, capabilities: caps } }), "Agent updated. Its credential was re-issued with the new details.");
    if (r) onClose();
  };
  return (
    <Modal title="Update agent" onClose={onClose}>
      <div className="space-y-4">
        <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Description"><Textarea rows={2} className="font-sans text-sm" value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
        <fieldset><legend className="mb-1 text-sm font-medium text-ink-dim">Capabilities</legend>
          <div className="grid gap-1.5 sm:grid-cols-2">{[...ACTIONS.map((a) => a.id), ...SERVICE_CAPS].map((c) => (
            <label key={c} className="flex items-center gap-2 rounded-lg border border-line bg-navy-900/60 px-2.5 py-1.5 text-sm"><input type="checkbox" className="accent-brand-blue" checked={caps.includes(c)} onChange={() => setCaps((p) => p.includes(c) ? p.filter((x) => x !== c) : [...p, c])} />{capLabel(c)}</label>))}</div>
          <p className="mt-1 text-xs text-ink-faint">Changing the name or capabilities revokes the old credential and issues a new signed one.</p>
        </fieldset>
        {err && <p className="text-sm text-bad" role="alert">{err}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={save}>Save changes</Button></div>
      </div>
    </Modal>
  );
}

function ApiKeys({ agentId }: { agentId: string }) {
  const { data } = useGet<Obj[]>(`/agents/${agentId}/api-keys`);
  const act = useAct(); const { confirm, toast } = useFeedback();
  const [fresh, setFresh] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const create = async () => { const r = await act(() => api<Obj>(`/agents/${agentId}/api-keys`, { body: { label } }), "API key created"); if (r) { setFresh(r.key); setLabel(""); } };
  return (
    <Card title="API keys for agent integrations">
      <p className="mb-3 text-sm text-ink-dim">A key lets software act as this one agent through <span className="font-mono text-xs">POST /api/agent-api/interactions</span>. Every request still goes through the full verification pipeline.</p>
      {fresh && <div className="mb-3 rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm"><p className="font-semibold">Copy this key now. It is shown only once.</p><div className="mt-1 break-all font-mono text-xs">{fresh}</div><Button variant="subtle" className="mt-2" onClick={() => { navigator.clipboard.writeText(fresh); toast("ok", "Key copied"); }}>Copy key</Button></div>}
      <div className="flex flex-wrap items-end gap-2"><div className="min-w-[180px] flex-1"><Field label="Label"><Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="CI pipeline" maxLength={80} /></Field></div><Button onClick={create}>Create key</Button></div>
      <ul className="mt-3 space-y-1.5">{data?.map((k) => (
        <li key={k.id} className="flex items-center justify-between rounded-lg bg-navy-900/60 px-3 py-2 text-sm"><span><span className="font-mono text-xs">{k.prefix}…</span> <span className="text-ink-dim">{k.label}</span></span>
          {k.revoked ? <Badge tone="bad">revoked</Badge> : <Button variant="danger" onClick={async () => { if (await confirm({ title: "Revoke this API key?", body: "Software using it will stop working immediately.", confirmLabel: "Revoke key", danger: true })) act(() => api(`/agents/${agentId}/api-keys/${k.id}`, { method: "DELETE" }), "API key revoked"); }}>Revoke</Button>}</li>))}
        {data?.length === 0 && <li className="text-sm text-ink-faint">No keys yet.</li>}</ul>
    </Card>
  );
}

export default function AgentDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: a, error, isLoading, refetch } = useGet(`/agents/${id}`);
  const act = useAct(); const { confirm } = useFeedback();
  const [edit, setEdit] = useState(false);
  if (isLoading) return <Spinner />;
  if (error || !a) return <ErrorBox error={error} retry={refetch} />;
  const mine = a.is_mine;
  const deactivate = async () => {
    if (await confirm({ title: `Deactivate ${a.name}?`, body: "This revokes all of its credentials and permissions immediately. Deactivation cannot be undone; register a new agent to continue.", confirmLabel: "Deactivate agent", danger: true }))
      act(() => api(`/agents/${a.id}/deactivate`, { body: {} }), `${a.name} deactivated. Credentials and permissions revoked.`);
  };
  const onchainMatch = a.onchain && a.onchain.owner.toLowerCase() === a.owner_wallet && a.onchain.identity_hash.toLowerCase() === a.identity_hash.toLowerCase();
  return (
    <>
      <PageHeader title={a.name} sub={a.description || "No description."} action={
        <div className="flex gap-2"><Link href="/agents" className="rounded-lg border border-line px-3 py-2 text-sm text-ink-dim hover:text-ink">Back</Link>
          {mine && a.status === "active" && <><Button variant="subtle" onClick={() => setEdit(true)}>Update</Button><Button variant="danger" onClick={deactivate}>Deactivate</Button></>}</div>} />
      <div className="mb-4 flex flex-wrap gap-2"><Badge>{a.status}</Badge><Badge>{a.identity_status}</Badge><Badge tone="info">{a.kind.replace(/_/g, " ")}</Badge><Badge tone="mute">reputation {a.reputation_score}/100</Badge>{mine && <Badge tone="info">you own this agent</Badge>}</div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Identity" className="lg:col-span-2">
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div className="sm:col-span-2"><dt className="text-ink-faint">Agent DID</dt><dd className="break-all font-mono text-xs">{a.did}</dd></div>
            <div className="sm:col-span-2"><dt className="text-ink-faint">Owner DID</dt><dd className="break-all font-mono text-xs">{a.owner_did}</dd></div>
            <div><dt className="text-ink-faint">Agent ID</dt><dd><CopyText text={a.id} chars={12} /></dd></div>
            <div><dt className="text-ink-faint">On-chain key (bytes32)</dt><dd><CopyText text={a.agent_key} /></dd></div>
            <div><dt className="text-ink-faint">Public key (Ed25519)</dt><dd><CopyText text={a.public_key} chars={14} /></dd></div>
            <div><dt className="text-ink-faint">Identity hash</dt><dd><CopyText text={a.identity_hash} /></dd></div>
            <div><dt className="text-ink-faint">Registered</dt><dd>{fmtTime(a.registered_at)}</dd></div>
            <div><dt className="text-ink-faint">Interactions / active permissions</dt><dd>{a.interactions_count} / {a.permissions_count}</dd></div>
          </dl>
          <div className="mt-4"><p className="mb-1 text-sm text-ink-faint">Declared capabilities</p><div className="flex flex-wrap gap-1.5">{a.capabilities.map((c: string) => <Badge key={c} tone="info">{capLabel(c)}</Badge>)}</div></div>
        </Card>
        <Card title="Verify by QR code">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`${API_URL}/api/agents/${a.id}/qr`} alt={`QR code containing the verification reference for ${a.name}`} className="mx-auto h-40 w-40 rounded-lg bg-white p-2" />
          <p className="mt-2 text-center text-xs text-ink-faint">Encodes the agent DID and credential reference so another party can check it on the Verify page.</p>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="On-chain record">
          <dl className="space-y-2 text-sm">
            <div className="flex items-center gap-2"><dt className="text-ink-faint">Status</dt><dd><Badge>{a.chain_status}</Badge></dd></div>
            <div><dt className="text-ink-faint">Registration transaction</dt><dd><CopyText text={a.chain_tx_hash} label="transaction hash" chars={14} /></dd></div>
            {a.onchain ? <>
              <div><dt className="text-ink-faint">Owner on-chain</dt><dd><CopyText text={a.onchain.owner} chars={10} /></dd></div>
              <div className="flex items-center gap-2"><dt className="text-ink-faint">Matches TrustMesh record</dt><dd><Badge tone={onchainMatch ? "ok" : "bad"}>{onchainMatch ? "Yes" : "No"}</Badge></dd></div>
            </> : <p className="text-ink-faint">No on-chain record is readable right now.</p>}
          </dl>
        </Card>
        <Card title="Credentials" action={<Link href="/credentials" className="text-xs text-brand-cyan hover:underline">Manage</Link>}>
          {a.credentials.length === 0 ? <Empty title="No credentials" /> : <ul className="space-y-2">{a.credentials.map((c: Obj) => (
            <li key={c.id} className="flex items-center justify-between rounded-lg bg-navy-900/60 px-3 py-2 text-sm"><span><CopyText text={c.credential_id} chars={14} /><span className="ml-2 text-xs text-ink-faint">expires {fmtTime(c.expires_at)}</span></span><Badge>{c.status}</Badge></li>))}</ul>}
        </Card>
      </div>
      {mine && <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Delegated permissions" action={<Link href="/permissions" className="text-xs text-brand-cyan hover:underline">Manage</Link>}>
          {a.permissions.length === 0 ? <Empty title="No permissions granted" body="This agent can do nothing until you delegate something." /> : <ul className="space-y-2">{a.permissions.slice(0, 5).map((p: Obj) => (
            <li key={p.id} className="rounded-lg bg-navy-900/60 px-3 py-2 text-sm"><div className="flex items-center justify-between"><span>{p.allowed_actions.length} actions · limit {inr(p.max_spend)}</span><Badge>{p.state}</Badge></div><p className="text-xs text-ink-faint">expires {fmtTime(p.expires_at)}</p></li>))}</ul>}
        </Card>
        {a.status === "active" && <ApiKeys agentId={a.id} />}
      </div>}
      {edit && <EditModal agent={a} onClose={() => setEdit(false)} />}
    </>
  );
}
