# Pitch deck outline (10 slides)

1. **The problem.** Agents now call other agents and spend money. Today the only identity check is "the agent says so". Nothing proves who it is, who owns it, or what it may do.
2. **Why existing agent interactions need verifiable trust.** API keys identify software, not an accountable owner. Scopes are coarse, revocation is slow, and there is no shared, tamper-evident record when something goes wrong.
3. **TrustMesh in one line.** Verify identity, ownership and permission on every agent request; ask a human before anything sensitive; anchor the outcome on a blockchain.
4. **Why AI is necessary.** Agents are the actors being governed, and an AI-assisted risk layer catches behaviour rules alone miss (probing, drift). Honest framing: the AI explains and escalates; deterministic rules decide.
5. **Why decentralized identity and blockchain.** Identity that is portable across parties (DID + signed credentials), ownership proved by a wallet signature, permissions and audit hashes that neither side can quietly rewrite, and revocation that anyone can check.
6. **Architecture.** Wallet and UI, FastAPI trust service, policy and risk engines, three Solidity contracts. (Use the diagrams in `docs/ARCHITECTURE.md`.)
7. **Live demo (3 minutes).** Hotel booking in Bhubaneswar under a ₹5,000 limit: see `DEMO_GUIDE.md`. Show the trace, the approval and the on-chain proof.
8. **Security and human oversight.** The 8 attack scenarios, least privilege, proof of possession, stale-approval protection, hash-chained audit. Show the threat model and its stated limits.
9. **Impact and use cases.** Travel and commerce agents, enterprise agents acting across company boundaries, procurement bots with spend limits, agent marketplaces that need a reputation and revocation layer.
10. **Future potential.** W3C-compliant DID resolution and VC data model, issuer federation, owner-signed transactions from the UI (ERC-4337 or meta-transactions), key custody in agent runtimes or secure enclaves, public-testnet deployment, reputation derived from verifiable history, standard SDKs for agent frameworks.

## Technical innovation summary
- **Mutual verification with proof of possession** between two agents, not just API keys.
- **Policy engine plus on-chain permission contract as a second opinion**: an owner can cut an agent off directly on-chain and the backend honors it.
- **Stale-authorization protection:** approvals re-check everything at execution.
- **Boxed-in AI:** an LLM can word an explanation, but cannot approve, deny or alter a score.
- **Honest tamper evidence:** hash-chained audit with on-chain anchors; chain failures show as `pending`, never fabricated.

## Roadmap
Short term: MetaMask-signed registry transactions in the UI, Amoy testnet deployment, Alembic migrations, rate limiting. Medium: W3C VC/DID conformance, issuer federation, agent-side SDK. Long: reputation from verifiable history, zero-knowledge capability proofs, multi-chain support.
