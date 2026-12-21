"""Render's weekly runner trusts one GitHub workflow and archives public data only."""
import json
import logging
import os
from datetime import date
from functools import lru_cache

import httpx
import jwt
from fastapi import HTTPException

from app import exports, monitor
from app.assessment_seed import export_public, restore_empty

REPO = "GiteshRao/05-geo-visibility-engine"
BRANCH = "codex/weekly-data"
REF = "refs/heads/main"
ISSUER = "https://token.actions.githubusercontent.com"
AUD = "https://pilgrim-geo-visibility-veq6.onrender.com/weekly"
WORKFLOW = f"{REPO}/.github/workflows/weekly.yml@{REF}"
LOG = logging.getLogger(__name__)
archive_state = "local"


def hosted():
    return (os.getenv("RENDER_SERVICE_ID") == "srv-dckcb3bl550s7394pr90" or
            os.getenv("RENDER_EXTERNAL_HOSTNAME") == "pilgrim-geo-visibility-veq6.onrender.com")


@lru_cache
def signing_keys():
    return jwt.PyJWKClient(ISSUER + "/.well-known/jwks", timeout=8)


def authorize(token):
    if not hosted() or not token or len(token) > 16000:
        raise HTTPException(403, "Weekly workflow required")
    try:
        key = signing_keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=AUD,
                            issuer=ISSUER, options={"require":["exp","iat","nbf","sub"]})
    except jwt.PyJWTError:
        raise HTTPException(403, "Invalid workflow identity") from None
    if (claims.get("repository_id") != "1505187349" or claims.get("repository") != REPO
            or claims.get("workflow_ref") != WORKFLOW or claims.get("ref") != REF
            or claims.get("event_name") not in {"schedule","workflow_dispatch","push"}):
        raise HTTPException(403, "Unauthorized workflow")


def archive(db):
    return {"version": 1, "data": json.loads(export_public(db)), "history": monitor.history()}


def restore(db):
    global archive_state
    if hosted():
        try:
            response = httpx.get(f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/weekly.json",
                                 params={"v": os.urandom(6).hex()}, timeout=8)
            if response.status_code == 404:
                archive_state = "initial"
            else:
                response.raise_for_status()
                payload = response.json()
                if payload["version"] != 1 or not payload["data"]["ai_answers"]:
                    raise ValueError("Invalid archive")
                history = payload["history"]
                if restore_empty(db, payload["data"]):
                    exports.OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
                    (exports.OUTPUT_DIR/"monitor.json").write_text(json.dumps(history),encoding="utf8")
                archive_state = "restored"
                return
        except Exception:
            db.rollback()
            LOG.exception("Weekly archive unavailable. Keeping bundled assessment read-only for scheduling")
            archive_state = "unavailable"
    restore_empty(db)
