"use client";
import { useState } from "react";
import { Pencil, Plus, ShieldCheck, ShieldX } from "lucide-react";
import { Badge, Button, Card, CopyText, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Table, Textarea, useFeedback } from "@/components/ui";
import { useAct, useGet, useNow } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { ACTIONS, actionLabel, countdown, inr } from "@/lib/format";

function PermissionForm({ edit, onClose }: { edit?: Obj; onClose: () => void }) {
  const agents = useGet<Obj[]>("/agents?scope=mine&status=active");
  const act = useAct();
  const [agentId, setAgentId] = useState(edit?.agent_id ?? "");
  const [actions, setActions] = useState<string[]>(edit?.allowed_actions ?? ["search_hotels", "compare_prices", "request_booking"]);
  const [purpose, setPurpose] = useState(edit?.purpose ?? "Find and request a hotel booking in Bhubaneswar");
  const [cities, setCities] = useState((edit?.resource_restrictions?.cities ?? ["Bhubaneswar"]).join(", "));
  const [spend, setSpend] = useState(String(edit?.max_spend ?? 5000));
  const [hours, setHours] = useState("24");
  const [approval, setApproval] = useState(edit?.requires_approval ?? true);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const agent = agents.data?.find((a) => a.id === agentId);
  const spending = actions.some((a) => a === "request_booking" || a === "request_payment");

  const submit = async () => {
    const e: Record<string, string> = {}; const s = Number(spend), h = Number(hours);
    if (!agentId) e.agent = "Choose an agent.";
    if (!actions.length) e.actions = "Allow at least one action.";
    if (!Number.isInteger(s) || s < 0 || s > 10_000_000) e.spend = "Enter a whole number of rupees between 0 and 10,000,000.";
    else if (spending && s <= 0) e.spend = "Booking and payment permissions need a spending limit above ₹0.";
    if (!(h > 0 && h <= 2160)) e.hours = "Enter hours between 0 and 2160 (90 days).";
    setErrs(e); if (Object.keys(e).length) return;
    const restrictions = cities.trim() ? { cities: cities.split(",").map((c: string) => c.trim()).filter(Boolean) } : {};
    const r = await act(() => edit
      ? api(`/permissions/${edit.id}`, { method: "PATCH", body: { allowed_actions: actions, max_spend: s, expires_in_hours: h, requires_approval: approval } })
      : api("/permissions", { body: { agent_id: agentId, allowed_actions: actions, purpose, resource_restrictions: restrictions, max_spend: s, expires_in_hours: h, requires_approval: approval } }),
      edit ? "Permission updated" : "Permission granted");
    if (r) onClose();
  };
  return (
    <Modal title={edit ? "Edit permission" : "Grant a permission"} onClose={onClose}>
      <div className="space-y-4">
        <Field label="Agent" error={errs.agent}><Select value={agentId} disabled={!!edit} onChange={(e) => { setAgentId(e.target.value); setActions([]); }}><option value="">Select an agent you own</option>{agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
        <fieldset><legend className="mb-1 text-sm font-medium text-ink-dim">Allowed actions</legend>
          <div className="grid gap-1.5 sm:grid-cols-2">{ACTIONS.map((a) => {
            const declared = !agent || agent.capabilities.includes(a.id);
            return <label key={a.id} className={`flex items-center gap-2 rounded-lg border border-line bg-navy-900/60 px-2.5 py-1.5 text-sm ${declared ? "" : "opacity-40"}`}><input type="checkbox" className="accent-brand-blue" disabled={!declared} checked={actions.includes(a.id)} onChange={() => setActions((p) => p.includes(a.id) ? p.filter((x) => x !== a.id) : [...p, a.id])} />{a.label}{a.sensitive && <Badge tone="warn">sensitive</Badge>}</label>;
          })}</div>
          {errs.actions && <p className="mt-1 text-xs text-bad" role="alert">{errs.actions}</p>}
          <p className="mt-1 text-xs text-ink-faint">Greyed-out actions are not in the agent&apos;s declared capabilities, so they cannot be granted.</p>
        </fieldset>
        {!edit && <Field label="Purpose"><Textarea rows={2} className="font-sans text-sm" value={purpose} onChange={(e) => setPurpose(e.target.value)} maxLength={300} /></Field>}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Maximum spend (₹, cumulative)" error={errs.spend}><Input inputMode="numeric" value={spend} onChange={(e) => setSpend(e.target.value)} /></Field>
          <Field label="Expires in (hours)" error={errs.hours}><Input inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value)} /></Field>
        </div>
        {!edit && <Field label="Allowed cities" hint="Comma-separated. Leave empty for no location limit."><Input value={cities} onChange={(e) => setCities(e.target.value)} /></Field>}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-blue" checked={approval} onChange={(e) => setApproval(e.target.checked)} />Require my approval for sensitive actions (bookings, payments, data access)</label>
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={submit}>{edit ? "Save changes" : "Grant permission"}</Button></div>
      </div>
    </Modal>
  );
}

