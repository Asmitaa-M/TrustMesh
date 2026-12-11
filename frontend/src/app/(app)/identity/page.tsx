"use client";
import { useState } from "react";
import { Card, Button, CopyText, ErrorBox, Field, Input, PageHeader, Spinner, Badge } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useAct, useGet } from "@/lib/hooks";
import { api, Obj } from "@/lib/api";
import { fmtTime } from "@/lib/format";

export default function Identity() {
  const { user, mode, refresh, signOut } = useAuth();
  const chain = useGet("/chain/info");
  const act = useAct();
  const [name, setName] = useState(user?.display_name ?? "");
  const [err, setErr] = useState<string | null>(null);
  if (!user) return null;
  const save = async () => {
    if (name.trim().length < 1 || name.length > 80) { setErr("Enter a name between 1 and 80 characters."); return; }
    setErr(null);
    await act(async () => { await api("/me", { method: "PATCH", body: { display_name: name.trim() } }); await refresh(); }, "Name saved");
  };
  return (
    <>
      <PageHeader title="Wallet and identity" sub="Your wallet proves who you are. Everything your agents do traces back to this identity." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Your identity">
          <dl className="space-y-3 text-sm">
            <div><dt className="text-ink-faint">Wallet address</dt><dd className="mt-0.5 break-all font-mono text-xs">{user.wallet_address}</dd></div>
            <div><dt className="text-ink-faint">Decentralized identifier (DID)</dt><dd className="mt-0.5 break-all font-mono text-xs">{user.did}</dd><p className="mt-1 text-xs text-ink-faint">Uses the registered <span className="font-mono">did:pkh</span> method for blockchain accounts.</p></div>
            <div><dt className="text-ink-faint">Member since</dt><dd>{fmtTime((user as Obj).created_at)}</dd></div>
            <div className="flex items-center gap-2"><dt className="text-ink-faint">Sign-in method</dt><dd><Badge tone={mode === "demo" ? "warn" : "ok"}>{mode === "demo" ? "Demo wallet (public test key)" : "MetaMask"}</Badge></dd></div>
          </dl>
          <div className="mt-5 max-w-sm space-y-2">
            <Field label="Display name" error={err}><Input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} /></Field>
            <Button onClick={save}>Save name</Button>
          </div>
        </Card>
        <Card title="Network and session">
          {chain.isLoading ? <Spinner /> : chain.error ? <ErrorBox error={chain.error} /> : (
            <dl className="space-y-3 text-sm">
              <div className="flex items-center gap-2"><dt className="text-ink-faint">Chain</dt><dd><Badge tone={chain.data?.connected ? "ok" : "warn"}>{chain.data?.connected ? "Connected" : "Not connected"}</Badge></dd></div>
              <div><dt className="text-ink-faint">Network</dt><dd>{chain.data?.network} (chain ID {chain.data?.chain_id})</dd></div>
              {chain.data?.connected && Object.entries(chain.data.contracts as Record<string, string>).map(([k, v]) => <div key={k}><dt className="text-ink-faint">{k}</dt><dd><CopyText text={v} label={k} chars={12} /></dd></div>)}
              {chain.data?.custodial_demo_signing && <p className="rounded-lg border border-warn/30 bg-warn/5 p-3 text-xs text-ink-dim">Demo signing is on: for the public test wallets, the backend submits on-chain transactions on your behalf. With a real MetaMask wallet, on-chain steps wait for your own transaction.</p>}
            </dl>
          )}
          <Button className="mt-5" variant="ghost" onClick={signOut}>Sign out</Button>
        </Card>
      </div>
    </>
  );
}
