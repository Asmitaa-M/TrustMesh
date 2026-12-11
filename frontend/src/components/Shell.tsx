"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Activity, BadgeCheck, Bot, ClipboardCheck, FileKey2, FlaskConical, Gauge, LayoutDashboard, LogOut, Menu, Network, ScanSearch, ScrollText, Settings, ShieldAlert, ShieldCheck, ShieldX, Wallet, X } from "lucide-react";
import { api, Obj } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { short } from "@/lib/format";
import { Badge, Button, Spinner, cx } from "./ui";

const NAV = [
  { group: "Overview", items: [{ href: "/dashboard", label: "Dashboard", icon: LayoutDashboard }, { href: "/identity", label: "Wallet and identity", icon: Wallet }] },
  { group: "Agents", items: [{ href: "/agents", label: "Agent registry", icon: Bot }, { href: "/credentials", label: "Credentials", icon: FileKey2 }, { href: "/verify", label: "Verify identity", icon: ScanSearch }] },
  { group: "Control", items: [{ href: "/permissions", label: "Permissions", icon: ShieldCheck }, { href: "/approvals", label: "Approval center", icon: ClipboardCheck }, { href: "/revocation", label: "Revocation", icon: ShieldX }] },
  { group: "Intelligence", items: [{ href: "/interact", label: "Agent interaction", icon: Network }, { href: "/risk", label: "Risk intelligence", icon: Gauge }, { href: "/lab", label: "Security lab", icon: FlaskConical }] },
  { group: "Trust record", items: [{ href: "/audit", label: "Audit explorer", icon: ScrollText }, { href: "/settings", label: "System status", icon: Settings }] },
];

export function SignIn() {
  const { signInMetaMask, signInDemo, busy, error } = useAuth();
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md rounded-2xl border border-line bg-navy-800/80 p-6 shadow-2xl backdrop-blur">
        <div className="mb-5 flex items-center gap-2"><BadgeCheck className="h-7 w-7 text-brand-cyan" /><span className="text-xl font-bold">TrustMesh</span></div>
        <h1 className="text-lg font-semibold">Sign in with your wallet</h1>
        <p className="mt-1 text-sm text-ink-dim">You sign a one-time message to prove you control the wallet. It costs no gas, and TrustMesh never sees your private key or seed phrase.</p>
        {error && <div role="alert" className="mt-4 rounded-lg border border-bad/40 bg-bad/10 p-3 text-sm">{error}</div>}
        <Button className="mt-5 w-full" onClick={signInMetaMask} loading={busy}>Connect MetaMask</Button>
        <div className="my-5 flex items-center gap-3 text-xs text-ink-faint"><span className="h-px flex-1 bg-line" />or use a demo wallet<span className="h-px flex-1 bg-line" /></div>
        <div className="grid grid-cols-2 gap-2">
          <Button variant="subtle" onClick={() => signInDemo(1)} disabled={busy}>Owner (demo wallet 1)</Button>
          <Button variant="subtle" onClick={() => signInDemo(4)} disabled={busy}>Other user (demo wallet 4)</Button>
        </div>
        <p className="mt-3 text-xs text-ink-faint">Demo wallets are publicly known test accounts on the local chain. They hold no value. Never send real funds to them.</p>
        <Link href="/" className="mt-5 block text-center text-sm text-ink-dim hover:text-ink">Back to the overview</Link>
      </div>
    </main>
  );
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const { user, ready, signOut, mode } = useAuth();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const chain = useQuery({ queryKey: ["chain"], queryFn: () => api<Obj>("/chain/info"), enabled: !!user, refetchInterval: 15000 });
  const pending = useQuery({ queryKey: ["pending-count"], queryFn: () => api<Obj[]>("/approvals?status=pending"), enabled: !!user, refetchInterval: 8000 });
  if (!ready) return <div className="min-h-screen"><Spinner label="Restoring session" /></div>;
  if (!user) return <SignIn />;
  const nav = (
    <nav className="space-y-5" aria-label="Main">
      {NAV.map((g) => (
        <div key={g.group}>
          <p className="mb-1 px-3 text-xs font-semibold text-ink-faint">{g.group}</p>
          {g.items.map((it) => {
            const active = path === it.href || path.startsWith(it.href + "/");
            return (
              <Link key={it.href} href={it.href} onClick={() => setOpen(false)} aria-current={active ? "page" : undefined}
                className={cx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition", active ? "bg-brand-blue/15 font-semibold text-ink ring-1 ring-brand-blue/40" : "text-ink-dim hover:bg-navy-700/60 hover:text-ink")}>
                <it.icon className="h-4 w-4" />{it.label}
                {it.href === "/approvals" && (pending.data?.length ?? 0) > 0 && <span className="ml-auto rounded-full bg-warn px-1.5 text-xs font-bold text-navy-950">{pending.data?.length}</span>}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="sticky top-0 hidden h-screen overflow-y-auto border-r border-line bg-navy-900/80 p-4 lg:block">
        <Link href="/" className="mb-6 flex items-center gap-2 px-2"><BadgeCheck className="h-6 w-6 text-brand-cyan" /><span className="text-lg font-bold">TrustMesh</span></Link>{nav}
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden"><div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-72 overflow-y-auto border-r border-line bg-navy-900 p-4"><button className="mb-4 rounded p-1 text-ink-dim" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>{nav}</aside></div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-navy-950/80 px-4 py-3 backdrop-blur">
          <button className="rounded p-1 text-ink-dim lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {chain.data && (chain.data.connected
              ? <Badge tone="ok"><Activity className="mr-1 h-3 w-3" />{chain.data.network} · block {chain.data.block_number}</Badge>
              : <Badge tone="warn"><ShieldAlert className="mr-1 h-3 w-3" />chain offline</Badge>)}
            <span className="hidden text-sm text-ink-dim sm:inline">{user.display_name}</span>
            <span className="rounded-lg border border-line bg-navy-800 px-2 py-1 font-mono text-xs text-ink-dim" title={user.wallet_address}>{short(user.wallet_address, 6, 4)}{mode === "demo" && " · demo"}</span>
            <Button variant="ghost" onClick={signOut} aria-label="Sign out"><LogOut className="h-4 w-4" /></Button>
          </div>
        </header>
        <main className="mx-auto max-w-7xl p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
