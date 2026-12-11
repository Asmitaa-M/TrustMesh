"""Guards against the silent-fallback failure mode: the suite must actually be talking to a chain."""
from .conftest import hdr


def test_chain_is_connected_and_contracts_deployed(client, alice):
    info = client.get("/api/chain/info", headers=hdr(alice)).json()
    assert info["connected"] is True, info
    assert set(info["contracts"]) == {"AgentRegistry", "PermissionManager", "AuditRegistry"}


def test_agent_registration_lands_on_chain(client, alice):
    a = client.post("/api/agents", json={"name": "ChainAgent", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(alice)).json()
    assert a["chain_status"] == "recorded" and a["chain_tx_hash"]
    det = client.get(f"/api/agents/{a['id']}", headers=hdr(alice)).json()["onchain"]
    assert det["owner"].lower() == alice["_addr"] and det["active"] is True and det["did"] == a["did"]
    tx = client.get(f"/api/chain/tx/{a['chain_tx_hash']}", headers=hdr(alice)).json()
    assert tx["status"] == "success"


def test_owner_signed_registration_is_confirmed_from_chain_state(client):
    """A wallet the backend cannot sign for (real MetaMask case) registers on-chain itself; the backend verifies chain STATE, not the client's claim."""
    from eth_account import Account
    from app.blockchain.service import get_chain, dev_account
    from .conftest import login_account
    owner = Account.create()
    h = login_account(client, owner, "Metamask-like")
    a = client.post("/api/agents", json={"name": "SelfSignedAgent", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(h)).json()
    assert a["chain_status"] == "awaiting_owner_tx" and a["chain_tx_hash"] is None          # backend must NOT sign for a non-demo wallet

    chain = get_chain(); chain.available(); w3 = chain._w3
    funder = dev_account(0)                                                                   # fund the fresh wallet's gas
    tx = {"to": owner.address, "value": 10**18, "gas": 21000, "gasPrice": w3.eth.gas_price, "nonce": w3.eth.get_transaction_count(funder.address), "chainId": w3.eth.chain_id}
    w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(funder.sign_transaction(tx).raw_transaction))
    fn = chain._contracts["AgentRegistry"].functions.registerAgent(bytes.fromhex(a["agent_key"][2:]), a["did"], bytes.fromhex(a["identity_hash"][2:]))
    built = fn.build_transaction({"from": owner.address, "nonce": 0, "chainId": w3.eth.chain_id, "gasPrice": w3.eth.gas_price, "gas": 300000})
    txh = w3.eth.send_raw_transaction(owner.sign_transaction(built).raw_transaction); w3.eth.wait_for_transaction_receipt(txh)
    txh = txh.hex() if txh.hex().startswith("0x") else "0x" + txh.hex()

    # a different tx hash (someone else's registration) must not confirm this agent
    other = client.post("/api/agents", json={"name": "SomeoneElses", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(h)).json()
    bad = client.post(f"/api/agents/{other['id']}/chain-confirm", json={"tx_hash": txh}, headers=hdr(h))
    assert bad.status_code == 422
    ok = client.post(f"/api/agents/{a['id']}/chain-confirm", json={"tx_hash": txh}, headers=hdr(h))
    assert ok.status_code == 200 and ok.json()["confirmed"] is True
    again = client.get(f"/api/agents/{a['id']}", headers=hdr(h)).json()
    assert again["chain_status"] == "recorded" and again["chain_tx_hash"] == txh
