# Three-minute demo script

**Before you start** (once): start the stack (`scripts\start-all.ps1` or see START_HERE.md), open http://localhost:3000, sign in with **Owner (demo wallet 1)**, open **Security lab**, press **Run all 8** once so the demo agents exist, then open **Permissions** and revoke leftovers if you want a clean slate. Keep the Audit explorer in a second tab.

| Time | Do | Say |
|---|---|---|
| 0:00 | Landing page, point at the refused-request trace | "Agents now spend money on our behalf. TrustMesh checks who the agent is before it acts, instead of taking its word." |
| 0:20 | **Permissions** > Grant permission: PersonalBookingAgent, search + compare + book, ₹5,000, 24h, approval required | "I delegate least-privilege rights: three actions, ₹5,000, one day, and I must approve bookings. This is anchored on-chain." (point at the transaction hash) |
| 0:45 | **Agent interaction** > Run workflow (the default prompt) | "I ask in plain English. The booking agent discovers the hotel agent, they exchange credentials, and TrustMesh verifies signature, issuer, expiry, revocation, owner, and a fresh key challenge." Open *Verification trace*. |
| 1:15 | **Approval center** > Approve | "The booking is sensitive, so it waits for me. Approving re-checks everything at this moment, then runs a simulated booking. No real money." |
| 1:30 | **Security lab** > Run all 8 | "Now let's attack it." As results appear: "₹7,000 over a ₹5,000 limit is rejected by the policy engine. A credential edited after signing fails its signature. Revocation bites on the very next request. An expired credential is refused. A different wallet cannot touch my permission; the contract itself reverts. I can reject a request and nothing happens. And probing triggers a high-risk alert." |
| 2:15 | **Verify identity**: load a credential, press *Tamper with it*, then *Verify credential* | "Anyone can verify an agent, no login needed. Change one character and the signature fails." |
| 2:35 | **Audit explorer**: open the booking event > *Verify against the blockchain* | "Every important event is hash-chained and anchored on-chain. Edit the database and the chain breaks." Press *Verify integrity*. |
| 2:50 | System status | "AI only words explanations; rules decide. It is a prototype: simplified W3C concepts, synthetic data, no real payments." |

## If something goes wrong
- *Chain offline badge:* restart the node, run the deploy command, restart the API, press **Sync pending**.
- *Workflow says no permission:* grant the permission again (the security lab revokes the booking agent's permissions before each scenario).
- *Approvals empty:* the workflow only creates one when a booking is within the limit and a permission covers booking.

## Questions you may get
- **"Is the AI deciding?"** No. Rules and the permission engine decide. A model can only word the explanation, and the UI labels which one wrote it.
- **"Why a blockchain?"** Ownership and permissions that neither party can silently rewrite, and revocation anyone can check. Only hashes go on-chain.
- **"Is it W3C compliant?"** No: concepts in simplified form. We say so in the app.
- **"What about MetaMask?"** Sign-in works. Owner-signed registry transactions from the UI are future work; the backend can already confirm them (tested).
