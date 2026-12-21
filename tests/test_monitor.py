from app import monitor


def test_paired_alerts():
    def answer(day, q, brand):
        return dict(date=day, question=q, model="m", brands=[brand])
    rows = [answer("01", "a", "Pilgrim"), answer("02", "a", "Mamaearth"),
            answer("02", "extra", "Pilgrim")]
    reports = monitor.reports(rows, [], 5)
    assert reports["01"]["alerts"] == []
    assert reports["02"]["visibility"]["pairs"] == 1
    assert {a["kind"] for a in reports["02"]["alerts"]} == {"Decline", "Competitor"}
    assert len(monitor.reports(rows[1:], [], 5)["02"]["alerts"]) == 0


def test_citations():
    def row(day, links):
        return dict(date=day, model="m", question="q", links=links)
    old = dict(url="https://example.org", matched=True)
    new = dict(url="https://example.org/new", matched=True)
    results = monitor.reports([], [row("1", [old]), row("2", [old, new, dict(url="skip", matched=False)])], 5)
    assert not results["1"]["alerts"]
    assert [a["url"] for a in results["2"]["alerts"]] == [new["url"]]


def test_delivery(monkeypatch):
    from app.db import SessionLocal
    cfg = monitor.get_settings()
    monkeypatch.setattr(cfg, "enable_email_reports", True)
    calls = []
    monkeypatch.setattr(monitor, "send", lambda _, report: calls.append(report) or "Sent")
    with SessionLocal() as db:
        assert monitor.record(db, {}) == "Not sent"
        for _ in range(2):
            assert monitor.record(db, {}, scheduled=True) == "Sent"
    assert len(calls) == 1
    assert calls[0]["alerts"][0]["kind"] == "Coverage"


def test_failure_does_not_abort(monkeypatch):
    from app.db import SessionLocal
    monkeypatch.setattr(monitor.get_settings(), "enable_email_reports", True)
    def fail(*args):
        raise OSError()
    monkeypatch.setattr(monitor, "send", fail)
    with SessionLocal() as db:
        assert monitor.record(db, {}, scheduled=True) == "Delivery failed"
    alerts = monitor.dashboard([], [])["days"][0]["alerts"]
    assert any(a["text"] == "Delivery failed" for a in alerts)
