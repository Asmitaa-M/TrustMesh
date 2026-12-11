"""Cryptographic primitives: Ed25519 signing, canonical JSON, hashing, key custody."""
import base64, hashlib, json, os, secrets
from pathlib import Path
from cryptography.fernet import Fernet
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from eth_utils import keccak
from ..core.config import get_settings


def canonical_json(obj) -> bytes:
    """Deterministic JSON (sorted keys, no whitespace, UTF-8). Signature input must be byte-stable."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def keccak_bytes32(text: str) -> str:
    """bytes32 identifier (0x + 64 hex) derived from a string; used for on-chain keys."""
    return "0x" + keccak(text=text).hex()


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def b64d(s: str) -> bytes:
    return base64.b64decode(s.encode())


def generate_ed25519() -> tuple[str, str]:
    """returns (private_b64, public_b64) raw 32-byte keys"""
    sk = Ed25519PrivateKey.generate()
    priv = sk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return b64e(priv), b64e(pub)


def sign(private_b64: str, message: bytes) -> str:
    return b64e(Ed25519PrivateKey.from_private_bytes(b64d(private_b64)).sign(message))


def verify(public_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(b64d(public_b64)).verify(b64d(signature_b64), message)
        return True
    except (InvalidSignature, ValueError, TypeError, Exception):
        return False


def public_fingerprint(public_b64: str) -> str:
    return hashlib.sha256(b64d(public_b64)).hexdigest()[:16]


# ---- secrets persisted in data/ (auto-generated, never committed) ----
def _persisted_secret(name: str, configured: str) -> str:
    if configured:
        return configured
    p = Path(get_settings().data_dir) / name
    if p.exists():
        return p.read_text().strip()
    val = secrets.token_urlsafe(48)
    p.write_text(val)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return val


def jwt_secret() -> str:
    return _persisted_secret("jwt_secret", get_settings().jwt_secret)


def _fernet() -> Fernet:
    secret = _persisted_secret("kek_secret", get_settings().key_encryption_secret)
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def encrypt_private_key(private_b64: str) -> str:
    return _fernet().encrypt(private_b64.encode()).decode()


def decrypt_private_key(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def load_or_create_issuer() -> dict:
    """The TrustMesh credential issuer keypair. Persisted in data/issuer.json (gitignored)."""
    import json as _json
    p = Path(get_settings().data_dir) / "issuer.json"
    if p.exists():
        return _json.loads(p.read_text())
    priv, pub = generate_ed25519()
    issuer = {"did": f"did:trustmesh:issuer:{public_fingerprint(pub)}", "name": "TrustMesh Issuer", "private_key": priv, "public_key": pub}
    p.write_text(_json.dumps(issuer))
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return issuer
