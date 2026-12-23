"""Shared FastAPI dependencies (kept out of app.main to avoid circular imports)."""
import base64
import json
from fastapi import Header, HTTPException


def user_token(authorization: str | None = Header(default=None)) -> str:
    """Extract the Supabase JWT from Authorization: Bearer <token>."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer JWT")
    return authorization.removeprefix("Bearer ").strip()


def user_id_from_token(token: str) -> str:
    """Read the `sub` (user UUID) claim from a Supabase JWT.

    Signature/expiry are verified by PostgREST on the first RLS-protected query;
    this helper only avoids an extra /auth/v1/user round-trip per request.
    """
    try:
        part = token.split(".")[1]
        part += "=" * (-len(part) % 4)
        return str(json.loads(base64.urlsafe_b64decode(part))["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid JWT")
