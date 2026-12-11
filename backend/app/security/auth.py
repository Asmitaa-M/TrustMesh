"""Wallet-signature authentication (EIP-191 personal_sign over a server-issued nonce) + JWT sessions."""
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.database import get_db
from ..models import AuthNonce, User
from . import crypto


def normalize_address(addr: str) -> str:
    from eth_utils import is_address, to_checksum_address
    if not isinstance(addr, str) or not is_address(addr):
        raise HTTPException(422, "Invalid Ethereum address")
    return to_checksum_address(addr).lower()


def build_message(address: str, nonce: str, issued_at: datetime, expires_at: datetime) -> str:
    s = get_settings()
    return (
        f"{s.app_name} wants you to sign in with your Ethereum account.\n\n"
        f"Address: {address}\nNonce: {nonce}\nChain ID: {s.chain_id}\n"
        f"Issued At: {issued_at.strftime('%Y-%m-%dT%H:%M:%SZ')}\nExpires At: {expires_at.strftime('%Y-%m-%dT%H:%M:%SZ')}\n\n"
        "Signing proves you control this wallet. It does not cost gas and never shares your private key."
    )


def create_challenge(db: Session, address: str) -> AuthNonce:
    s = get_settings()
    now = datetime.now(timezone.utc)
    nonce = secrets.token_hex(16)
    exp = now + timedelta(seconds=s.nonce_ttl_seconds)
    row = AuthNonce(wallet_address=address, nonce=nonce, message=build_message(address, nonce, now, exp), expires_at=exp)
    db.add(row); db.commit()
    return row


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def verify_challenge(db: Session, address: str, signature: str) -> bool:
    """Most recent unused, unexpired nonce for this address; the recovered signer must equal the address. Single use."""
    row = (db.query(AuthNonce).filter(AuthNonce.wallet_address == address, AuthNonce.used == False)  # noqa: E712
           .order_by(AuthNonce.expires_at.desc()).first())
    if not row or _aware(row.expires_at) < datetime.now(timezone.utc):
        return False
    try:
        recovered = Account.recover_message(encode_defunct(text=row.message), signature=signature)
    except Exception:
        return False
    row.used = True          # burn the nonce even on mismatch to stop brute-force reuse
    db.commit()
    return recovered.lower() == address


def issue_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user.wallet_address, "did": user.did, "iat": now, "exp": now + timedelta(minutes=s.jwt_ttl_minutes)},
                      crypto.jwt_secret(), algorithm="HS256")


def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    try:
        claims = jwt.decode(authorization.split(" ", 1)[1], crypto.jwt_secret(), algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired — sign in again")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid session token")
    user = db.query(User).filter(User.wallet_address == claims["sub"]).first()
    if not user:
        raise HTTPException(401, "Unknown user")
    return user
