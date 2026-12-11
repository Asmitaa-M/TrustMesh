"use client";
import { useState } from "react";
import { Check, ClipboardCheck, Eye, X } from "lucide-react";
import Trace from "@/components/Trace";
import { Badge, Button, Card, Empty, ErrorBox, Field, Modal, PageHeader, Spinner, Table, Textarea, useFeedback } from "@/components/ui";
import { useAct, useGet, useNow } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { actionLabel, countdown, fmtTime, inr } from "@/lib/format";

export default function Approvals() {
  const pending = useGet<Obj[]>("/approvals?status=pending", 5000);
  const all = useGet<Obj[]>("/approvals", 10000);
  const bookings = useGet<Obj[]>("/bookings", 10000);
  const act = useAct(); const { confirm, toast } = useFeedback(); const now = useNow();
  const [inspect, setInspect] = useState<Obj | null>(null);
  const [rejecting, setRejecting] = useState<Obj | null>(null); const [note, setNote] = useState("");

  const approve = async (a: Obj) => {
    const ok = await confirm({ title: `Approve ${actionLabel(a.operation).toLowerCase()} of ${inr(a.amount)}?`, body: <>TrustMesh re-checks the credentials and permission at this moment. If anything changed since the request, the approval is blocked. The booking is simulated; no real payment happens.</>, confirmLabel: "Approve request" });
    if (!ok) return;
    const r = await act(() => api<Obj>(`/approvals/${a.id}/decision`, { body: { approve: true, confirm: true } }));
    if (!r) return;
    if (r.interaction.status === "EXECUTED") toast("ok", "Approved. Credentials and permission re-checked, then the simulated booking was confirmed.");
    else toast("bad", `Blocked at execution time: ${r.interaction.decision_reason}. Nothing was booked.`);
  };
  const reject = async () => {
    if (!rejecting) return;
    const r = await act(() => api(`/approvals/${rejecting.id}/decision`, { body: { approve: false, confirm: true, note: note.trim() || undefined } }), "Request rejected. Nothing was executed.");
    if (r) { setRejecting(null); setNote(""); }
  };
  const decided = all.data?.filter((a) => a.status !== "pending") ?? [];
  return (
    <>
      <PageHeader title="Approval center" sub="Sensitive actions wait here until you decide. Nothing sensitive runs without your approval." />
      {pending.isLoading ? <Spinner /> : pending.error ? <ErrorBox error={pending.error} retry={pending.refetch} /> : !pending.data?.length ? (
        <Card><Empty icon={<ClipboardCheck className="h-5 w-5" />} title="Nothing waiting for you" body="When an agent asks to book or pay, the request shows up here with its identity checks and risk score." /></Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">{pending.data.map((a) => {
          const s = a.summary;
          return (
            <Card key={a.id} title={<span>{a.agent_name} wants to {actionLabel(a.operation).toLowerCase()}</span>} action={<span className="font-mono text-xs text-warn">{countdown(a.expires_at, now)} left</span>}>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-ink-faint">Amount</dt><dd className="text-xl font-bold">{inr(a.amount)}</dd></div>
                <div><dt className="text-ink-faint">Spending limit</dt><dd className="text-xl font-bold">{inr(a.spending_limit)}</dd></div>
                <div><dt className="text-ink-faint">Requesting agent identity</dt><dd><Badge>{s.requester_credential}</Badge></dd></div>
                <div><dt className="text-ink-faint">Hotel agent identity</dt><dd><Badge>{s.target_credential}</Badge></dd></div>
                <div><dt className="text-ink-faint">Permission</dt><dd><Badge>{s.permission_status}</Badge></dd></div>
                <div><dt className="text-ink-faint">Risk score</dt><dd><Badge>{s.risk.category}</Badge> <span className="font-mono text-xs">{a.risk_score}/100</span></dd></div>
                {s.params?.hotel_id && <div className="col-span-2"><dt className="text-ink-faint">What</dt><dd>{s.params.room_type} room, hotel {s.params.hotel_id}, {s.params.city}</dd></div>}
                <div className="col-span-2"><dt className="text-ink-faint">Why you are asked</dt><dd>{s.reason}</dd></div>
              </dl>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button onClick={() => approve(a)}><Check className="h-4 w-4" />Approve</Button>
                <Button variant="danger" onClick={() => setRejecting(a)}><X className="h-4 w-4" />Reject</Button>
                <Button variant="ghost" onClick={async () => setInspect(await api(`/approvals/${a.id}`))}><Eye className="h-4 w-4" />Inspect</Button>
              </div>
            </Card>);
        })}</div>
      )}

      <Card title="Decision history" className="mt-6" pad={false}>
        {!decided.length ? <Empty title="No decisions yet" /> : (
          <Table head={["Agent", "Operation", "Amount", "Risk", "Outcome", "Decided", "Note"]}>{decided.map((a) => (
            <tr key={a.id}><td className="px-3 py-2 font-semibold">{a.agent_name}</td><td className="px-3 py-2">{actionLabel(a.operation)}</td><td className="px-3 py-2">{inr(a.amount)}</td><td className="px-3 py-2">{a.risk_score}</td>
              <td className="px-3 py-2"><Badge>{a.status}</Badge></td><td className="px-3 py-2 text-xs">{fmtTime(a.decided_at)}</td><td className="max-w-[220px] truncate px-3 py-2 text-xs text-ink-dim" title={a.decision_note ?? ""}>{a.decision_note ?? "—"}</td></tr>))}</Table>
        )}
      </Card>
      <Card title="Simulated bookings" className="mt-4" pad={false}>
        {!bookings.data?.length ? <Empty title="No bookings" body="Approved booking requests appear here. They are simulated." /> : (
          <Table head={["Reference", "Hotel", "Room", "Amount", "Created"]}>{bookings.data.map((b) => <tr key={b.id}><td className="px-3 py-2 font-mono text-xs">{b.reference}</td><td className="px-3 py-2">{b.hotel_name}</td><td className="px-3 py-2">{b.room_type}</td><td className="px-3 py-2">{inr(b.amount)}</td><td className="px-3 py-2 text-xs">{fmtTime(b.created_at)}</td></tr>)}</Table>
        )}
      </Card>

      {inspect && <Modal title="Request details" onClose={() => setInspect(null)} wide><Trace steps={inspect.interaction.steps} animate={false} /></Modal>}
      {rejecting && (
        <Modal title="Reject this request?" onClose={() => setRejecting(null)} narrow>
          <p className="mb-3 text-sm text-ink-dim">{rejecting.agent_name} will be told no, and nothing will be booked or paid.</p>
          <Field label="Reason (optional)"><Textarea rows={3} className="font-sans text-sm" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} /></Field>
          <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setRejecting(null)}>Cancel</Button><Button variant="danger" onClick={reject}>Reject request</Button></div>
        </Modal>
      )}
    </>
  );
}
