"""Render's weekly runner trusts one GitHub workflow and archives public data only."""
import json
import logging
import os
import re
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
archive_sha = None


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
            or claims.get("event_name") not in {"schedule","workflow_dispatch"}):
        raise HTTPException(403, "Unauthorized workflow")


def archive(db):
    return {"version": 1, "data": json.loads(export_public(db)), "history": monitor.history()}


def restore(db):
    global archive_state, archive_sha
    if hosted():
        try:
            # Resolve the head first. The raw branch URL can serve the previous
            # checkpoint for several minutes after a successful commit.
            response = httpx.get(f"https://api.github.com/repos/{REPO}/commits/{BRANCH}",
                                 params={"v": os.urandom(6).hex()}, timeout=8)
            if response.status_code == 404:
                archive_state = "initial"
            else:
                response.raise_for_status()
                sha = response.json()["sha"]
                if not re.fullmatch("[0-9a-f]{40}", sha):
                    raise ValueError("Unexpected checkpoint revision")
                response = httpx.get(f"https://raw.githubusercontent.com/{REPO}/{sha}/weekly.json",
                                     timeout=12)
                response.raise_for_status()
                payload = response.json()
                if payload["version"] != 1 or not payload["data"]["ai_answers"]:
                    raise ValueError("Invalid archive")
                history = payload["history"]
                data = payload["data"]
                from app.collectors.tavily import relevant
                excluded = {r["id"] for r in data["signals"]
                            if r["source"] == "tavily" and not relevant(r["title"])}
                if excluded:
                    data["signals"] = [r for r in data["signals"] if r["id"] not in excluded]
                    data["signal_group_map"] = []
                    data["question_groups"] = []
                if restore_empty(db, data):
                    if excluded:
                        from app.pipeline.grouping import build_groups
                        build_groups(db)
                        last = history[max(history)].get("weekly") if history else None
                        if last:
                            last["excluded"] = len(excluded)
                    exports.OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
                    (exports.OUTPUT_DIR/"monitor.json").write_text(json.dumps(history),encoding="utf8")
                archive_sha = sha
                archive_state = "restored"
                return
        except Exception:
            db.rollback()
            LOG.exception("Weekly archive unavailable. Keeping bundled assessment read-only for scheduling")
            archive_state = "unavailable"
    restore_empty(db)


def resume(db):
    """Keep the original collection and only request missing answers in this batch."""
    from sqlalchemy import select
    from app.models import PipelineRun
    from app.pipeline.sov import run_sov
    previous = monitor.last_weekly()
    day = previous["day"]
    start = db.scalar(select(PipelineRun.started_at).where(
        PipelineRun.kind=="sov", PipelineRun.run_date==day
    ).order_by(PipelineRun.id.desc()).limit(1))
    if start is None:
        raise ValueError("Cannot identify original batch")
    sov = run_sov(db, run_date=day, resume_since=start)
    return dict(run_date=day, sov=sov, resume=previous, websites={},
                collect={"new":previous.get("added",0)})
