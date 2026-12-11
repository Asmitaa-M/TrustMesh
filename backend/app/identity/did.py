"""DID helpers.
- Users:  did:pkh:eip155:<chainId>:<address>   (a real, registered DID method for blockchain accounts)
- Agents: did:trustmesh:agent:<uuid>           (DID-INSPIRED; no public DID resolver / method spec registered)
- Issuer: did:trustmesh:issuer:<key fingerprint>
NOTE: TrustMesh implements W3C DID / VC *concepts* in a simplified form. It is not a fully
standards-compliant DID method or VC data-model implementation (no JSON-LD canonicalization,
no DID resolution protocol)."""
from ..core.config import get_settings


def user_did(address: str) -> str:
    return f"did:pkh:eip155:{get_settings().chain_id}:{address.lower()}"


def agent_did(agent_id: str) -> str:
    return f"did:trustmesh:agent:{agent_id}"
