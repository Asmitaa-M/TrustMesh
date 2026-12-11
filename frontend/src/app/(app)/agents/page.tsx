"use client";
import Link from "next/link";
import { useState } from "react";
import { Bot, Plus, Search } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Table, Textarea, CopyText } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { ACTIONS, SERVICE_CAPS, capLabel, fmtTime } from "@/lib/format";

const DEFAULTS: Record<string, string[]> = {
  personal_booking: ["search_hotels", "compare_prices", "request_booking"],
  hotel_service: SERVICE_CAPS,
  custom: [],
};

function RegisterModal({ onClose }: { onClose: () => void }) {
  const act = useAct();
  const [f, setF] = useState({ name: "", description: "", kind: "personal_booking", caps: DEFAULTS.personal_booking });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const toggle = (c: string) => setF((p) => ({ ...p, caps: p.caps.includes(c) ? p.caps.filter((x) => x !== c) : [...p.caps, c] }));
  const submit = async () => {
    const e: Record<string, string> = {};
    if (f.name.trim().length < 2) e.name = "Name must be at least 2 characters.";
    if (f.caps.length === 0) e.caps = "Choose at least one capability.";
    setErrs(e);
    if (Object.keys(e).length) return;
    setBusy(true);
    const r = await act(() => api("/agents", { body: { name: f.name.trim(), description: f.description, kind: f.kind, capabilities: f.caps } }), `Agent “${f.name.trim()}” registered and its credential issued`);
    setBusy(false);
    if (r) onClose();
  };
  return (
    <Modal title="Register an agent" onClose={onClose}>
      <div className="space-y-4">
        <Field label="Agent name" error={errs.name}><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="PersonalBookingAgent" maxLength={80} /></Field>
        <Field label="Type" hint="Pick a template to prefill capabilities, or choose custom.">
          <Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, caps: DEFAULTS[e.target.value] })}>
            <option value="personal_booking">Personal booking agent (acts for you)</option><option value="hotel_service">Hotel service agent (serves requests)</option><option value="custom">Custom agent</option>
          </Select>
        </Field>
        <Field label="Description"><Textarea rows={2} className="font-sans text-sm" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} maxLength={500} /></Field>
        <fieldset><legend className="mb-1 text-sm font-medium text-ink-dim">Declared capabilities</legend>
          <div className="grid gap-1.5 sm:grid-cols-2">
            {[...ACTIONS.map((a) => a.id), ...SERVICE_CAPS].map((c) => (
              <label key={c} className="flex items-center gap-2 rounded-lg border border-line bg-navy-900/60 px-2.5 py-1.5 text-sm"><input type="checkbox" checked={f.caps.includes(c)} onChange={() => toggle(c)} className="accent-brand-blue" />{capLabel(c)}</label>
            ))}
          </div>
          {errs.caps && <p className="mt-1 text-xs text-bad" role="alert">{errs.caps}</p>}
          <p className="mt-1 text-xs text-ink-faint">Capabilities are signed into the agent&apos;s credential. Permissions can never exceed them.</p>
        </fieldset>
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy}>Register agent</Button></div>
      </div>
    </Modal>
  );
}

export default function Agents() {
  const [scope, setScope] = useState("all");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const qs = new URLSearchParams({ scope, ...(status ? { status } : {}), ...(q ? { q } : {}) }).toString();
  const { data, error, isLoading, refetch } = useGet<Obj[]>(`/agents?${qs}`);
  const act = useAct();
  const bootstrap = () => act(() => api("/demo/bootstrap", { method: "POST", body: {} }), "Demo agents are ready");
  return (
    <>
      <PageHeader title="Agent registry" sub="Every agent has a unique ID, a DID, an owner, a public key and a signed credential." action={<Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Register agent</Button>} />
      <Card pad={false}>
        <div className="flex flex-wrap items-end gap-3 border-b border-line p-4">
          <div className="min-w-[200px] flex-1"><Field label="Search"><div className="relative"><Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-faint" /><Input className="pl-8" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or DID" /></div></Field></div>
          <Field label="Show"><Select value={scope} onChange={(e) => setScope(e.target.value)}><option value="all">All agents</option><option value="mine">My agents</option></Select></Field>
          <Field label="Status"><Select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Any</option><option value="active">Active</option><option value="inactive">Deactivated</option></Select></Field>
        </div>
        {isLoading ? <Spinner /> : error ? <div className="p-4"><ErrorBox error={error} retry={refetch} /></div> : !data?.length ? (
          <Empty icon={<Bot className="h-5 w-5" />} title="No agents match" body="Register your own agent, or create the demo pair (a booking agent and a hotel agent) in one click." action={<Button variant="subtle" onClick={bootstrap}>Create demo agents</Button>} />
        ) : (
          <Table head={["Agent", "Owner", "Identity", "Capabilities", "Chain", "Status", "Registered"]}>
            {data.map((a) => (
              <tr key={a.id} className="hover:bg-navy-700/30">
                <td className="px-3 py-2.5"><Link href={`/agents/${a.id}`} className="font-semibold text-ink hover:text-brand-cyan">{a.name}</Link>{a.is_mine && <span className="ml-2 text-xs text-brand-cyan">yours</span>}<div><CopyText text={a.did} chars={18} /></div></td>
                <td className="px-3 py-2.5"><CopyText text={a.owner_wallet} chars={6} /></td>
                <td className="px-3 py-2.5"><Badge>{a.identity_status}</Badge></td>
                <td className="px-3 py-2.5 text-xs text-ink-dim">{a.capabilities.length} declared</td>
                <td className="px-3 py-2.5"><Badge>{a.chain_status}</Badge></td>
                <td className="px-3 py-2.5"><Badge>{a.status}</Badge></td>
                <td className="px-3 py-2.5 text-xs text-ink-dim">{fmtTime(a.registered_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {open && <RegisterModal onClose={() => setOpen(false)} />}
    </>
  );
}
