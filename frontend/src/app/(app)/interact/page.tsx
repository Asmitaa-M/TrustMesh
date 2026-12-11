"use client";
import Link from "next/link";
import { useState } from "react";
import { Bot, Send, Sparkles } from "lucide-react";
import Trace from "@/components/Trace";
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Select, Spinner, Textarea, useFeedback } from "@/components/ui";
import { useAct, useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { ACTIONS, actionLabel, fmtTime, inr } from "@/lib/format";

const QUICK = [
  { label: "Swosti Premium Standard (₹4,500)", hotel_id: "htl-002", room_type: "Standard", amount: 4500 },
  { label: "Mayfair Lagoon Deluxe (₹7,000)", hotel_id: "htl-001", room_type: "Deluxe", amount: 7000 },
  { label: "Lotus Stay Economy (₹1,900)", hotel_id: "htl-005", room_type: "Economy", amount: 1900 },
];

function Outcome({ it }: { it: Obj }) {
  const tone = it.status === "EXECUTED" ? "border-ok/40 bg-ok/10" : it.status === "PENDING_APPROVAL" ? "border-warn/40 bg-warn/10" : "border-bad/40 bg-bad/10";
  return (
    <div className={`rounded-xl border p-3 ${tone}`}>
      <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-lg font-bold">{it.decision_label}</p><div className="flex gap-2">{it.risk && <Badge>{`risk ${it.risk.score} ${it.risk.category}`}</Badge>}<Badge>{it.status}</Badge></div></div>
      <p className="mt-1 text-sm text-ink-dim">{it.decision_reason}</p>
      {it.status === "PENDING_APPROVAL" && <Link href="/approvals" className="mt-2 inline-block text-sm font-semibold text-brand-cyan hover:underline">Open the approval center</Link>}
      {it.result?.reference && <p className="mt-1 text-sm">Simulated booking <span className="font-mono">{it.result.reference}</span> at {it.result.hotel_name}</p>}
      {it.result?.hotels && <p className="mt-1 text-sm">{it.result.hotels.length} hotels found</p>}
    </div>
  );
}

export default function Interact() {
  const agents = useGet<Obj[]>("/agents?scope=all&status=active");
  const mine = agents.data?.filter((a) => a.is_mine) ?? [];
  const others = agents.data?.filter((a) => !a.is_mine) ?? [];
  const history = useGet<Obj[]>("/interactions?limit=20", 10000);
  const act = useAct(); const { toast } = useFeedback();
  const [prompt, setPrompt] = useState("Find a hotel in Bhubaneswar and request a booking. My maximum budget is ₹5,000.");
  const [taskAgent, setTaskAgent] = useState("");
  const [task, setTask] = useState<Obj | null>(null); const [taskBusy, setTaskBusy] = useState(false);
  const [m, setM] = useState({ requester: "", target: "", action: "request_booking", amount: "4500", quick: "0", city: "Bhubaneswar" });
  const [manual, setManual] = useState<Obj | null>(null); const [manBusy, setManBusy] = useState(false);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [detail, setDetail] = useState<Obj | null>(null);
  const bookingAgent = taskAgent || mine.find((a) => a.kind === "personal_booking")?.id || mine[0]?.id || "";

  const runTask = async () => {
    if (prompt.trim().length < 5) return setErrs({ prompt: "Describe what you want, for example the city and your budget." });
    if (!bookingAgent) return setErrs({ prompt: "Create a booking agent first." });
    setErrs({}); setTaskBusy(true); setTask(null);
    const r = await act(() => api<Obj>("/tasks/hotel-booking", { body: { prompt, agent_id: bookingAgent } }));
    setTaskBusy(false);
    if (r) { setTask(r); toast(r.outcome.status === "PENDING_APPROVAL" ? "info" : r.outcome.status === "EXECUTED" ? "ok" : "bad", r.outcome.label); }
  };
  const runManual = async () => {
    const e: Record<string, string> = {}; const amt = Number(m.amount); const req = m.requester || mine[0]?.id;
    if (!req) e.requester = "Choose one of your agents.";
    if (!Number.isInteger(amt) || amt < 0) e.amount = "Enter a whole rupee amount (0 or more).";
    setErrs(e); if (Object.keys(e).length) return;
    const q = QUICK[Number(m.quick)];
    const sensitive = m.action === "request_booking" || m.action === "request_payment";
    setManBusy(true); setManual(null);
    const r = await act(() => api<Obj>("/interactions", { body: { requester_agent_id: req, target_agent_id: m.target || null, action: m.action, amount: amt,
      params: { city: m.city, max_price: 5000, ...(sensitive ? { hotel_id: q.hotel_id, room_type: q.room_type } : {}), ...(m.action === "access_data" ? { data_field: "passport_number" } : {}), ...(m.action === "read_hotel_info" ? { hotel_id: q.hotel_id } : {}) } } }));
    setManBusy(false); if (r) setManual(r);
  };
  return (
    <>
      <PageHeader title="Agent interaction" sub="Watch one agent ask another to do something. Every step of the verification is shown." />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-brand-violet" />Ask your booking agent</span>}>
          <div className="space-y-3">
            <Field label="Agent"><Select value={bookingAgent} onChange={(e) => setTaskAgent(e.target.value)}>{mine.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
            <Field label="What do you want?" error={errs.prompt}><Textarea rows={3} className="font-sans text-sm" value={prompt} onChange={(e) => setPrompt(e.target.value)} maxLength={500} /></Field>
            <Button onClick={runTask} loading={taskBusy}><Send className="h-4 w-4" />Run workflow</Button>
            <p className="text-xs text-ink-faint">The agent searches, compares prices and requests a booking from the hotel agent. It needs a permission that covers those actions.</p>
          </div>
          {task && (
            <div className="mt-5 space-y-4 border-t border-line pt-4">
              <p className="text-sm text-ink-dim">Understood: <span className="text-ink">{task.intent.city}</span>, budget <span className="text-ink">{inr(task.intent.budget)}</span> <Badge tone="mute">{task.intent.source}</Badge></p>
              {task.selected && <p className="text-sm">Best option within budget: <span className="font-semibold">{task.selected.hotel_name}</span>, {task.selected.room_type}, {inr(task.selected.price)}</p>}
              {task.interactions.map((it: Obj) => (
                <div key={it.id} className="space-y-2"><p className="text-sm font-semibold">{actionLabel(it.action)}</p><Outcome it={it} /><details className="rounded-lg border border-line p-2"><summary className="cursor-pointer text-sm text-brand-cyan">Verification trace</summary><div className="mt-3"><Trace steps={it.steps} animate={false} /></div></details></div>))}
              <p className="text-sm font-semibold">{task.outcome.label}</p>
            </div>
          )}
        </Card>

        <Card title={<span className="flex items-center gap-2"><Bot className="h-4 w-4 text-brand-cyan" />Manual request</span>}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Requesting agent (yours)" error={errs.requester}><Select value={m.requester || mine[0]?.id || ""} onChange={(e) => setM({ ...m, requester: e.target.value })}>{mine.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
            <Field label="Target agent"><Select value={m.target} onChange={(e) => setM({ ...m, target: e.target.value })}><option value="">Discover by capability</option>{others.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
            <Field label="Action"><Select value={m.action} onChange={(e) => setM({ ...m, action: e.target.value })}>{ACTIONS.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}</Select></Field>
            <Field label="Amount (₹)" error={errs.amount}><Input inputMode="numeric" value={m.amount} onChange={(e) => setM({ ...m, amount: e.target.value })} /></Field>
            <Field label="Hotel and room"><Select value={m.quick} onChange={(e) => setM({ ...m, quick: e.target.value, amount: String(QUICK[Number(e.target.value)].amount) })}>{QUICK.map((q, i) => <option key={q.hotel_id} value={i}>{q.label}</option>)}</Select></Field>
            <Field label="City"><Input value={m.city} onChange={(e) => setM({ ...m, city: e.target.value })} /></Field>
          </div>
          <Button className="mt-4" onClick={runManual} loading={manBusy}>Send request</Button>
          {manual && <div className="mt-5 space-y-3 border-t border-line pt-4"><Outcome it={manual} /><Trace steps={manual.steps} /></div>}
        </Card>
      </div>

      <Card title="Recent interactions" className="mt-4" pad={false}>
        {history.isLoading ? <Spinner /> : !history.data?.length ? <Empty title="Nothing yet" body="Run the workflow above to see agents talk." /> : (
          <ul className="divide-y divide-line/70">{history.data.map((i) => (
            <li key={i.id}><button className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-left text-sm hover:bg-navy-700/30" onClick={async () => setDetail(await api(`/interactions/${i.id}`))}>
              <span className="font-semibold">{i.requester?.name}</span><span className="text-ink-faint">to</span><span>{i.target?.name}</span><span>{actionLabel(i.action)}{i.amount ? ` · ${inr(i.amount)}` : ""}</span>
              <span className="ml-auto flex items-center gap-2"><span className="text-xs text-ink-faint">{fmtTime(i.created_at)}</span><Badge>{i.status}</Badge></span></button></li>))}</ul>
        )}
      </Card>
      {detail && <Modal title="Interaction trace" onClose={() => setDetail(null)} wide><div className="space-y-3"><Outcome it={detail} />{detail.risk_detail && <p className="text-sm text-ink-dim">{detail.risk_detail.explanation}</p>}<Trace steps={detail.steps} animate={false} /></div></Modal>}
    </>
  );
}
