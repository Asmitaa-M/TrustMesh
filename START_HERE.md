# Start here

TrustMesh checks who an AI agent is, who owns it and what it may do before it acts. This guide gets it running locally in about 10 minutes.

## You need
- Node.js 20 or newer (tested on 22) and npm
- Python 3.11 or newer (tested on 3.12)
- No API keys, no paid services, no real wallet. A MetaMask wallet is optional (see below).

## Windows PowerShell
```powershell
# 1. Install everything (about 3-5 minutes the first time)
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# 2. Start chain + deploy contracts + API + web UI (opens three windows)
powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1

# 3. Open http://localhost:3000   (API docs at http://127.0.0.1:8000/docs)
```
Prefer typing the steps yourself?
```powershell
cd contracts; npm ci; npx hardhat node                      # window 1: local chain (leave running)
cd contracts; npx hardhat run scripts/deploy.js --network localhost   # window 2: deploy once per chain start
cd backend; python -m venv .venv; .\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000   # window 2: API
cd frontend; npm ci; npm run dev                             # window 3: web UI
```
> The PowerShell scripts could not be executed in the environment this project was built in (Linux). Everything they call was tested on Linux; if a script misbehaves, run the manual commands above.

## Linux / macOS / WSL
```bash
./scripts/setup.sh
./scripts/smoke.sh          # starts everything, runs 28 end-to-end checks, stops everything
```

## First five minutes in the app
1. Open http://localhost:3000 and choose **Open dashboard**.
2. Sign in with **Owner (demo wallet 1)**. These are public test accounts on the local chain with no value.
3. Open **Security lab** and press **Run all 8**. Each scenario shows its full verification trace.
4. Open **Agent interaction** and press **Run workflow**, then approve the booking in the **Approval center**.
5. Open **Audit explorer**, open an event and press **Verify against the blockchain**.

## Using MetaMask instead
Add a custom network in MetaMask: RPC `http://127.0.0.1:8545`, chain ID `31337`, symbol `ETH`. Choose **Connect MetaMask** on the sign-in screen and sign the message (free, no gas).
With a real MetaMask wallet, TrustMesh cannot sign on-chain transactions for you (only for the public test wallets), so agent and permission records show `awaiting_owner_tx` instead of `recorded`; off-chain enforcement and audit anchoring still work. See *Known limitations* in the README.

## What needs your own keys (all optional)
| Feature | What you provide |
|---|---|
| Language-model wording of risk explanations | `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env` |
| Public testnet (Polygon Amoy) deployment | `AMOY_RPC_URL`, a throwaway funded `DEPLOYER_PRIVATE_KEY`, plus backend `RPC_URL`, `CHAIN_ID=80002`, `NETWORK_NAME=amoy`, `RELAYER_PRIVATE_KEY` |
| PostgreSQL instead of SQLite | `DATABASE_URL` (install `psycopg`) |

Never put a real-funds private key anywhere in this project.

## Troubleshooting
- **"chain offline" badge or `pending` audit events:** the chain node is not running or contracts are not deployed. Start the node, run the deploy command, then press *Sync pending* in the Audit explorer.
- **You restarted the chain:** a new chain has no contracts. Run the deploy command again, then restart the API.
- **Sign-in fails with "Cannot reach the TrustMesh API":** start the backend on port 8000, or set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`.
- **Port in use:** stop whatever uses 8545, 8000 or 3000.
