"""Test harness: isolated DB + data dir, and a REAL local Hardhat node with freshly deployed contracts."""
import os, shutil, socket, subprocess, tempfile, time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="trustmesh-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{TMP / 'test.db'}"
os.environ["DATA_DIR"] = str(TMP / "data")
os.environ["CHAIN_ENABLED"] = os.environ.get("TEST_CHAIN_ENABLED", "true")
os.environ["RPC_URL"] = "http://127.0.0.1:8546"
os.environ["NETWORK_NAME"] = "testnode"
os.environ["LLM_PROVIDER"] = "none"
os.environ["DEMO_MODE"] = "true"

import pytest
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
CONTRACTS = REPO / "contracts"
PORT = 8546


def _port_open() -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


@pytest.fixture(scope="session", autouse=True)
def hardhat_node():
    if os.environ["CHAIN_ENABLED"] != "true":
        yield None; return
    proc = None
    if not _port_open():
        proc = subprocess.Popen([shutil.which("npx") or "npx", "hardhat", "node", "--port", str(PORT)], cwd=CONTRACTS, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if _port_open(): break
            time.sleep(0.5)
        else:
            raise RuntimeError("hardhat node failed to start")
    env = {**os.environ, "HARDHAT_NETWORK": "localhost"}
    # custom network entry for the test port is injected through env-configured RPC URL
    out = subprocess.run([shutil.which("npx") or "npx", "hardhat", "run", "scripts/deploy.js", "--network", "testnode"], cwd=CONTRACTS, env=env, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError("deploy failed: " + out.stdout + out.stderr)
    yield proc
    if proc:
        proc.terminate()
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client(hardhat_node):
    from app.main import app
    with TestClient(app) as c:
        yield c


def _dev(i):
    from app.blockchain.service import dev_account
    return dev_account(i)


def login(client, index: int, name: str | None = None) -> dict:
    acct = _dev(index)
    n = client.post("/api/auth/nonce", json={"address": acct.address}).json()
    sig = acct.sign_message(encode_defunct(text=n["message"])).signature.hex()
    sig = sig if sig.startswith("0x") else "0x" + sig
    r = client.post("/api/auth/verify", json={"address": acct.address, "signature": sig, "display_name": name})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}", "_addr": acct.address.lower()}


def hdr(h):
    return {k: v for k, v in h.items() if not k.startswith("_")}


@pytest.fixture(scope="session")
def alice(client):
    return login(client, 1, "Alice")


@pytest.fixture(scope="session")
def mallory(client):
    return login(client, 5, "Mallory")


def login_account(client, acct, name: str | None = None) -> dict:
    """Sign in with an arbitrary eth_account Account (not one of the demo wallets)."""
    n = client.post("/api/auth/nonce", json={"address": acct.address}).json()
    sig = acct.sign_message(encode_defunct(text=n["message"])).signature.hex()
    r = client.post("/api/auth/verify", json={"address": acct.address, "signature": sig if sig.startswith("0x") else "0x" + sig, "display_name": name})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}", "_addr": acct.address.lower()}
