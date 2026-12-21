"""Build dated reports from recorded answers. Never run collectors from the dashboard."""
import json
import logging
import smtplib
import ssl
from collections import defaultdict
from datetime import date
from email.message import EmailMessage

from app import exports
from app.config import get_settings
from app.constants import BRANDS

log = logging.getLogger(__name__)


def grouped(rows):
    days = defaultdict(dict)
    for row in rows:
        days[row["date"]][row["model"], row["question"]] = row
    return days


def reports(answers, citations, threshold):
    result = {}
    for assisted, rows in [(False, answers), (True, citations)]:
        previous, prior = {}, None
        for day, current in sorted(grouped(rows).items()):
            report = result.setdefault(day, {"date": day, "alerts": []})
            keys = current.keys() & previous.keys()
            summary = dict(total=len(current), previous=prior, pairs=len(keys))
            if assisted:
                report["sources"] = summary
                def urls(records, subset):
                    return {link["url"] for k in subset for link in records[k]["links"] if link["matched"]}
                summary["pages"] = len(urls(current, current))
                if keys:
                    for url in sorted(urls(current, keys) - urls(previous, keys)):
                        report["alerts"].append(dict(kind="Citation", text="New matched page in assisted answers", url=url))
            else:
                report["visibility"] = summary
                summary["brands"] = []
                for brand in BRANDS:
                    def count(records, subset):
                        return sum(brand in records[k]["brands"] for k in subset)
                    hits = count(current, current)
                    delta = (count(current, keys) - count(previous, keys)) * 100 / len(keys) if keys else None
                    summary["brands"].append(dict(name=brand, hits=hits, rate=round(hits*100/len(current), 1),
                                                  delta=round(delta, 2) if keys else None))
                    if keys and abs(delta) >= threshold:
                        kind = ("Decline" if delta < 0 else "Gain") if brand == "Pilgrim" else "Competitor"
                        report["alerts"].append(dict(kind=kind, text=f"{brand} {delta:+.2f} percentage points across {len(keys)} pairs"))
            previous, prior = current, day
    return result


def history():
    path = exports.OUTPUT_DIR / "monitor.json"
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def last_weekly():
    for day, row in sorted(history().items(), reverse=True):
        if row.get("weekly"):
            return dict(day=day, **row["weekly"])
    return None


def dashboard(answers, citations):
    cfg = get_settings()
    days = reports(answers, citations, cfg.alert_threshold_pp)
    for day, status in history().items():
        row = days.setdefault(day, {"date": day, "alerts": []})
        row["delivery"] = status["delivery"]
        row["alerts"].extend(status["warnings"])
    return dict(weekly=last_weekly(), days=[days[d] for d in sorted(days, reverse=True)], threshold=cfg.alert_threshold_pp,
                schedule=f"{cfg.run_day_of_week.upper()} {cfg.run_hour_utc:02d}:00 UTC",
                email=cfg.enable_email_reports, citations=cfg.enable_citation_runs)


def digest(report):
    lines = ["Pilgrim GEO report · " + report["date"]]
    if v := report.get("visibility"):
        lines.append(f"{v['total']} answers · {v['pairs']} comparable pairs")
        for b in v["brands"]:
            change = "baseline" if b["delta"] is None else f"{b['delta']:+.2f} pp"
            lines.append(f"{b['name']} {b['rate']}% ({change})")
    if s := report.get("sources"):
        lines.append(f"{s['pages']} unique excerpt-matched pages from {s['total']} assisted answers")
    lines.extend(a["kind"] + " · " + a["text"] + " " + a.get("url", "") for a in report["alerts"])
    return "\n".join(lines)


def send(cfg, report):
    if not all([cfg.smtp_host, cfg.smtp_user, cfg.smtp_password, cfg.report_to]):
        return "Missing email settings"
    msg = EmailMessage()
    msg["Subject"] = "Pilgrim GEO weekly report · " + report["date"]
    msg["From"], msg["To"] = cfg.smtp_user, cfg.report_to
    msg.set_content(digest(report))
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=20) as client:
        client.starttls(context=ssl.create_default_context())
        client.login(cfg.smtp_user, cfg.smtp_password)
        client.send_message(msg)
    return "Sent"


def record(db, result, scheduled=False):
    from app.dashboard import answer_explorer
    from app.pipeline.citations import records
    cfg = get_settings()
    day = result.get("run_date", date.today().isoformat())
    states = history()
    delivery = states.get(day, {}).get("delivery", "Not sent")
    warnings = []
    def warn(text):
        warnings.append(dict(kind="Coverage", text=text))
    sov = result.get("sov", {})
    if not sov or not sov.get("results") or sov.get("models") == ["offline-stub"]:
        warn("No live visibility run completed. Check the pipeline and model settings.")
    for model, info in sov.get("results", {}).items():
        if info.get("retained"):
            warn(f"{model} returned {info['fresh']} fresh answers. Kept {info['retained']} earlier answers.")
        if info["total_questions"] < sov["questions"]:
            warn(f"{model} returned {info['total_questions']} of {sov['questions']} answers.")
    if cfg.enable_citation_runs and result.get("citations", {}).get("status") != "success":
        warn("Assisted citation collection was incomplete or unavailable.")
    if result.get("advanced", {}).get("status", "success") != "success":
        warn("Advanced product rankings are incomplete. Check model availability and quotas.")
    if scheduled:
        report = reports(answer_explorer(db), records(), cfg.alert_threshold_pp).get(day, dict(date=day, alerts=[]))
        report["alerts"].extend(warnings)
        archive = exports.OUTPUT_DIR / "weekly"
        archive.mkdir(parents=True, exist_ok=True)
        (archive / f"{day}.txt").write_text(digest(report), encoding="utf8")
    if scheduled and cfg.enable_email_reports and delivery != "Sent":
        try:
            delivery = send(cfg, report)
        except Exception as exc:
            log.warning("Report email failed (%s)", type(exc).__name__)
            delivery = "Delivery failed"
        if delivery != "Sent":
            warn(delivery)
    weekly = states.get(day, {}).get("weekly")
    if scheduled:
        if result.get("resume"):
            warnings.extend(a for a in states[day]["warnings"]
                            if not any(a["text"].startswith(model+" returned ") for model in sov.get("results", {})))
        elif not result.get("collect", {}).get("fetched"):
            warn("No signals fetched. Check the provider before relying on this run.")
        counts = sov.get("results", {})
        weekly = {"status": "failed", "fresh": 0}
        if counts and "offline-stub" not in counts:
            fresh = sum(info.get("fresh", info["total_questions"]) for info in counts.values())
            complete = fresh == len(counts) * sov["questions"] and not warnings
            weekly = {"status": "complete" if complete else "partial", "fresh": fresh,
                      "added": result.get("collect",{}).get("new",0)}
            if result.get("resume"):
                weekly["recovered"] = fresh - result["resume"]["fresh"]
                weekly["excluded"] = result["resume"].get("excluded",0)
    states[day] = dict(delivery=delivery, warnings=warnings, weekly=weekly)
    root = exports.OUTPUT_DIR
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "monitor.tmp"
    tmp.write_text(json.dumps(states), encoding="utf8")
    tmp.replace(root / "monitor.json")
    return delivery
