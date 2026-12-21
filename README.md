# Pilgrim GEO / AEO Visibility Engine

A weekly dashboard for Pilgrim's brand team. It groups shopper questions about hair fall and hair growth, recommends content to review and measures which brands appear in AI answers for shoppers in India.

[Executive PDF](output/Pilgrim-GEO-Assessment.pdf) | [Three-minute demo](ASSESSMENT.md) | [Question groups](output/questions.csv) | [Brand measurements](output/share_of_voice.csv) | [Content drafts](output/content/)

## Explore the assessment without API keys

Choose **Code > Download ZIP** on GitHub and extract the archive. Open [output/dashboard.html](output/dashboard.html) in a browser and select **Executive report**. Keep the PDF in the same folder. GitHub's file viewer displays the HTML source.

1. **AI answers** compares Gemini and Groq responses to the same buyer question.
2. **Forum insights** links 30 question groups to 42 distinct discussions across four domains. Ten groups have multiple mentions. The remaining 20 are individual observations.
3. **Action center** ranks topics using discussion frequency, recency, Indian search suggestions and competitor mentions. **Content studio** includes three drafts with source links.
4. **Monitoring** compares identical model and question pairs across measurement dates.

5. **Evaluation & Reliability** shows coverage, matched answer changes, India search references and blind review. Run `python -m scripts.evaluate` to rebuild [the evaluation report](EVALUATION.md). Reviews stay in browser storage. Export labels before switching devices.

Filters and CSV exports work offline. New measurements, draft generation and server-side saves require the live application.

## What the benchmark found

Pilgrim appeared in **0 of 50 answers on each date**. Mamaearth appeared in 23 answers in the first run and 24 in the second. Each run asked Gemini and Groq the same 25 questions without naming Pilgrim.

| Brand | 19 Dec 2026 | 21 Dec 2026 |
| --- | ---: | ---: |
| Mamaearth | 46% | 48% |
| WOW Skin Science | 12% | 10% |
| Minimalist | 10% | 10% |
| Plum | 4% | 4% |
| The Derma Co | 2% | 2% |
| Pilgrim | 0% | 0% |

These rates describe 100 recorded answers. Several brands can appear together. Two dates are too few to establish a trend. The [source-assisted experiment](output/citations.csv) and the ongoing four-category product study use different prompts and stay separate from this benchmark.

## Run locally

