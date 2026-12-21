"""Finite, restartable collection for the remaining Phase 9 catalog."""
import json
import time
from datetime import date, datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sqlalchemy import create_engine

from app.config import get_settings
from app.pipeline import advanced as a

ROOT = Path("output")
STATE = ROOT / "batch_progress.json"
CACHE = ROOT / "batch_sources.json"
DAY = 86400
MODES = ("Unaided", "Web-assisted")


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def credits():
    response = httpx.get("https://api.tavily.com/usage", timeout=20,
                         headers={"Authorization":"Bearer "+get_settings().tavily_api_key})
    response.raise_for_status()
    usage = response.json()
    acct = usage["account"]
    remaining = acct["plan_limit"] - acct["plan_usage"]
    key = usage.get("key", {})
    if key.get("limit") is not None:
        remaining = min(remaining, key["limit"]-key["usage"])
    return remaining


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def key(row):
    return (row["question"], row["mode"], row["model"])


def run():
    providers = [m for m in a.models() if m.startswith(("gemini:", "groq:"))]
    if len(providers)!=2:
        raise RuntimeError("Both pilot providers required")
    selected = a.catalog()[8:]
    state = json.loads(STATE.read_text(encoding="utf8")) if STATE.exists() else {}
    cache = json.loads(CACHE.read_text(encoding="utf8")) if CACHE.exists() else {}
    calls = state.setdefault("requests", {m:[] for m in providers})
    pause = state.setdefault("pause_until", {})
    attempts = state.setdefault("attempts", {})
    start = state.setdefault("started", time.time())
    done = {key(r) for r in a.read()}
    tasks = [(i, item, mode) for i,item in enumerate(selected) for mode in MODES]
    def status(label):
        counts = [sum((r["question"],mode,m) in done for mode in MODES for m in providers) for r in selected]
        state.update(status=label, updated=stamp(), completed_questions=counts.count(4),
                     saved_answers=sum(counts), target_answers=4*len(selected), searches=len(cache))
        write(STATE,state)
        print(stamp(),label,sum(counts),counts.count(4),flush=True)
    status("Starting")
    last_check = 0
    with ThreadPoolExecutor(2) as pool:
        while True:
            now = time.time()
            for m in providers:
                calls[m] = [t for t in calls[m] if t>now-DAY]
                cap = 40 if now-start<DAY else 64
                if len(calls[m])>=cap:
                    pause[m] = max(pause.get(m,0),calls[m][0]+DAY+5)
            ready = [m for m in providers if pause.get(m,0)<=now]
            missing = set()
            for i,item,mode in tasks:
                q = item["question"]
                def pending(m):
                    return (q,mode,m) not in done and attempts.get(f"{i}-{mode}-{m}",0)<3
                missing.update(m for m in providers if pending(m))
                active = [m for m in ready if pending(m)]
                if active:
                    break
            else:
                if not missing:
                    status("Complete" if state["saved_answers"]==928 else "Review gaps")
                    return
                status("Waiting for quota")
                time.sleep(max(1,min(900,min(pause[m]-now for m in missing))))
                continue
            state["batch"] = i//8+1
            pages = []
            if mode=="Web-assisted":
                if q not in cache:
                    try:
                        if not last_check or len(cache)-last_check>=8:
                            remaining = credits()
                            if remaining<=40:
                                status("Search reserve reached")
                                return
                            last_check = len(cache)
                        cache[q] = a.retrieve(q)
                        write(CACHE,cache)
                    except Exception as exc:
                        status("Search paused "+type(exc).__name__)
                        return
                pages = cache[q]
                if not pages:
                    for m in providers:
                        attempts[f"{i}-{mode}-{m}"]=3
                    continue
            for m in active:
                calls[m].append(time.time())
            status("Collecting batch "+str(i//8+1))
            jobs = {m:pool.submit(a.ask,m,q,pages,False) for m in active}
            for m,job in jobs.items():
                ident = f"{i}-{mode}-{m}"
                try:
                    picks = job.result()
                except Exception as exc:
                    code = getattr(exc,"status_code",None)
                    state["last_error"] = [stamp(),m,type(exc).__name__,code]
                    if code==429:
                        delay = 900 if state.get(m,0)<1 else DAY
                        state[m] = state.get(m,0)+1
                        pause[m] = time.time()+delay
                    elif code in (401,403):
                        status("Check provider credentials")
                        return
                    else:
                        attempts[ident] = attempts.get(ident,0)+1
                        pause[m] = time.time()+60
                    continue
                state[m] = 0
                rows = a.read()
                row = dict(**item,date=date.today().isoformat(),model=m,mode=mode,picks=picks,
                           sources=[p["url"] for p in pages])
                if not any(key(r)==key(row) for r in rows):
                    a.save(rows+[row])
                done.add(key(row))
                status("Saved batch "+str(i//8+1))
            time.sleep(22)


if __name__=="__main__":
    ROOT.mkdir(exist_ok=True)
    # A single process holds the SQLite writer lease, released automatically on exit.
    with create_engine("sqlite:///output/batch_lock.db",connect_args={"timeout":1}).connect() as lock:
        lock.exec_driver_sql("BEGIN IMMEDIATE")
        run()
