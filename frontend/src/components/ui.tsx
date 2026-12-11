"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Copy, Check, Info, Loader2, X } from "lucide-react";
import { short } from "@/lib/format";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/* ---------- toasts + confirm ---------- */
type Toast = { id: number; tone: "ok" | "bad" | "info"; text: string };
type ConfirmOpts = { title: string; body?: React.ReactNode; confirmLabel: string; danger?: boolean };
const FeedbackCtx = createContext<{ toast: (tone: Toast["tone"], text: string) => void; confirm: (o: ConfirmOpts) => Promise<boolean> }>(null as never);
export const useFeedback = () => useContext(FeedbackCtx);

export function FeedbackProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dlg, setDlg] = useState<(ConfirmOpts & { resolve: (v: boolean) => void }) | null>(null);
  const toast = useCallback((tone: Toast["tone"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, tone, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "bad" ? 8000 : 4500);
  }, []);
  const confirm = useCallback((o: ConfirmOpts) => new Promise<boolean>((resolve) => setDlg({ ...o, resolve })), []);
  const close = (v: boolean) => { dlg?.resolve(v); setDlg(null); };
  return (
    <FeedbackCtx.Provider value={{ toast, confirm }}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} role="status" className={cx("flex items-start gap-2 rounded-lg border px-3 py-2.5 text-sm shadow-xl backdrop-blur", t.tone === "ok" && "border-ok/40 bg-navy-800/95 text-ink", t.tone === "bad" && "border-bad/50 bg-navy-800/95 text-ink", t.tone === "info" && "border-brand-blue/40 bg-navy-800/95 text-ink")}>
            {t.tone === "ok" ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" /> : t.tone === "bad" ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-bad" /> : <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-cyan" />}
            <span className="break-words">{t.text}</span>
          </div>
        ))}
      </div>
      {dlg && (
        <Modal title={dlg.title} onClose={() => close(false)} narrow>
          {dlg.body && <div className="mb-5 text-sm text-ink-dim">{dlg.body}</div>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => close(false)}>Cancel</Button>
            <Button variant={dlg.danger ? "danger" : "primary"} onClick={() => close(true)} autoFocus>{dlg.confirmLabel}</Button>
          </div>
        </Modal>
      )}
    </FeedbackCtx.Provider>
  );
}

/* ---------- primitives ---------- */
export function Button({ variant = "primary", loading, className, children, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "subtle"; loading?: boolean }) {
  const styles = {
    primary: "bg-gradient-to-r from-brand-blue to-brand-violet text-white hover:brightness-110 shadow-glow",
    ghost: "border border-line text-ink-dim hover:text-ink hover:bg-navy-700/60",
    subtle: "bg-navy-700/70 text-ink hover:bg-navy-600/70",
    danger: "bg-bad/15 text-bad border border-bad/40 hover:bg-bad/25",
  }[variant];
  return (
    <button {...p} disabled={p.disabled || loading} className={cx("inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50", styles, className)}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  );
}

export function Card({ title, action, children, className, pad = true }: { title?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={cx("rounded-xl border border-line bg-navy-800/70 backdrop-blur", className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>{action}
        </header>
      )}
      <div className={pad ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, sub, action }: { title: string; sub?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-2xl font-bold tracking-tight text-ink">{title}</h1>{sub && <p className="mt-1 max-w-2xl text-sm text-ink-dim">{sub}</p>}</div>
      {action}
    </div>
  );
}

const TONES: Record<string, string> = {
  ok: "bg-ok/12 text-ok border-ok/30", warn: "bg-warn/12 text-warn border-warn/30", bad: "bg-bad/12 text-bad border-bad/30",
  info: "bg-brand-blue/12 text-brand-cyan border-brand-blue/30", mute: "bg-navy-700 text-ink-dim border-line",
};
export function toneFor(s: string): keyof typeof TONES {
  const v = (s ?? "").toUpperCase();
  if (["VERIFIED", "ACTIVE", "EXECUTED", "APPROVED", "RECORDED", "OK", "LOW", "SUCCESS", "AUTHORIZED", "ONCHAIN_OK"].includes(v)) return "ok";
  if (["PENDING", "PENDING_APPROVAL", "MEDIUM", "AWAITING_OWNER_TX", "WARNING", "AWAITING HUMAN APPROVAL", "NONE"].includes(v)) return "warn";
  if (["REJECTED", "REVOKED", "EXPIRED", "INACTIVE", "FAILED", "HIGH", "CRITICAL", "HUMAN_REJECTED", "REVERTED", "INVALID_SIGNATURE", "UNKNOWN_ISSUER", "INVALID_SUBJECT", "NO_CREDENTIAL", "UNKNOWN_CREDENTIAL"].includes(v)) return "bad";
  return "mute";
}
export function Badge({ children, tone }: { children: React.ReactNode; tone?: keyof typeof TONES }) {
  const t = tone ?? toneFor(String(children));
  return <span className={cx("inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-semibold", TONES[t])}>{typeof children === "string" ? children.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase()) : children}</span>;
}

