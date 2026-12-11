"""Optional LLM helpers (explanations + task parsing). The LLM NEVER influences authorization.
If no provider is configured or the call fails, deterministic fallbacks are used and clearly labelled."""
import json, re
import httpx
from ..core.config import get_settings


def enabled() -> bool:
    s = get_settings()
    return s.llm_provider == "anthropic" and bool(s.anthropic_api_key)


def _call(system: str, user: str, max_tokens: int = 300) -> str | None:
    s = get_settings()
    if not enabled():
        return None
    try:
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=s.llm_timeout_seconds,
                       headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                       json={"model": s.anthropic_model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]})
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip() or None
    except Exception:
        return None


def explain_risk(context: dict) -> str | None:
    return _call("You are a security analyst for an AI-agent identity platform. In 2-3 plain sentences explain the risk findings to a non-technical owner. "
                 "You are explaining decisions already made by deterministic rules; do not suggest overriding them.", json.dumps(context, default=str))


def parse_task(prompt: str) -> dict | None:
    out = _call("Extract a hotel-booking intent. Reply with ONLY compact JSON: {\"city\": string, \"budget\": integer INR}.", prompt, 100)
    if not out:
        return None
    try:
        m = re.search(r"\{.*\}", out, re.S)
        d = json.loads(m.group(0))
        return {"city": str(d["city"]), "budget": int(d["budget"]), "source": "llm"}
    except Exception:
        return None
