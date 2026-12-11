from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from .core.config import get_settings
from .core.database import init_db, SessionLocal
from .identity.credentials import ensure_issuer
from .api import routes_core, routes_ops, routes_demo

DESCRIPTION = """
**TrustMesh** — decentralized identity & permission management for autonomous AI agents.

Every request is checked in this order: **credential signature → issuer → expiry → revocation → subject/owner binding →
proof of possession → delegated permission (policy engine) → deterministic risk rules → human approval**.
LLMs, when configured, only *explain* decisions — they can never authorize anything.

*DID/VC concepts are implemented in a simplified form; this is not a full W3C-compliant implementation. Hotel data and bookings are synthetic; no real payments occur.*

Authenticate: `POST /api/auth/nonce` → sign the message with your wallet → `POST /api/auth/verify` → use the returned bearer token (Authorize button).
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        ensure_issuer(db)
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="TrustMesh API", version="1.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    for r in (routes_core.router, routes_ops.router, routes_demo.router):
        app.include_router(r, prefix="/api")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/docs")
    return app


app = create_app()
