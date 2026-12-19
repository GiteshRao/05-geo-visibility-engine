# BUILD_LOG — Pilgrim GEO/AEO Visibility Engine

An **ongoing, weekly** system (not a one-off report) that gives Pilgrim's brand
team a live read on the hair-fall / hair-growth category: the real questions
buyers ask, publishable content grounded in those questions, and how often
Pilgrim vs competitors show up in AI answers.

- **Repo:** this repository (incremental commits, one per phase — see below)
- **Live link:** `_TODO after Render deploy_` (config ready in `render.yaml`)
- **Entry point:** [app/main.py](app/main.py) · **Dashboard:** `GET /`

---

## 1. What it does (the three pillars)

| Pillar | What it produces | Where |
| --- | --- | --- |
| **1. Question mining** | Recurring buyer questions in users' own words, grouped and ranked by frequency + recency, with source links | [output/questions.csv](output/questions.csv) |
| **2. Content drafts** | 3 publishable drafts (FAQ / blog / comparison) grounded in real threads, no medical claims | [output/content/](output/content/) |
| **3. Share of voice** | How often Pilgrim vs competitors appear in AI answers for a fixed pool of buyer questions, per model, over time, plus which sources models cite | [output/share_of_voice.csv](output/share_of_voice.csv) |

It runs **on a schedule by itself** (APScheduler, weekly, UTC) and every stage is
**idempotent**: a second run *adds new data instead of duplicating it*.

---

## 2. Quick start

```bash
uv sync                                  # install (uv manages the env + lockfile)
cp .env.example .env                     # then fill in OPENAI_API_KEY (optional)
uv run uvicorn app.main:app --reload     # dashboard at http://127.0.0.1:8000
uv run pytest -q                         # 11 tests
```

Manual stage triggers (each also runs inside the weekly job):

```bash
uv run python -m scripts.collect         # 1. collect signals
uv run python -m scripts.group           # 2. group questions
uv run python -m scripts.sov             # 3. share of voice
uv run python -m scripts.content         # 4. content drafts
uv run python -m scripts.export_outputs  # 5. write output/ artefacts
```

Everything runs **without an OpenAI key** too — embeddings fall back to TF-IDF,
SoV falls back to a labelled `offline-stub` adapter, and drafts fall back to a
grounded template. A key simply upgrades quality.

---

## 3. Architecture

```
app/
  config.py            typed settings from env (.env locally, real env in prod)
  db.py                engine / session / schema bootstrap (SQLite local, Postgres prod)
  models.py            Signal, QuestionGroup, SignalGroupMap, PoolQuestion,
                       AiRun, AiAnswer, ShareOfVoice, ContentDraft, PipelineRun
  constants.py         subreddits, queries, brands + aliases, the 25-question SoV pool
  collectors/          source adapters (platform-agnostic, one fetch() each)
    seed.py            bundled synthetic Reddit-shaped threads (always available)
    pullpush.py        PullPush.io   (free, no key) — primary live source
    arctic_shift.py    Arctic Shift  (free, no key) — second live source
    reddit_oauth.py    Reddit OAuth app-only adapter (built, DISABLED until approved)
    runner.py          orchestration + content_hash dedup
  pipeline/
    vectors.py         OpenAI embeddings, TF-IDF lexical fallback
    grouping.py        greedy cosine clustering + LLM canonical labels
    brands.py          brand-alias detection + citation attribution
    sov.py             share-of-voice runner (idempotent per run_date/model)
    content.py         draft generation + medical-claim sanitiser
    run_all.py         one weekly pass of the whole engine
  llm/registry.py      model adapters (OpenAI live; offline stub; Gemini/Claude = extension point)
  dashboard.py         read-only JSON endpoints + HTML dashboard
  scheduler.py         APScheduler weekly job (+ one-shot boot run on an empty DB)
  exports.py           writers for questions.csv / share_of_voice.csv / content/
  templates/           Jinja2 + Chart.js dashboard
scripts/               thin CLI wrappers around each stage
tests/                 11 tests across dedup, grouping, SoV, content, end-to-end
```

### Data sources (and the Reddit-API decision)

Reddit's API key is free but needs a manual access request, which takes time. So
the collectors are a **swappable adapter layer** and the default live path uses
two **no-key Reddit archives**:

- **PullPush.io** — verified working live (returns real submissions).
- **Arctic Shift** — no-key archive, defensive parsing.
- **Bundled seed** (`app/seed/reddit_seed.jsonl`) — 48 synthetic threads so the
  pipeline is always runnable and demoable offline.

Once the Reddit access request clears, set `REDDIT_CLIENT_ID` /
`REDDIT_CLIENT_SECRET` and the OAuth collector activates with **no refactor** —
it is already wired into `collectors/runner.py` behind `has_reddit_oauth`.

---

## 4. Method (deliberately explainable)

