import json
from types import SimpleNamespace

from scripts import collect_remaining as batch


def test_resume_across_days_and_cache(tmp_path, monkeypatch):
    app = batch.a
    item = app.catalog()[8]
    providers = ["groq:test","gemini:test"]
    monkeypatch.setattr(batch,"STATE",tmp_path/"state.json")
    monkeypatch.setattr(batch,"CACHE",tmp_path/"cache.json")
    monkeypatch.setattr(app,"models",lambda:providers)
    monkeypatch.setattr(app,"catalog",lambda:[item]*9)
    monkeypatch.setattr(batch,"credits",lambda:800)
    monkeypatch.setattr(batch,"time",SimpleNamespace(time=lambda:123456,sleep=lambda n:None))
    monkeypatch.setattr(app,"ask",lambda *args:[])
    searches=[]
    def search(q):
        searches.append(q)
        return [dict(url="https://example.org")]
    monkeypatch.setattr(batch,"a",app)
    monkeypatch.setattr(app,"retrieve",search)
    app.save([dict(**item,date="2020-01-01",model=providers[0],mode="Unaided",picks=[])])
    batch.run()
    assert len(app.read())==4
    app.save(app.read()[:-1])
    batch.run()
    assert len(app.read())==4
    assert len(searches)==1
    assert json.loads(batch.STATE.read_text())["completed_questions"]==1
