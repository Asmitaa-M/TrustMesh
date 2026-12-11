"use client";
import { useState } from "react";
import { CheckCircle2, ScanSearch, TriangleAlert, XCircle } from "lucide-react";
import { Badge, Button, Card, Field, PageHeader, Select, Textarea, useFeedback } from "@/components/ui";
import { useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";

const HELP: Record<string, string> = {
  VERIFIED: "Every check passed. The signature matches, the issuer is trusted, the credential is current and bound to a registered agent and owner.",
  INVALID_SIGNATURE: "The contents do not match the signature. The credential was changed after it was signed, or it was never signed by the issuer.",
  EXPIRED: "The signature is valid but the credential is past its expiry date.",
  REVOKED: "The owner or issuer revoked this credential.",
  UNKNOWN_ISSUER: "The issuer is not in TrustMesh's trusted issuer registry.",
  INVALID_SUBJECT: "The credential does not match a registered, active agent with the same key and owner.",
  UNKNOWN_CREDENTIAL: "The credential is not in the issuer's status registry, so its state cannot be trusted.",
};

export default function Verify() {
  const creds = useGet<Obj[]>("/credentials");
  const { toast } = useFeedback();
  const [text, setText] = useState("");
  const [result, setResult] = useState<Obj | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const parse = (): Obj | null => { try { const v = JSON.parse(text); if (typeof v !== "object" || v === null || Array.isArray(v)) throw new Error(); return v; } catch { setErr("Paste a credential as a JSON object."); return null; } };
  const run = async () => {
    setErr(null); const c = parse(); if (!c) return;
    setBusy(true);
    try { setResult(await api("/credentials/verify", { body: { credential: c }, auth: false })); } catch (e) { toast("bad", (e as Error).message); } finally { setBusy(false); }
  };
  const tamper = () => {
    setErr(null); const c = parse(); if (!c) return;
    const subj = (c.credentialSubject ??= {});
    subj.capabilities = [...(subj.capabilities ?? []), "admin_override"];
    setText(JSON.stringify(c, null, 2)); setResult(null);
    toast("info", "Added “admin_override” to the capabilities without re-signing. Verify it to see the signature fail.");
  };
  return (
    <>
      <PageHeader title="Verify identity" sub="Paste any agent credential to check it. This works without signing in, because verification should be open to everyone." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Credential">
          <div className="space-y-3">
            <Field label="Load one of your credentials"><Select value="" onChange={(e) => { const c = creds.data?.find((x) => x.id === e.target.value); if (c) { setText(JSON.stringify(c.credential, null, 2)); setResult(null); } }}>
              <option value="">Choose…</option>{creds.data?.map((c) => <option key={c.id} value={c.id}>{c.agent_name} · {c.status}</option>)}</Select></Field>
            <Field label="Credential JSON" error={err}><Textarea rows={16} value={text} onChange={(e) => { setText(e.target.value); setResult(null); }} spellCheck={false} placeholder='{"@context": [...], "issuer": "did:trustmesh:issuer:…", "proof": {…}}' /></Field>
            <div className="flex flex-wrap gap-2"><Button onClick={run} loading={busy}><ScanSearch className="h-4 w-4" />Verify credential</Button><Button variant="ghost" onClick={tamper} disabled={!text}>Tamper with it</Button></div>
          </div>
        </Card>
        <Card title="Result">
          {!result ? <p className="py-10 text-center text-sm text-ink-dim">Load or paste a credential, then verify it. Try tampering to see a forgery get caught.</p> : (
            <div className="space-y-4">
              <div className={`flex items-start gap-3 rounded-xl border p-4 ${result.valid ? "border-ok/40 bg-ok/10" : "border-bad/40 bg-bad/10"}`}>
                {result.valid ? <CheckCircle2 className="h-6 w-6 text-ok" /> : <TriangleAlert className="h-6 w-6 text-bad" />}
                <div><p className="text-lg font-bold">{result.status.replace(/_/g, " ")}</p><p className="mt-1 text-sm text-ink-dim">{HELP[result.status]}</p></div>
              </div>
              <ul className="space-y-2">{result.checks.map((c: Obj) => (
                <li key={c.name} className="flex items-start gap-2 text-sm">{c.passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-bad" />}<span><span className="font-semibold">{c.name}</span> <span className="text-ink-dim">{c.detail}</span></span></li>))}</ul>
              <div className="flex flex-wrap gap-2 text-xs text-ink-faint"><Badge tone="mute">checked {result.verified_at}</Badge>{result.subject && <Badge tone="mute">{result.subject.slice(0, 34)}…</Badge>}</div>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
