from app.collectors import seed, tavily, runner
from app.config import get_settings


def test_tavily_selection(monkeypatch):
    monkeypatch.setattr(get_settings(), "tavily_api_key", "test")
    sources = runner._sources()
    names = [name for name, _ in sources]
    # Tavily runs alongside the seed fallback so the pipeline always has signal.
    assert names[0] == "tavily"
    assert "seed" in names


def test_thread_metadata():
    item = dict(title="Does rosemary oil help hair growth? | Mumsnet",
                url="https://www.mumsnet.com/talk/style/123#post")
    signal = tavily.parse_result(item, "oil")
    assert signal.created_utc is None
    assert signal.title.endswith("?") and "#" not in signal.url
    item["published_date"] = "2025-10-01"
    assert tavily.parse_result(item, "oil").created_utc.year == 2025
    assert not tavily.parse_result(dict(item, url="https://reddit.com/talk/a"), "oil")
    assert not tavily.parse_result(dict(item, title="Best shampoo for hair loss"), "oil")


def test_post_date_and_forum_filters():
    assert tavily.first_post("14/02/2023 13:26 15/02/2023 11:30").date().isoformat() == "2023-02-14"
    assert tavily.first_post("Copyright 2025") is None
    assert tavily.first_post("31/02/2024 11:22") is None
    assert not tavily.relevant("Has anyone used a lash growth serum that worked?")


def test_forum_intents():
    from app.pipeline.grouping import forum_intent

    assert forum_intent("Post partum hair loss??") == forum_intent("Hair fall after pregnancy?")
    assert forum_intent("How to dilute minoxidil liquid, no foam?") is None


def test_haircare_scope():
    assert not tavily.relevant("What actually works for age spots: serums, peels, lasers or cryotherapy?")
    assert not tavily.relevant("Scalp psoriasis shampoo v nice hair: is there a solution?")
    assert not tavily.relevant("What serum helps with fine lines?")
    assert tavily.relevant("Which serum helps with thinning hair in India?")
