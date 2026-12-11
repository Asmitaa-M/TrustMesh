"""Application settings (env-driven, see ../../.env.example)."""
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(str(REPO_DIR / ".env"), str(BACKEND_DIR / ".env")), extra="ignore")

    app_name: str = "TrustMesh"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'trustmesh.db'}"
    data_dir: Path = BACKEND_DIR / "data"

    # Auth
    jwt_secret: str = ""            # auto-generated into data/jwt_secret on first run if empty
    jwt_ttl_minutes: int = 120
    nonce_ttl_seconds: int = 300
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Key custody for the simulated agents (demo only): used to derive an encryption key
    key_encryption_secret: str = ""  # auto-generated into data/kek_secret if empty

    # Blockchain
    chain_enabled: bool = True
    rpc_url: str = "http://127.0.0.1:8545"
    chain_id: int = 31337
    network_name: str = "localhost"
    deployment_file: str = ""        # default: contracts/deployments/<network_name>.json
    # Backend relayer key that holds RECORDER_ROLE. If empty AND network is local, Hardhat dev account #0 is used.
    relayer_private_key: str = ""
    # Demo custody: lets the backend sign on behalf of the well-known PUBLIC Hardhat dev wallets (local only).
    demo_custodial_signing: bool = True
    explorer_tx_url: str = ""        # e.g. https://amoy.polygonscan.com/tx/

    # Optional LLM (explanations + task parsing only; NEVER used for authorization)
    llm_provider: str = "none"       # none | anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    llm_timeout_seconds: float = 15.0

    # Policy
    approval_ttl_minutes: int = 30
    credential_default_ttl_hours: int = 24 * 30
    permission_default_ttl_hours: int = 24
    demo_mode: bool = True           # enables /demo endpoints (security lab)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
