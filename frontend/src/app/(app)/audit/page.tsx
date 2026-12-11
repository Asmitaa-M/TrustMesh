"use client";
import { useState } from "react";
import { Download, RefreshCw, ScrollText, ShieldCheck } from "lucide-react";
import { Badge, Button, Card, CopyText, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Table, useFeedback } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { api, download, Obj } from "@/lib/api";
import { fmtTime } from "@/lib/format";

const PAGE = 40;
const label = (t: string) => t.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());

function TxLink({ hash, base }: { hash?: string | null; base?: string | null }) {
  if (!hash) return <span className="text-ink-faint">—</span>;
  return <span className="inline-flex items-center gap-1"><CopyText text={hash} label="transaction hash" chars={8} />{base && <a href={`${base}${hash}`} target="_blank" rel="noreferrer" className="text-xs text-brand-cyan hover:underline">view</a>}</span>;
}

export default function Audit() {
  const [f, setF] = useState({ type: "", severity: "", chain: "", q: "" });
  const [page, setPage] = useState(0);
  const qs = new URLSearchParams({ limit: String(PAGE), offset: String(page * PAGE), ...(f.type && { event_type: f.type }), ...(f.severity && { severity: f.severity }), ...(f.chain && { chain_status: f.chain }), ...(f.q && { q: f.q }) }).toString();
  const events = useGet<Obj>(`/audit/events?${qs}`, 10000);
  const types = useGet<string[]>("/audit/types");
  const info = useGet("/chain/info");
  const txs = useGet<Obj[]>("/chain/txs?limit=15", 10000);
  const act = useAct(); const { toast } = useFeedback();
  const [integrity, setIntegrity] = useState<Obj | null>(null);
  const [sel, setSel] = useState<Obj | null>(null); const [proof, setProof] = useState<Obj | null>(null);
  const base: string | null = info.data?.explorer_tx_url ?? null;

  const verifyAll = async () => { const r = await act(() => api<Obj>("/audit/verify-chain")); if (r) setIntegrity(r); };
  const sync = async () => { const r = await act(() => api<Obj>("/audit/sync", { body: {} })); if (r) toast(r.chain === "unavailable" ? "bad" : "ok", r.chain === "unavailable" ? "The blockchain node is unreachable, so events stay pending." : `Anchored ${r.synced} event(s); ${r.remaining} remaining.`); };
  const open = async (e: Obj) => { setSel(e); setProof(null); };
  const verifyEvent = async () => { if (sel) { const r = await act(() => api<Obj>(`/audit/events/${sel.id}/verify`)); if (r) setProof(r); } };
  const total = events.data?.total ?? 0;

  return (
    <>
      <PageHeader title="Audit explorer" sub="Every important event is hash-chained here and anchored on the blockchain. Change one record and the chain breaks."
        action={<div className="flex flex-wrap gap-2"><Button variant="subtle" onClick={verifyAll}><ShieldCheck className="h-4 w-4" />Verify integrity</Button><Button variant="subtle" onClick={sync}><RefreshCw className="h-4 w-4" />Sync pending</Button>
          <Button variant="ghost" onClick={() => download("/audit/export?format=json", "trustmesh-audit.json").catch((e) => toast("bad", e.message))}><Download className="h-4 w-4" />JSON</Button>
          <Button variant="ghost" onClick={() => download("/audit/export?format=csv", "trustmesh-audit.csv").catch((e) => toast("bad", e.message))}><Download className="h-4 w-4" />CSV</Button></div>} />
      {integrity && (
        <div className={`mb-4 rounded-xl border p-3 text-sm ${integrity.intact ? "border-ok/40 bg-ok/10" : "border-bad/40 bg-bad/10"}`} role="status">
          {integrity.intact ? <><b>Chain intact.</b> {integrity.events} events re-hashed and linked correctly.</> : <><b>Tampering detected.</b> {integrity.problems.map((p: Obj) => `#${p.seq}: ${p.problem}`).join("; ")}</>}
          <span className="ml-2 font-mono text-xs text-ink-dim">head {integrity.head.slice(0, 18)}…</span></div>
      )}
      <Card pad={false}>
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Event type"><Select value={f.type} onChange={(e) => { setF({ ...f, type: e.target.value }); setPage(0); }}><option value="">All types</option>{types.data?.map((t) => <option key={t} value={t}>{label(t)}</option>)}</Select></Field>
          <Field label="Severity"><Select value={f.severity} onChange={(e) => { setF({ ...f, severity: e.target.value }); setPage(0); }}><option value="">Any</option><option>info</option><option>warning</option><option>critical</option></Select></Field>
          <Field label="Blockchain status"><Select value={f.chain} onChange={(e) => { setF({ ...f, chain: e.target.value }); setPage(0); }}><option value="">Any</option><option value="recorded">Recorded</option><option value="pending">Pending</option><option value="failed">Failed</option><option value="disabled">Not anchored by design</option></Select></Field>
          <Field label="Search hash or actor"><Input value={f.q} onChange={(e) => { setF({ ...f, q: e.target.value }); setPage(0); }} placeholder="0x…" /></Field>
        </div>
        {events.isLoading ? <Spinner /> : events.error ? <div className="p-4"><ErrorBox error={events.error} retry={events.refetch} /></div> : !events.data?.events.length ? <Empty icon={<ScrollText className="h-5 w-5" />} title="No events match" body="Change the filters, or register an agent to create the first events." /> : (
          <Table head={["#", "Time", "Event", "Severity", "Event hash", "Blockchain", "Transaction", "Block"]}>
            {events.data.events.map((e: Obj) => (
              <tr key={e.id} className="cursor-pointer hover:bg-navy-700/30" onClick={() => open(e)} tabIndex={0} onKeyDown={(k) => k.key === "Enter" && open(e)}>
                <td className="px-3 py-2 font-mono text-xs text-ink-faint">{e.seq}</td><td className="px-3 py-2 text-xs">{fmtTime(e.created_at)}</td><td className="px-3 py-2 font-semibold">{label(e.event_type)}</td>
                <td className="px-3 py-2"><Badge tone={e.severity === "critical" ? "bad" : e.severity === "warning" ? "warn" : "mute"}>{e.severity}</Badge></td>
                <td className="px-3 py-2" onClick={(ev) => ev.stopPropagation()}><CopyText text={e.event_hash} chars={8} /></td>
                <td className="px-3 py-2"><Badge tone={e.chain_status === "disabled" ? "mute" : undefined}>{e.chain_status === "disabled" ? "local only" : e.chain_status}</Badge></td>
                <td className="px-3 py-2" onClick={(ev) => ev.stopPropagation()}><TxLink hash={e.tx_hash} base={base} /></td><td className="px-3 py-2 font-mono text-xs">{e.block_number ?? "—"}</td>
              </tr>))}
          </Table>
        )}
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-sm text-ink-dim"><span>{total} events</span><div className="flex gap-2"><Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button><Button variant="ghost" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Older</Button></div></div>
      </Card>

      <Card title="Recent blockchain transactions" className="mt-4" pad={false}>
        {!txs.data?.length ? <Empty title="No transactions yet" body="Registering agents, granting permissions and anchoring events create real transactions." /> : (
          <Table head={["Transaction", "Contract", "Method", "From", "Block", "Gas", "Result", "Network"]}>{txs.data.map((t) => (
            <tr key={t.tx_hash}><td className="px-3 py-2"><TxLink hash={t.tx_hash} base={base} /></td><td className="px-3 py-2">{t.contract_name}</td><td className="px-3 py-2 font-mono text-xs">{t.method}</td><td className="px-3 py-2"><CopyText text={t.from} chars={6} /></td>
              <td className="px-3 py-2 font-mono text-xs">{t.block_number}</td><td className="px-3 py-2 font-mono text-xs">{t.gas_used.toLocaleString()}</td><td className="px-3 py-2"><Badge>{t.status}</Badge></td><td className="px-3 py-2 text-xs">{t.network} ({t.chain_id})</td></tr>))}</Table>
        )}
      </Card>

      {sel && (
        <Modal title={`Event #${sel.seq}: ${label(sel.event_type)}`} onClose={() => setSel(null)} wide>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div><dt className="text-ink-faint">Time</dt><dd>{fmtTime(sel.created_at)}</dd></div><div><dt className="text-ink-faint">Actor</dt><dd className="break-all font-mono text-xs">{sel.actor || "—"}</dd></div>
            <div className="sm:col-span-2"><dt className="text-ink-faint">Event hash (SHA-256 over contents and previous hash)</dt><dd className="break-all font-mono text-xs">{sel.event_hash}</dd></div>
            <div className="sm:col-span-2"><dt className="text-ink-faint">Previous hash</dt><dd className="break-all font-mono text-xs">{sel.prev_hash}</dd></div>
            <div><dt className="text-ink-faint">Transaction</dt><dd><TxLink hash={sel.tx_hash} base={base} /></dd></div><div><dt className="text-ink-faint">Network</dt><dd>{info.data?.network} (chain {info.data?.chain_id})</dd></div>
          </dl>
          <p className="mb-1 mt-4 text-sm text-ink-faint">Off-chain record (never sent on-chain)</p>
          <pre className="max-h-48 overflow-auto rounded-lg bg-navy-900 p-3 font-mono text-xs text-ink-dim">{JSON.stringify(sel.payload, null, 2)}</pre>
          <div className="mt-4 flex items-center gap-3"><Button onClick={verifyEvent} disabled={sel.chain_status !== "recorded"}>Verify against the blockchain</Button>{sel.chain_status !== "recorded" && <span className="text-xs text-ink-faint">This event has not been anchored on-chain.</span>}</div>
          {proof && <div className={`mt-3 rounded-lg border p-3 text-sm ${proof.verified ? "border-ok/40 bg-ok/10" : "border-bad/40 bg-bad/10"}`}>
            {proof.verified ? <>Verified: the stored record re-hashes to the same value, and the AuditRegistry contract holds that hash (block {proof.onchain.block_number}, recorded by <span className="font-mono text-xs">{proof.onchain.recorder.slice(0, 10)}…</span>).</> : <>Not verified. Local hash matches: {String(proof.local_hash_matches)}. On-chain record found: {String(proof.onchain.exists)}.</>}</div>}
        </Modal>
      )}
    </>
  );
}