Install Python 3.12 and [uv](https://docs.astral.sh/uv/). Use a separate clone for experimentation because pipeline runs write to `output/`.

```sh
git clone https://github.com/GiteshRao/05-geo-visibility-engine.git
cd 05-geo-visibility-engine
uv sync --frozen
uv run python -m scripts.assessment_check
uv run python -m pytest -q
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the [dashboard](http://127.0.0.1:8000/), [health check](http://127.0.0.1:8000/health) or [API documentation](http://127.0.0.1:8000/docs). Stop the server with Ctrl+C.

The server creates its own SQLite database. When the database is empty, the default startup job uses seed data and a labelled offline model if no keys are configured. To skip this job, set `RUN_ON_STARTUP=false` before launching. The submitted measurements remain available in the original offline snapshot.

## Configure live data

Copy [.env.example](.env.example) to `.env` and restart the app after changing settings. Keep secrets local.

| Setting | Purpose |
| --- | --- |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Configure both to reproduce the two-provider benchmark |
| `TAVILY_API_KEY` | Discover public forum threads and retrieve excerpts |
| `SERPAPI_API_KEY`, `FIRECRAWL_API_KEY` | Optional India suggestions and date enrichment |
| `SERVICE_API_KEY` | Protect manual runs and studio operations |
| `RUN_DAY_OF_WEEK`, `RUN_HOUR_UTC` | Set the weekly schedule, Monday 02:00 UTC by default |

Keep additional Reddit collectors disabled unless access is approved. Live calls consume provider quotas. For a protected manual run, send `POST /run` with the `X-API-Key` header. Use a single scheduler and a single writer per output directory.

## Architecture

```mermaid
flowchart LR
  A[Forum discovery] --> B[Deduplicate discussions]
  B --> C[Group questions by similarity]
  C --> D[Drafts and topic priorities]
  E[India search suggestions] --> D
  F[Fixed buyer questions] --> G[Gemini and Groq]
  G --> H[Answer history and brand counts]
  H --> D
  H --> I[Dashboard and weekly comparison]
  D --> I
  J[Separate assisted citation and ranking runs] --> I
  I --> K[CSV, Markdown, PDF and HTML]
```

FastAPI serves the dashboard. SQLAlchemy stores signals, groups and benchmark history. SQLite is the local default. APScheduler runs the weekly pipeline in one server process. Auxiliary sources, rankings and reports use the output directory.

### Measurement rules

- Normalize and hash incoming discussions before inserting. Recompute similarity groups and rank by frequency, then opportunity score. Unknown dates are left blank.
- Ask the same questions without naming Pilgrim. Count brand aliases in each answer and returned URLs once per brand. Divide by successful answers and show each model separately. A failed request is missing evidence.
- Repeating a model on the same date replaces its measurement. A new date adds history. Compare only matching question and model pairs. Provider output can change even at low temperature.
- Run `uv run python -m scripts.dashboard_snapshot` to refresh the saved dashboard and PDF after a live run. Run `uv run python -m scripts.assessment_check` to validate the submission. With Node installed, `node tests/action_center.cjs` exercises the offline dashboard logic.

### Deployment

[Deploy the full application to Render](https://dashboard.render.com/blueprint/new?repo=https://github.com/GiteshRao/05-geo-visibility-engine)

The free Blueprint sets RESTORE_ASSESSMENT=true and creates a service key. On an empty SQLite database it loads the assessment once. The snapshot excludes raw post bodies, author fields, private Studio drafts and credentials. The live dashboard serves the PDF and all recorded measurements on the same domain.

Set Tavily, Gemini and Groq keys in Render. Add SERPAPI_API_KEY and FIRECRAWL_API_KEY for fresh search suggestions and date enrichment. The owner enters the generated SERVICE_API_KEY in Content Studio to run generation or the pipeline. Never share credentials with reviewers.

Free services sleep after inactivity and the filesystem is temporary. Edits can disappear on restart or redeployment, and sleeping workers can miss scheduled runs. Keep the local collector as the durable source for this demo.


For Railway Websites, run `./scripts/railway_site.ps1` in PowerShell to validate and stage the two-file website locally. Use `./scripts/railway_site.ps1 -Publish` to sign in and publish it publicly. Use `-Refresh -Publish` on the collector machine to publish new measurements later. Requires Node, npm and the project virtual environment. Only the dashboard and companion PDF are deployed. Anyone with the link can access all embedded answer data. The public site has no runtime API or background jobs. Keep the collector running separately.

The review archive contains a read-only site with an index page and companion PDF. For a live server, use a single always-on worker, durable database and persistent output volume. Configure the secrets privately and restrict write endpoints before granting access. The Render blueprint is a starting configuration. A sleeping instance can miss scheduled jobs. Confirm /health and a second dated measurement before claiming unattended production operation.



### Citation tracking

Run `python -m app.pipeline.citations` from the project root with the virtual environment active. Configure Tavily and Gemini or Groq. Re-running skips completed question/model pairs for the day. Retries can retrieve different excerpts. Set `ENABLE_CITATION_RUNS=true` to include this in pipeline runs. This costs up to 25 Tavily searches and 50 model calls per complete two-model pass, excluding retries.

Open `/#citations` or read `/api/citations`. The JSON history includes answers without citations. The file `output/citations.csv` contains one row per accepted link. Regenerate the offline view with `python -m scripts.dashboard_snapshot`. Use one writer at a time.

Each model selects from up to five distinct domains in India-focused search results. A match checks quoted wording against the supplied excerpt. It does not establish factual accuracy, current page availability or spontaneous AI citations. Official-site attribution uses the configured host and its subdomains. Brand mentions on other sites do not count.

### Weekly monitoring

Run one application worker with lifespan enabled. Keep it running at the scheduled time (Monday 02:00 UTC by default). The weekly job uses the existing pipeline and its provider quotas. It archives reports in `output/weekly/YYYY-MM-DD.txt`. See `/#monitor` and `/api/monitor`. Refresh after a run. The browser stores publication markers and read flags per origin.

The dashboard compares consecutive measurement dates for each data source. Rates cover all answers. Changes use common model and question pairs only. Set `ALERT_THRESHOLD_PP` to a positive percentage-point threshold up to 100. New assisted page URLs require excerpt matches. Set `ENABLE_CITATION_RUNS=true` to collect them weekly.

For optional weekly mail, copy the SMTP settings from .env.example to .env, set SMTP_USER to the sender email, supply the provider password and REPORT_TO, then enable ENABLE_EMAIL_REPORTS and restart. Use a STARTTLS server. Manual runs and startup runs do not email. Check the inbox for delivery failures.

### Advanced visibility

Open `/#advanced` or `/api/advanced`. Product rankings are stored separately in `output/advanced.json`. The 240 questions cover 40 product types, with five unbranded questions and one Pilgrim comparison per type. Rankings and sentiment are the models' own assessments. Review product names and source claims before using them.

Run `python -m app.pipeline.advanced --offset 8 --limit 8` for the next eight questions after the pilot. Increase offset by eight for subsequent batches. Same-day retries skip saved results. Different dates appear separately. Use one writer at a time. Run `python -m scripts.dashboard_snapshot` to update the offline copy.

Set ADVANCED_BATCH_SIZE to repeat the first N questions in pipeline runs. Zero disables automatic collection. A full two-model run with Tavily could require 960 model responses and 240 searches before retries. A provider hitting a rate limit pauses for the rest of that batch. Optional OpenRouter uses OPENROUTER_API_KEY and OPENROUTER_MODEL with a JSON-capable model. Restart after editing settings.

### Executive assessment

Open `/#executive` for the latest decision brief. The live PDF endpoint `/api/assessment.pdf` reads saved measurements without calling a provider. The pipeline and `python -m scripts.dashboard_snapshot` also write `output/Pilgrim-GEO-Assessment.pdf`. Keep the PDF beside dashboard.html when sharing offline.

Use the fixed haircare series for trend comparisons. Assisted citations and first-pass product rankings are secondary diagnostics. Their dates, model coverage and question sets can differ. Branded questions explicitly prompt Pilgrim. Review partial samples and linked sources before drawing conclusions.

## Weekly verification

GitHub Actions requests the Render health endpoint on Mondays at 01:52 UTC and checks for a scheduled result after 02:00 UTC. It reports missing or partial measurements without using a provider key. A delayed workflow or a Render restart can still interrupt collection. Manual workflow dispatch checks connectivity only.
