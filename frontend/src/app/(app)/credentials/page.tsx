"use client";
import { useState } from "react";
import { Download, Eye, FileKey2, Plus, ShieldX } from "lucide-react";
import { Badge, Button, Card, CopyText, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, useFeedback } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { api, download, Obj } from "@/lib/api";
import { fmtTime } from "@/lib/format";

export default function Credentials() {
  const { data, error, isLoading, refetch } = useGet<Obj[]>("/credentials");
  const agents = useGet<Obj[]>("/agents?scope=mine&status=active");
  const act = useAct(); const { confirm } = useFeedback();
  const [view, setView] = useState<Obj | null>(null);
  const [issue, setIssue] = useState(false);
  const [agentId, setAgentId] = useState(""); const [ttl, setTtl] = useState("720"); const [err, setErr] = useState<Record<string, string>>({});

  const submit = async () => {
    const e: Record<string, string> = {}; const h = Number(ttl);
    if (!agentId) e.agent = "Choose an agent.";
    if (!Number.isInteger(h) || h < 1 || h > 8760) e.ttl = "Enter whole hours between 1 and 8760.";
    setErr(e); if (Object.keys(e).length) return;
    const r = await act(() => api(`/agents/${agentId}/credentials`, { body: { ttl_hours: h } }), "Credential issued and signed");
    if (r) setIssue(false);
  };
  const revoke = async (c: Obj) => {
    if (await confirm({ title: "Revoke this credential?", body: `${c.agent_name} will fail identity verification with this credential immediately. Other credentials for the agent are unaffected.`, confirmLabel: "Revoke credential", danger: true }))
      act(() => api(`/credentials/${c.id}/revoke`, { body: { reason: "revoked by owner" } }), "Credential revoked");
  };
  return (
    <>
      <PageHeader title="Credentials" sub="Signed identity documents that bind an agent to its owner and capabilities. Anyone can verify one against TrustMesh's issuer." action={<Button onClick={() => setIssue(true)}><Plus className="h-4 w-4" />Issue credential</Button>} />
      {isLoading ? <Spinner /> : error ? <ErrorBox error={error} retry={refetch} /> : !data?.length ? (
        <Card><Empty icon={<FileKey2 className="h-5 w-5" />} title="No credentials yet" body="Registering an agent issues its first credential automatically." /></Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">{data.map((c) => (
          <Card key={c.id}>
            <div className="flex items-start justify-between gap-2"><div><p className="font-semibold">{c.agent_name}</p><CopyText text={c.credential_id} chars={16} /></div><Badge>{c.status}</Badge></div>
            <dl className="mt-3 grid grid-cols-2 gap-2 text-xs"><div><dt className="text-ink-faint">Issued</dt><dd>{fmtTime(c.issued_at)}</dd></div><div><dt className="text-ink-faint">Expires</dt><dd>{fmtTime(c.expires_at)}</dd></div>
              <div className="col-span-2"><dt className="text-ink-faint">Issuer</dt><dd className="break-all font-mono">{c.issuer_did}</dd></div>
              {c.revoked_at && <div className="col-span-2"><dt className="text-ink-faint">Revoked</dt><dd>{fmtTime(c.revoked_at)}{c.revocation_reason ? `: ${c.revocation_reason}` : ""}</dd></div>}</dl>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="subtle" onClick={async () => setView(await api(`/credentials/${c.id}`))}><Eye className="h-4 w-4" />View</Button>
              <Button variant="ghost" onClick={() => download(`/credentials/${c.id}/download`, `credential-${c.id.slice(0, 8)}.json`).catch((e) => alert(e.message))}><Download className="h-4 w-4" />Download</Button>
              {c.status === "active" && <Button variant="danger" onClick={() => revoke(c)}><ShieldX className="h-4 w-4" />Revoke</Button>}
            </div>
          </Card>))}</div>
      )}
      {issue && (
        <Modal title="Issue a credential" onClose={() => setIssue(false)} narrow>
          <div className="space-y-4">
            <Field label="Agent" error={err.agent}><Select value={agentId} onChange={(e) => setAgentId(e.target.value)}><option value="">Select an agent</option>{agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
            <Field label="Valid for (hours)" error={err.ttl} hint="720 hours is 30 days."><Input inputMode="numeric" value={ttl} onChange={(e) => setTtl(e.target.value)} /></Field>
            <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setIssue(false)}>Cancel</Button><Button onClick={submit}>Issue credential</Button></div>
          </div>
        </Modal>
      )}
      {view && (
        <Modal title="Credential" onClose={() => setView(null)} wide>
          <div className="mb-3 flex items-center gap-2"><span className="text-sm text-ink-dim">Verification now:</span><Badge>{view.verification.status}</Badge></div>
          <pre className="max-h-[55vh] overflow-auto rounded-lg bg-navy-900 p-3 font-mono text-xs text-ink-dim">{JSON.stringify(view.credential, null, 2)}</pre>
        </Modal>
      )}
    </>
  );
}
