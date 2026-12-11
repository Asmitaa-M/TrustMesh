from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.database import get_db
from ..models import User
from ..security import auth
from ..services import scenarios
from ..blockchain.service import dev_wallets, get_chain

router = APIRouter(prefix="/demo", tags=["demo"])


def _guard():
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demo mode disabled")


@router.get("/wallets")
def wallets():
    """PUBLIC Hardhat dev accounts (well-known mnemonic) for one-click demo sign-in. They hold no real value. Local chain only."""
    _guard()
    if get_settings().chain_id != 31337:
        raise HTTPException(404, "Demo wallets are only available on the local chain")
    return {"warning": "These are publicly known test keys. NEVER send real funds to them.", "wallets": [w for w in dev_wallets(5)]}


@router.post("/bootstrap")
def bootstrap(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    _guard()
    return scenarios.bootstrap(db, user)


@router.get("/scenarios")
def list_scenarios(user: User = Depends(auth.get_current_user)):
    _guard()
    return scenarios.SCENARIOS


@router.post("/scenarios/{n}/run")
def run_one(n: int, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    _guard()
    return scenarios.run_scenario(db, user, n)


@router.post("/scenarios/run-all")
def run_all(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    _guard()
    results = [scenarios.run_scenario(db, user, s["id"]) for s in scenarios.SCENARIOS]
    return {"passed": sum(r["passed"] for r in results), "total": len(results), "results": results}
