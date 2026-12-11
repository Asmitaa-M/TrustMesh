"use client";
import { useState } from "react";
import { motion } from "framer-motion";
import { AlertOctagon, CheckCircle2, ChevronDown, CircleDashed, Clock3, XCircle } from "lucide-react";
import { cx } from "./ui";
import type { Obj } from "@/lib/api";

const ICON: Record<string, React.ReactNode> = {
  ok: <CheckCircle2 className="h-5 w-5 text-ok" />, fail: <XCircle className="h-5 w-5 text-bad" />,
  pending: <Clock3 className="h-5 w-5 text-warn" />, info: <CircleDashed className="h-5 w-5 text-brand-cyan" />,
};

/** The verification trace: each message between agents and TrustMesh, in order, with the checks behind every verdict. */
export default function Trace({ steps, animate = true }: { steps: Obj[]; animate?: boolean }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!steps?.length) return <p className="text-sm text-ink-dim">No steps recorded.</p>;
  return (
    <ol className="relative space-y-1">
      <span className="absolute bottom-3 left-[18px] top-3 w-px bg-line" aria-hidden />
      {steps.map((s, i) => {
        const checks: Obj[] | undefined = s.data?.checks;
        const expandable = Boolean(checks?.length || s.data?.anomalies?.length || s.data?.details);
        const isDecision = s.kind === "DECISION";
        return (
          <motion.li key={`${s.n}-${s.title}`} initial={animate ? { opacity: 0, x: -8 } : false} animate={{ opacity: 1, x: 0 }} transition={{ delay: animate ? i * 0.09 : 0, duration: 0.25 }}
            className={cx("relative rounded-lg pl-10 pr-3 py-2", isDecision && "border", isDecision && (s.status === "ok" ? "border-ok/40 bg-ok/10" : "border-bad/40 bg-bad/10"))}>
            <span className="absolute left-2 top-2.5 rounded-full bg-navy-900">{isDecision && s.status === "fail" ? <AlertOctagon className="h-5 w-5 text-bad" /> : ICON[s.status] ?? ICON.info}</span>
            <div className="flex flex-wrap items-baseline gap-x-2 text-xs text-ink-faint">
              <span className="font-semibold text-ink-dim">{s.actor}</span><span>to</span><span className="font-semibold text-ink-dim">{s.to}</span>
              <span className="font-mono">{String(s.kind).toLowerCase().replace(/_/g, " ")}</span>{s.ts && <span className="ml-auto font-mono">{s.ts}</span>}
            </div>
            <p className={cx("text-sm", isDecision ? "font-bold text-ink" : "text-ink")}>{s.title}</p>
            {s.detail && !checks && <p className="mt-0.5 break-words text-xs text-ink-dim">{s.detail}</p>}
            {expandable && (
              <button onClick={() => setOpen(open === i ? null : i)} className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-brand-cyan hover:underline" aria-expanded={open === i}>
                {open === i ? "Hide checks" : "Show checks"}<ChevronDown className={cx("h-3 w-3 transition", open === i && "rotate-180")} />
              </button>
            )}
            {open === i && (
              <div className="mt-2 space-y-1 rounded-lg bg-navy-900/80 p-2.5 text-xs">
                {checks?.map((c) => <div key={c.name} className="flex gap-2"><span className={c.passed ? "text-ok" : "text-bad"}>{c.passed ? "pass" : "fail"}</span><span className="w-20 shrink-0 font-semibold text-ink-dim">{c.name}</span><span className="text-ink-dim">{c.detail}</span></div>)}
                {s.data?.anomalies?.map((a: Obj) => <div key={a.rule} className="flex gap-2"><span className="text-warn">+{a.weight}</span><span className="text-ink-dim">{a.description}</span></div>)}
                {s.data?.details && <pre className="overflow-x-auto font-mono text-ink-dim">{JSON.stringify(s.data.details, null, 2)}</pre>}
              </div>
            )}
          </motion.li>
        );
      })}
    </ol>
  );
}
