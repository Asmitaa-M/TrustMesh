"""Blockchain service. Talks to a real EVM node via web3.py. Nothing here fabricates results:
if the chain is unreachable, methods return {ok: False, error: ...} and callers record an honest status."""
import json, threading, time
from pathlib import Path
from datetime import datetime, timezone
from eth_account import Account
from eth_utils import keccak, to_checksum_address
from web3 import Web3
from ..core.config import get_settings, REPO_DIR

Account.enable_unaudited_hdwallet_features()
HARDHAT_MNEMONIC = "test test test test test test test test test test test junk"  # public Hardhat dev mnemonic — NO value, local only
ACTION_BITS = {"search_hotels": 1, "read_hotel_info": 2, "compare_prices": 4, "request_booking": 8, "request_payment": 16, "access_data": 32}


def dev_account(index: int):
    return Account.from_mnemonic(HARDHAT_MNEMONIC, account_path=f"m/44'/60'/0'/0/{index}")


def dev_wallets(n: int = 10) -> list[dict]:
    out = []
    for i in range(n):
        a = dev_account(i)
        out.append({"index": i, "address": a.address, "private_key": a.key.hex() if a.key.hex().startswith("0x") else "0x" + a.key.hex()})
    return out


class ChainService:
    def __init__(self):
        self.s = get_settings()
        self._lock = threading.Lock()
        self._w3: Web3 | None = None
        self._deployment: dict | None = None
        self._contracts: dict = {}
        self._abis: dict = {}
        self._err_selectors: dict = {}
        self._dev_keys: dict[str, str] = {}
        self._relayer_key = None

    # ---------- setup ----------
    def _is_local(self) -> bool:
        return self.s.chain_id == 31337 or "127.0.0.1" in self.s.rpc_url or "localhost" in self.s.rpc_url

    def _load(self) -> bool:
        if not self.s.chain_enabled:
            return False
        try:
            if self._w3 is None:
                self._w3 = Web3(Web3.HTTPProvider(self.s.rpc_url, request_kwargs={"timeout": 8}))
            if not self._w3.is_connected():
                return False
            if self._deployment is None:
                f = Path(self.s.deployment_file) if self.s.deployment_file else REPO_DIR / "contracts" / "deployments" / f"{self.s.network_name}.json"
                if not f.exists():
                    return False
                dep = json.loads(f.read_text())
                if dep.get("chainId") != self._w3.eth.chain_id:
                    return False  # stale deployment file from another network
                if not self._w3.eth.get_code(to_checksum_address(dep["contracts"]["AgentRegistry"])):
                    return False  # node restarted; contracts no longer deployed
                self._deployment = dep
                for name, addr in dep["contracts"].items():
                    abi = json.loads((f.parent / "abis" / f"{name}.json").read_text())["abi"]
                    self._abis[name] = abi
                    self._contracts[name] = self._w3.eth.contract(address=to_checksum_address(addr), abi=abi)
                    for item in abi:
                        if item["type"] == "error":
                            sig = f"{item['name']}({','.join(i['type'] for i in item['inputs'])})"
                            self._err_selectors["0x" + keccak(text=sig)[:4].hex()] = item["name"]
                if self._is_local():
                    for w in dev_wallets(10):
                        self._dev_keys[w["address"].lower()] = w["private_key"]
                rk = self.s.relayer_private_key or (dev_wallets(1)[0]["private_key"] if self._is_local() else "")
                self._relayer_key = rk or None
            return True
        except Exception:
            self._deployment = None
            return False

    def available(self) -> bool:
        return self._load()

    def reset(self):
        self._w3 = None; self._deployment = None; self._contracts = {}

    # ---------- info ----------
    def info(self) -> dict:
        ok = self._load()
        base = {"enabled": self.s.chain_enabled, "connected": ok, "network": self.s.network_name, "chain_id": self.s.chain_id, "rpc_url": self.s.rpc_url,
                "explorer_tx_url": self.s.explorer_tx_url or None}
        if not ok:
            base["error"] = "Blockchain disabled" if not self.s.chain_enabled else "Node unreachable or contracts not deployed (run `npm run node` and `npm run deploy:local` in /contracts)"
            return base
        base.update({"block_number": self._w3.eth.block_number, "contracts": self._deployment["contracts"],
                     "deployed_at": self._deployment.get("deployedAt"),
                     "relayer_address": Account.from_key(self._relayer_key).address if self._relayer_key else None,
                     "custodial_demo_signing": self.s.demo_custodial_signing and self._is_local()})
        return base

    # ---------- tx plumbing ----------
    def _decode_error(self, exc: Exception) -> str:
        text = str(exc)
        for sel, name in self._err_selectors.items():
            if sel in text:
                return name
        data = getattr(exc, "data", None)
        if isinstance(data, str):
            for sel, name in self._err_selectors.items():
                if data.startswith(sel):
                    return name
        return text[:200]

    def _key_for(self, address: str | None) -> str | None:
        if address is None:
            return self._relayer_key
        if self.s.demo_custodial_signing and self._is_local():
            return self._dev_keys.get(address.lower())
        return None

    def can_sign_for(self, address: str) -> bool:
        return self._load() and self._key_for(address) is not None

    def _send(self, contract_name: str, fn: str, args: list, signer: str | None) -> dict:
        """signer=None → backend relayer. Otherwise custodial demo signing for a known PUBLIC Hardhat dev wallet."""
        if not self._load():
            return {"ok": False, "error": "chain_unavailable"}
        key = self._key_for(signer)
        if not key:
            return {"ok": False, "error": "no_signing_key_for_wallet"}
        w3 = self._w3
        acct = Account.from_key(key)
        c = self._contracts[contract_name]
        try:
            with self._lock:
                f = getattr(c.functions, fn)(*args)
                gas = f.estimate_gas({"from": acct.address})            # reverts surface here, before anything is sent
                tx = f.build_transaction({"from": acct.address, "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
                                          "gas": int(gas * 1.25) + 20000, "chainId": w3.eth.chain_id,
                                          "gasPrice": w3.eth.gas_price})
                signed = acct.sign_transaction(tx)
                h = w3.eth.send_raw_transaction(signed.raw_transaction)
                rcpt = w3.eth.wait_for_transaction_receipt(h, timeout=60)
            ok = rcpt.status == 1
            return {"ok": ok, "tx_hash": h.hex() if h.hex().startswith("0x") else "0x" + h.hex(), "block_number": rcpt.blockNumber,
                    "gas_used": rcpt.gasUsed, "from": acct.address, "contract": c.address, "contract_name": contract_name,
                    "method": fn, "error": None if ok else "reverted"}
        except Exception as e:
            return {"ok": False, "error": self._decode_error(e), "from": acct.address, "contract_name": contract_name, "method": fn}

    # ---------- audit ----------
    def record_audit(self, event_hash: str, subject_id: str, event_type: str) -> dict:
        return self._send("AuditRegistry", "recordEvent", [bytes.fromhex(event_hash[2:]), bytes.fromhex(subject_id[2:] or "00" * 32) if subject_id else b"\x00" * 32, event_type[:64]], None)

    def verify_audit(self, event_hash: str) -> dict:
        if not self._load():
            return {"available": False}
        r = self._contracts["AuditRegistry"].functions.verifyEventHash(bytes.fromhex(event_hash[2:])).call()
        return {"available": True, "exists": r[0], "recorder": r[1], "timestamp": r[2], "block_number": r[3],
                "subject_id": "0x" + r[4].hex(), "event_type": r[5]}

    # ---------- registry ----------
    def register_agent(self, owner: str, agent_key: str, did: str, identity_hash: str) -> dict:
        return self._send("AgentRegistry", "registerAgent", [bytes.fromhex(agent_key[2:]), did, bytes.fromhex(identity_hash[2:])], owner)

    def update_agent(self, owner: str, agent_key: str, did: str, identity_hash: str) -> dict:
        return self._send("AgentRegistry", "updateAgentIdentity", [bytes.fromhex(agent_key[2:]), did, bytes.fromhex(identity_hash[2:])], owner)

    def deactivate_agent(self, owner: str, agent_key: str) -> dict:
        return self._send("AgentRegistry", "deactivateAgent", [bytes.fromhex(agent_key[2:])], owner)

    def agent_details(self, agent_key: str) -> dict | None:
        if not self._load():
            return None
        try:
            r = self._contracts["AgentRegistry"].functions.getAgentDetails(bytes.fromhex(agent_key[2:])).call()
            return {"owner": r[0], "did": r[1], "identity_hash": "0x" + r[2].hex(), "registered_at": r[3], "updated_at": r[4], "active": r[5]}
        except Exception:
            return None

    # ---------- permissions ----------
    @staticmethod
    def action_mask(actions: list[str]) -> int:
        m = 0
        for a in actions:
            m |= ACTION_BITS[a]
        return m

    def grant_permission(self, owner: str, perm_key: str, agent_key: str, actions: list[str], max_spend: int, expires_at: int, requires_approval: bool, purpose_hash: str) -> dict:
        return self._send("PermissionManager", "grantPermission", [bytes.fromhex(perm_key[2:]), bytes.fromhex(agent_key[2:]), self.action_mask(actions), int(max_spend), int(expires_at), requires_approval, bytes.fromhex(purpose_hash[2:])], owner)

    def update_permission(self, owner: str, perm_key: str, actions: list[str], max_spend: int, expires_at: int, requires_approval: bool) -> dict:
        return self._send("PermissionManager", "updatePermission", [bytes.fromhex(perm_key[2:]), self.action_mask(actions), int(max_spend), int(expires_at), requires_approval], owner)

    def revoke_permission(self, owner: str, perm_key: str) -> dict:
        return self._send("PermissionManager", "revokePermission", [bytes.fromhex(perm_key[2:])], owner)

    def check_permission(self, perm_key: str, action: str, amount: int) -> tuple[bool, str] | None:
        """On-chain policy view. None = chain unavailable (caller must not treat as allowed OR denied by chain)."""
        if not self._load():
            return None
        try:
            ok, reason = self._contracts["PermissionManager"].functions.checkPermission(bytes.fromhex(perm_key[2:]), ACTION_BITS[action], int(amount)).call()
            return ok, reason
        except Exception:
            return None

    # ---------- tx lookup / verification ----------
    def get_tx(self, tx_hash: str) -> dict | None:
        if not self._load():
            return None
        try:
            r = self._w3.eth.get_transaction_receipt(tx_hash)
            t = self._w3.eth.get_transaction(tx_hash)
            return {"tx_hash": tx_hash, "block_number": r.blockNumber, "status": "success" if r.status == 1 else "reverted", "from": r["from"], "to": r["to"], "gas_used": r.gasUsed,
                    "confirmations": self._w3.eth.block_number - r.blockNumber, "nonce": t["nonce"]}
        except Exception:
            return None


_chain = ChainService()


def get_chain() -> ChainService:
    return _chain
