import Link from "next/link";
import { BadgeCheck, Ban, FileCheck2, Fingerprint, Link2, ShieldCheck, UserCheck } from "lucide-react";
import Trace from "@/components/Trace";

const SAMPLE = [
  { n: 1, actor: "PersonalBookingAgent", to: "HotelServiceAgent", kind: "IDENTITY_REQUEST", title: "Asks the hotel agent who it is", status: "info", ts: "" },
  { n: 2, actor: "TrustMesh", to: "HotelServiceAgent", kind: "CREDENTIAL_VERIFIED", title: "Credential verified: signature, issuer, expiry, revocation, owner", status: "ok", ts: "" },
  { n: 3, actor: "TrustMesh", to: "HotelServiceAgent", kind: "PROOF_OF_POSSESSION", title: "Agent signs a fresh challenge with its own key", status: "ok", ts: "" },
  { n: 4, actor: "PersonalBookingAgent", to: "Policy engine", kind: "PERMISSION_CHECK", title: "Booking of ₹7,000 against a ₹5,000 limit", status: "fail", ts: "" },
  { n: 5, actor: "TrustMesh", to: "PersonalBookingAgent", kind: "DECISION", title: "REJECTED BY POLICY ENGINE", status: "fail", ts: "" },
];

const PIPELINE = [
  ["Credential signature", "The credential's Ed25519 signature must match its exact contents. Change one character and it fails."],
  ["Issuer, expiry, revocation", "Only trusted issuers count. Expired or revoked credentials are refused the moment they change."],
  ["Owner and subject binding", "The credential must belong to the registered agent, its key and its owner."],
  ["Proof of possession", "The agent signs a fresh challenge, so a copied credential is useless without the agent's private key."],
  ["Delegated permission", "A deterministic policy engine checks action, spending limit, scope and expiry. Nothing can override it."],
  ["Risk rules", "Weighted rules score each request from 0 to 100. A language model may explain the score; it never decides."],
  ["Human approval", "Bookings and payments wait for the owner. Credentials and permissions are re-checked at the moment of approval."],
];
const SCENARIOS = ["Authorized booking within budget", "Budget violation", "Forged credential", "Revoked permission", "Expired credential", "Unauthorized wallet", "Human rejection", "Suspicious probing"];

export default function Landing() {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <div className="flex items-center gap-2"><BadgeCheck className="h-7 w-7 text-brand-cyan" /><span className="text-xl font-bold">TrustMesh</span></div>
        <nav className="flex items-center gap-4 text-sm"><Link href="/lab" className="text-ink-dim hover:text-ink">Security lab</Link>
          <Link href="/dashboard" className="rounded-lg bg-gradient-to-r from-brand-blue to-brand-violet px-4 py-2 font-semibold text-white">Open dashboard</Link></nav>
      </header>

      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-16 pt-10 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <h1 className="text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl">Check who an AI agent is before it acts.</h1>
          <p className="mt-5 max-w-xl text-lg text-ink-dim">Agents now talk to other agents and spend money for us. TrustMesh verifies each agent&apos;s identity, owner and permissions on every request, asks you before anything sensitive happens, and writes the outcome to a tamper-evident record anchored on a blockchain.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link href="/dashboard" className="rounded-lg bg-gradient-to-r from-brand-blue to-brand-violet px-5 py-2.5 font-semibold text-white shadow-glow">Open the dashboard</Link>
            <Link href="/lab" className="rounded-lg border border-line px-5 py-2.5 font-semibold text-ink-dim hover:text-ink">Run the 8 attack scenarios</Link>
          </div>
          <p className="mt-5 text-sm text-ink-faint">Demo workflow: a booking agent finds a hotel in Bhubaneswar within ₹5,000 and a hotel agent serves it. Hotels are synthetic and bookings are simulated. No real payment is ever made.</p>
        </div>
        <div className="rounded-2xl border border-line bg-navy-800/80 p-4 shadow-glow">
          <p className="mb-3 text-sm font-semibold text-ink-dim">A request that TrustMesh refuses</p>
          <Trace steps={SAMPLE} />
        </div>
      </section>

      <section className="border-y border-line bg-navy-900/60">
        <div className="mx-auto max-w-6xl px-5 py-14">
          <h2 className="text-2xl font-bold">What happens to every request</h2>
          <p className="mt-2 max-w-2xl text-ink-dim">Checks run in this order and stop at the first failure. An agent never gets in because it says it is trustworthy.</p>
          <ol className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {PIPELINE.map(([t, d], i) => (
              <li key={t} className="rounded-xl border border-line bg-navy-800/70 p-4"><div className="flex items-center gap-2 font-semibold"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-blue/20 text-xs text-brand-cyan">{i + 1}</span>{t}</div><p className="mt-2 text-sm text-ink-dim">{d}</p></li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-10 px-5 py-14 lg:grid-cols-2">
        <div>
          <h2 className="text-2xl font-bold">Try to break it</h2>
          <p className="mt-2 text-ink-dim">The security lab runs these through the real services and the local blockchain, then shows the full trace for each.</p>
          <ul className="mt-5 grid gap-2 sm:grid-cols-2">{SCENARIOS.map((s) => <li key={s} className="flex items-center gap-2 rounded-lg border border-line bg-navy-800/60 px-3 py-2 text-sm"><Ban className="h-4 w-4 text-brand-violet" />{s}</li>)}</ul>
        </div>
        <div>
          <h2 className="text-2xl font-bold">Built from</h2>
          <ul className="mt-5 space-y-3 text-sm">
            {[[Fingerprint, "Wallet sign-in and DID-style identifiers for owners and agents"], [FileCheck2, "Signed verifiable-credential-style identity documents (Ed25519)"], [ShieldCheck, "Solidity contracts for agent registry, permissions and audit anchors"], [UserCheck, "An approval center where the owner has the final say"], [Link2, "A hash-chained audit log whose hashes are recorded on-chain"]].map(([Icon, t], i) => {
              const I = Icon as typeof Fingerprint; return <li key={i} className="flex items-start gap-3"><I className="mt-0.5 h-4 w-4 shrink-0 text-brand-cyan" /><span className="text-ink-dim">{t as string}</span></li>;
            })}
          </ul>
          <div className="mt-6 rounded-xl border border-warn/30 bg-warn/5 p-4 text-sm text-ink-dim"><p className="font-semibold text-ink">Honest limits</p><p className="mt-1">DID and credential concepts follow the W3C models in a simplified form. This is a hackathon prototype, not a standards-compliant or production-audited system.</p></div>
        </div>
      </section>
      <footer className="border-t border-line py-6 text-center text-sm text-ink-faint">TrustMesh · Code Relay 5.0 · AI Web3 · Identity for AI Agents</footer>
    </div>
  );
}