export default function Permissions() {
  const [state, setState] = useState("");
  const { data, error, isLoading, refetch } = useGet<Obj[]>(`/permissions${state ? `?state=${state}` : ""}`, 10000);
  const act = useAct(); const { confirm } = useFeedback(); const now = useNow();
  const [form, setForm] = useState<{ edit?: Obj } | null>(null);
  const revoke = async (p: Obj) => {
    if (await confirm({ title: "Revoke this permission?", body: `${p.agent_name} loses these rights immediately, including any approval still waiting. Revocation cannot be undone; you would grant a new permission instead.`, confirmLabel: "Revoke permission", danger: true }))
      act(() => api(`/permissions/${p.id}/revoke`, { body: {} }), "Permission revoked. The next request from this agent will be blocked.");
  };
  return (
    <>
      <PageHeader title="Permissions" sub="Least-privilege rights you delegate to your agents. The policy engine enforces every limit, and nothing can override it." action={<Button onClick={() => setForm({})}><Plus className="h-4 w-4" />Grant permission</Button>} />
      <Card pad={false}>
        <div className="flex gap-3 border-b border-line p-4"><Field label="State"><Select value={state} onChange={(e) => setState(e.target.value)}><option value="">All</option><option value="active">Active</option><option value="revoked">Revoked</option><option value="expired">Expired</option></Select></Field></div>
        {isLoading ? <Spinner /> : error ? <div className="p-4"><ErrorBox error={error} retry={refetch} /></div> : !data?.length ? (
          <Empty icon={<ShieldCheck className="h-5 w-5" />} title="No permissions" body="Agents can do nothing until you grant a permission. Start with search and compare, then add booking with a spending limit." />
        ) : (
          <Table head={["Agent", "Allowed actions", "Budget used", "Expires", "Approval", "State", "On-chain", ""]}>
            {data.map((p) => (
              <tr key={p.id} className="align-top hover:bg-navy-700/30">
                <td className="px-3 py-2.5 font-semibold">{p.agent_name}<p className="max-w-[180px] truncate text-xs font-normal text-ink-faint" title={p.purpose}>{p.purpose}</p></td>
                <td className="px-3 py-2.5"><div className="flex max-w-[240px] flex-wrap gap-1">{p.allowed_actions.map((a: string) => <Badge key={a} tone="info">{actionLabel(a)}</Badge>)}</div>{p.resource_restrictions?.cities && <p className="mt-1 text-xs text-ink-faint">only {p.resource_restrictions.cities.join(", ")}</p>}</td>
                <td className="px-3 py-2.5"><span className="text-xs">{inr(p.spent_total)} of {inr(p.max_spend)}</span><div className="mt-1 h-1.5 w-24 overflow-hidden rounded bg-navy-700"><div className="h-full bg-gradient-to-r from-brand-blue to-brand-violet" style={{ width: `${p.max_spend ? Math.min(100, (p.spent_total / p.max_spend) * 100) : 0}%` }} /></div></td>
                <td className="px-3 py-2.5 font-mono text-xs">{p.state === "active" ? countdown(p.expires_at, now) : p.state === "revoked" ? "—" : "expired"}</td>
                <td className="px-3 py-2.5 text-xs">{p.requires_approval ? "Required" : "Not required"}</td>
                <td className="px-3 py-2.5"><Badge>{p.state}</Badge></td>
                <td className="px-3 py-2.5"><Badge>{p.chain_status}</Badge>{p.chain_tx_hash && <div><CopyText text={p.chain_tx_hash} label="transaction" chars={8} /></div>}</td>
                <td className="px-3 py-2.5"><div className="flex gap-1.5">{p.state === "active" && <><Button variant="subtle" onClick={() => setForm({ edit: p })} aria-label="Edit permission"><Pencil className="h-4 w-4" /></Button><Button variant="danger" onClick={() => revoke(p)} aria-label="Revoke permission"><ShieldX className="h-4 w-4" /></Button></>}</div></td>
              </tr>))}
          </Table>
        )}
      </Card>
      {form && <PermissionForm edit={form.edit} onClose={() => setForm(null)} />}
    </>
  );
}
