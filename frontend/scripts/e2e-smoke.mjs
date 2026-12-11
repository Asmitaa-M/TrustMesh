// End-to-end smoke test against the RUNNING stack (API + chain). Uses ethers.js exactly like the browser does.
// Usage: node scripts/e2e-smoke.mjs [apiUrl]
import { Wallet } from "ethers";

const API = (process.argv[2] ?? process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000") + "/api";
let passed = 0, failed = 0;
const check = (name, cond, extra = "") => { (cond ? passed++ : failed++); console.log(`${cond ? "PASS" : "FAIL"}  ${name}${extra ? "  — " + extra : ""}`); };

async function call(path, { method, body, token } = {}) {
  const res = await fetch(API + path, { method: method ?? (body !== undefined ? "POST" : "GET"), headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(token && { Authorization: `Bearer ${token}` }) }, body: body !== undefined ? JSON.stringify(body) : undefined });
  let json = null; try { json = await res.json(); } catch {}
  return { status: res.status, json };
}
async function login(wallet) {
  const ch = (await call("/auth/nonce", { body: { address: wallet.address } })).json;
  const signature = await wallet.signMessage(ch.message);               // EIP-191 personal_sign, same as MetaMask
  const r = await call("/auth/verify", { body: { address: wallet.address, signature } });
  return r.status === 200 ? r.json.token : null;
}

const demo = (await call("/demo/wallets")).json;
check("demo wallets are served", demo?.wallets?.length >= 5);
const owner = new Wallet(demo.wallets[1].private_key);
const other = new Wallet(demo.wallets[4].private_key);

const t = await login(owner);
check("ethers-signed message verifies on the Python backend", !!t);
const t2 = await login(other);
check("second wallet signs in", !!t2);
const bad = await call("/auth/verify", { body: { address: owner.address, signature: await other.signMessage("not the challenge") } });
check("signature over the wrong message is rejected", bad.status === 401);

const ids = (await call("/demo/bootstrap", { body: {}, token: t })).json;
check("demo agents bootstrapped", !!ids.booking_agent_id && !!ids.hotel_agent_id);
const agent = (await call(`/agents/${ids.booking_agent_id}`, { token: t })).json;
check("booking agent is VERIFIED and anchored on-chain", agent.identity_status === "VERIFIED" && agent.chain_status === "recorded" && !!agent.chain_tx_hash, agent.chain_tx_hash?.slice(0, 18));
check("on-chain owner matches the wallet", agent.onchain?.owner?.toLowerCase() === owner.address.toLowerCase());

// revoke leftovers, then grant: ₹5,000 / 24h / approval required
for (const p of (await call("/permissions?state=active", { token: t })).json) await call(`/permissions/${p.id}/revoke`, { body: {}, token: t });
const perm = (await call("/permissions", { token: t, body: { agent_id: ids.booking_agent_id, allowed_actions: ["search_hotels", "compare_prices", "request_booking"], purpose: "smoke", max_spend: 5000, expires_in_hours: 24, requires_approval: true, resource_restrictions: { cities: ["Bhubaneswar"] } } })).json;
check("permission granted and anchored on-chain", perm.state === "active" && perm.chain_status === "recorded");

// the headline workflow
const task = (await call("/tasks/hotel-booking", { token: t, body: { prompt: "Find a hotel in Bhubaneswar and request a booking. My maximum budget is ₹5,000.", agent_id: ids.booking_agent_id } })).json;
check("task parsed ₹5,000 budget in Bhubaneswar", task.intent?.budget === 5000 && task.intent?.city === "Bhubaneswar");
check("search -> compare -> booking request ran", task.interactions?.map((i) => i.action).join() === "search_hotels,compare_prices,request_booking");
check("selected hotel is within budget", task.selected?.price <= 5000, `${task.selected?.hotel_name} ₹${task.selected?.price}`);
check("booking is held for human approval (not executed)", task.outcome?.status === "PENDING_APPROVAL");

const pend = (await call("/approvals?status=pending", { token: t })).json.find((a) => a.interaction_id === task.outcome.interaction_id);
check("approval request visible to the owner", !!pend && pend.amount === task.selected.price);
check("another wallet cannot read the owner's approval", (await call(`/approvals/${pend.id}`, { token: t2 })).status === 404);
check("decision without explicit confirmation is refused", (await call(`/approvals/${pend.id}/decision`, { token: t, body: { approve: true } })).status === 422);
const done = (await call(`/approvals/${pend.id}/decision`, { token: t, body: { approve: true, confirm: true } })).json;
check("approval executes a SIMULATED booking", done.interaction?.status === "EXECUTED" && done.interaction?.result?.simulated === true, done.interaction?.result?.reference);

// audit + chain proof
const ev = (await call("/audit/events?event_type=BOOKING_EXECUTED&limit=1", { token: t })).json.events[0];
check("booking event is anchored on-chain", ev?.chain_status === "recorded" && !!ev?.tx_hash, ev?.tx_hash?.slice(0, 18));
const proof = (await call(`/audit/events/${ev.id}/verify`, { token: t })).json;
check("on-chain proof verifies the audit hash", proof.verified === true);
check("audit hash chain is intact", (await call("/audit/verify-chain", { token: t })).json.intact === true);

// the 8 required scenarios
const lab = (await call("/demo/scenarios/run-all", { body: {}, token: t })).json;
for (const r of lab.results) check(`scenario ${r.id}: ${r.name}`, r.passed, r.actual);
check("all 8 scenarios passed", lab.passed === 8 && lab.total === 8);

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