export function Stat({ label, value, icon, tone = "info", hint }: { label: string; value: React.ReactNode; icon: React.ReactNode; tone?: "info" | "ok" | "warn" | "bad"; hint?: string }) {
  const c = { info: "text-brand-cyan bg-brand-blue/10", ok: "text-ok bg-ok/10", warn: "text-warn bg-warn/10", bad: "text-bad bg-bad/10" }[tone];
  return (
    <div className="rounded-xl border border-line bg-navy-800/70 p-4">
      <div className="flex items-center justify-between"><span className="text-sm text-ink-dim">{label}</span><span className={cx("rounded-lg p-2", c)}>{icon}</span></div>
      <div className="mt-2 text-3xl font-bold tabular-nums text-ink">{value}</div>
      {hint && <div className="mt-1 text-xs text-ink-faint">{hint}</div>}
    </div>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string | null; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-ink-dim">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-ink-faint">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-bad" role="alert">{error}</span>}
    </label>
  );
}
const inputCls = "w-full rounded-lg border border-line bg-navy-900 px-3 py-2 text-sm text-ink placeholder:text-ink-faint focus:border-brand-blue focus:outline-none focus:ring-2 focus:ring-brand-blue/30";
export const Input = (p: React.InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(inputCls, p.className)} />;
export const Select = (p: React.SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(inputCls, p.className)} />;
export const Textarea = (p: React.TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cx(inputCls, "font-mono text-xs", p.className)} />;

export function Spinner({ label = "Loading" }: { label?: string }) {
  return <div className="flex items-center justify-center gap-2 py-10 text-sm text-ink-dim" role="status"><Loader2 className="h-4 w-4 animate-spin" />{label}…</div>;
}
export function Empty({ icon, title, body, action }: { icon?: React.ReactNode; title: string; body?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
      {icon && <div className="rounded-full bg-navy-700 p-3 text-ink-dim">{icon}</div>}
      <p className="font-semibold text-ink">{title}</p>{body && <p className="max-w-sm text-sm text-ink-dim">{body}</p>}{action && <div className="mt-2">{action}</div>}
    </div>
  );
}
export function ErrorBox({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-bad/40 bg-bad/10 p-3 text-sm text-ink" role="alert">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-bad" />
      <div className="flex-1">{(error as Error)?.message ?? "Something went wrong"}</div>
      {retry && <button onClick={retry} className="font-semibold text-brand-cyan hover:underline">Retry</button>}
    </div>
  );
}

export function CopyText({ text, label, mono = true, chars = [10, 8] }: { text?: string | null; label?: string; mono?: boolean; chars?: number | [number, number] }) {
  const [head, tail] = Array.isArray(chars) ? chars : [chars, Math.min(chars, 8)];
  const [done, setDone] = useState(false);
  if (!text) return <span className="text-ink-faint">—</span>;
  return (
    <button type="button" title={`Copy ${label ?? "value"}`} onClick={() => { navigator.clipboard?.writeText(text); setDone(true); setTimeout(() => setDone(false), 1200); }}
      className={cx("inline-flex items-center gap-1.5 rounded px-1 py-0.5 text-left text-ink-dim hover:bg-navy-700 hover:text-ink", mono && "font-mono text-xs")}>
      {short(text, head, tail)}{done ? <Check className="h-3 w-3 text-ok" /> : <Copy className="h-3 w-3 opacity-60" />}
    </button>
  );
}

export function Modal({ title, onClose, children, narrow, wide }: { title: string; onClose: () => void; children: React.ReactNode; narrow?: boolean; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    ref.current?.focus();
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={cx("max-h-[90vh] w-full overflow-y-auto rounded-xl border border-line bg-navy-800 p-5 shadow-2xl outline-none", narrow ? "max-w-md" : wide ? "max-w-4xl" : "max-w-xl")}>
        <div className="mb-4 flex items-center justify-between"><h3 className="text-lg font-semibold text-ink">{title}</h3><button onClick={onClose} aria-label="Close" className="rounded p-1 text-ink-dim hover:bg-navy-700 hover:text-ink"><X className="h-4 w-4" /></button></div>
        {children}
      </div>
    </div>
  );
}

export function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead><tr className="border-b border-line text-xs text-ink-faint">{head.map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-line/70">{children}</tbody>
      </table>
    </div>
  );
}