**Question grouping.** Question-flagged signals are vectorised (OpenAI dense
embeddings; TF-IDF if no key), clustered greedily by cosine similarity against a
running centroid with a tunable threshold (`GROUP_DENSE_THRESHOLD`,
`GROUP_SPARSE_THRESHOLD`). Each cluster gets a canonical question — LLM-written
for the top 30, representative title as the cheap tail fallback. Groups are keyed
by a stable keyword signature and ranked by `mentions × recency`, so a rebuild
updates metrics and never duplicates groups.

**Dedup.** Every signal gets a `content_hash` (the Reddit id when present, else a
hash of the normalised text) with a **unique index**. Reruns therefore insert
only genuinely new rows — this is the property the brief tests.

**Share of voice.** A **fixed pool of 25 buyer questions** (`constants.POOL_QUESTIONS`)
is asked once per model. The prompt is identical for every run and **never names a
brand**, so measurement isn't biased toward Pilgrim. Brands are detected with
word-boundary alias regexes (`pipeline/brands.py`); citations are attributed by
domain. Results aggregate to one row per `run_date / model / brand`. Re-running the
same day **replaces** that model's rows rather than appending, so the trend stays
comparable. With only an OpenAI key, two OpenAI model variants are measured; adding
Gemini/Claude is one adapter class + one registry entry.

**Content drafts.** The three highest-opportunity groups become three drafts
(FAQ / blog / comparison). The LLM writes them when a key is present; otherwise a
topic-aware template grounded in the same real threads is used. **Every draft
passes through a medical-claim sanitiser** (rewrites "cures / treats / guarantees /
clinically proven / regrow…" to safe wording and appends a "not medical advice"
line), and each cites its source threads.

---

## 5. Engineering bar (how each requirement is met)

- **Own backend + API** — FastAPI app in [app/main.py](app/main.py) with `/health`,
  `/run`, and dashboard JSON endpoints (`/api/questions`, `/api/share-of-voice`,
  `/api/sources`, `/api/drafts`, `/api/snapshot`).
- **A real database** — SQLAlchemy 2.0 models; SQLite locally, Postgres (Supabase)
  in production via `DATABASE_URL`.
- **≥1 real HTTP third-party integration** — OpenAI (SoV answers, embeddings,
  labels, drafts) **and** PullPush.io for live Reddit data.
- **Secrets in env vars, never in the repo** — `config.py` reads env only; `.env`
  and `*.db` are git-ignored; `.env.example` documents every key.
- **Deployed link** — `render.yaml` (Render free web service, `uv sync --frozen`,
  `uvicorn` start, `/health` healthcheck). Fill `DATABASE_URL` + `OPENAI_API_KEY`
  as Render env vars and deploy.
- **Core logic is my own code** — collectors, clustering, brand detection, SoV
  aggregation, sanitiser and dashboard are all written here.

---

## 6. Scheduling / "second run adds data"

`app/scheduler.py` registers a weekly cron job (`RUN_DAY_OF_WEEK` @ `RUN_HOUR_UTC`,
UTC) and, on boot with an empty database, queues a one-shot run a few seconds later
so a fresh deploy has data without blocking the health check. To prove the
"runs by itself, adds not duplicates" property:

- `tests/test_dedup.py` — second collection run adds **0** rows.
- `tests/test_grouping.py` — rebuild produces the **same** group count.
- `tests/test_sov.py` — same-day re-run **replaces**, never duplicates.

---

## 7. Tests

```
uv run pytest -q     # 11 passed
```

Covers: content-hash stability + collection idempotency; grouping bounds + CSV
schema + rebuild idempotency; SoV one-row-per-brand + same-day idempotency + CSV
schema; content sanitiser + grounded/compliant drafts; full-pipeline snapshot and
every API endpoint via `TestClient`.

---

## 8. Build log (incremental commits)

| Phase | Commit | Summary |
| --- | --- | --- |
| 0 | `55baac4` | Scaffold FastAPI app, DB models, config, Render deploy config |
| 1 | `aeb119e` | Signal collectors (seed, PullPush, Arctic Shift, Reddit OAuth stub) + content_hash dedup + tests |
| 2 | `c2b63f8` | Question grouping (embeddings/TF-IDF + labels) + questions.csv export |
| 3 | `4128ca9` | Share-of-voice runner (fixed pool → model answers → brand + citation parse), idempotent per day |
| 4 | `5a04bdd` | Content drafts (FAQ/blog/comparison) grounded in real threads + medical-claim sanitiser |
| 5 | `c8e2783` | Weekly scheduler, full-pipeline orchestrator, live dashboard |

---

## 9. Limitations & next steps

- **Live Reddit OAuth** is pending approval; until then the no-key archives +
  seed provide the signal. The OAuth adapter is already wired and switching it on
  is config-only.
- **All data is synthetic/seed or free-tier** as allowed by the brief; results are
  illustrative, not a production measurement.
- **SoV breadth** currently reflects OpenAI models only (the key available);
  Gemini/Claude adapters are the documented extension point.
- **Deployment** is config-ready but must be run against your own Render + Supabase
  accounts (env vars are intentionally not in the repo).
