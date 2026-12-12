# Scout · Talent Market Intelligence

Scout turns a job title and location into a hiring brief. A recruiter can inspect the postings behind a skill, compare annual pay, and see which employers are hiring. The same LangGraph workflow powers the browser and CLI.

[2:24 walkthrough](demo/Scout-Walkthrough.mp4) · [Design write-up](WRITEUP.md) · [Bangalore sample](samples/clear/brief.md) · [Austin sample](samples/ambiguous/brief.md)

![Scout displaying a synthetic Data Analyst market in Bangalore](demo/Scout-preview.jpg)

## Start locally

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository root. The lockfile pins the dependencies. Development and testing used Python 3.12.

```sh
uv sync --locked --python 3.12
cp -n .env.example .env
uv run uvicorn scout.web:app --host 127.0.0.1 --port 8000
```

Open [localhost:8000](http://127.0.0.1:8000). The first screen shows a **synthetic** example. Select **New search** to start a fresh run.

| Request | What to try |
| --- | --- |
| Data Analyst · Bangalore | Run directly. Select SQL to inspect its 49 supporting postings. Select a salary bar to examine a pay interval. |
| Engineer · Texas | Enable plan review. Answer Software Engineer and Austin, Texas. Approve the plan and open Run notes to see why the window expanded. |

Demo mode has fixtures for those two markets. Other combinations can produce an empty sample. The fixtures are reproducible as of 1 December 2026. They illustrate the workflow and carry no real hiring evidence.

## Use real postings

Set the following variables in `.env` and restart the server. Select **Live Adzuna** for a new search. Live mode sends the request and listing snippets to OpenAI and uses the Adzuna listings endpoint. Both services require valid credentials.

| Variable | Purpose |
| --- | --- |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | [Adzuna developer account](https://developer.adzuna.com/) |
| `OPENAI_API_KEY` | [OpenAI API credentials](https://platform.openai.com/api-keys) |
| `OPENAI_MODEL` | Chat model with tool calling and structured output, default `gpt-4.1-mini` |
| `SCOUT_MODE` | Select `demo` or `live` for new requests |
| `SCOUT_DB` | SQLite path, default `.scout/checkpoints.sqlite3` |

Search history keeps the last 20 thread references in the browser. Select a paused run to continue after a refresh or server restart. The optional currency preference lives in a LangGraph SQLite Store keyed by browser profile. Clear the currency and save again to use local market defaults.

## Run from a terminal

```sh
uv run python -m scout "Data Analyst" "Bangalore" --mode demo --out .scout/report
uv run python -m scout "Engineer" "Texas" --mode demo --review-plan
uv run python -m scout "Backend Engineer" "London, UK" --mode live --seniority Senior
uv run python -m samples.generate
uv run pytest -q
```

Each sample includes `brief.json`, `brief.md`, and `interaction.json`. The generator uses the same graph and interrupt/resume path as the interactive app. The tests use synthetic and mocked provider responses, including a 225-posting run, an interrupted process, and rate limits.

## Workflow

```mermaid
flowchart TD
    intake[Resolve hiring request] -->|Ambiguous| clarify[Ask up to three questions]
    clarify -->|Resume| intake
    intake -->|Unresolved after three rounds| stop[Return clarification history]
    intake -->|Clear| plan[Plan title variants and date window]
    plan -->|Optional| review[Approve or edit]
    plan -->|Direct| fetch[Select tools and deduplicate results]
    review --> fetch
    fetch -->|Below minimum| broaden[Expand by 30 days up to twice]
    broaden --> fetch
    fetch -->|Ready or budget reached| workers[Analyse batches in parallel]
    workers --> output[Validate brief and export evidence]
```

| Code | Responsibility |
| --- | --- |
| [Graph](scout/graph.py) | Typed state, routing, interrupt nodes, parallel workers, final brief |
| [Service](scout/service.py) | Thread checkpoints, pause IDs, saved preferences, model setup |
| [Research](scout/research.py) and [jobs](scout/jobs.py) | Bound tool selection, Adzuna requests, relevance, deduplication and retries |
| [Analysis](scout/analysis.py) | Skill aliases, annualisation, quartiles, confidence and outlook |
| [Models](scout/models.py) and [rendering](scout/render.py) | Pydantic schemas and Markdown export |

## Reading the numbers

- **Demand** counts unique matching ads in the retrieved sample. Provider totals overlap. The search starts at 30 days and targets up to 240 unique postings, with a default minimum of 25. Each round fetches at most eight pages of 50. Failed requests retry at most twice on transient errors.
- **Pay** excludes predicted figures, unknown periods, inverted ranges and currency mismatches from quartiles. Each posting contributes one midpoint or its available bound. Hourly, weekly and monthly amounts use 2,080 hours, 52 weeks or 12 months. Missing Adzuna units default to annual local amounts. The proposed band is the inclusive 25th–75th percentile with at least five comparable records. Disclosure counts can exceed the comparable sample.
- **Skills** count once per posting. A grounded model extraction and phrase matcher merge names such as Postgres and PostgreSQL. Identical skill labels repeated in one ad add one vote.
- **Confidence** is High at 30 supporting postings and at least 35% coverage where applicable. Medium starts at 10 postings and 15% coverage. Remaining results are Low. The thresholds make thin samples visible and limit confidence when evidence covers a narrow share of the sample. They are heuristic.
- **Outlook** uses listings from the last 14 days and distinct named employers. At least 45 recent postings and eight employers imply Hard to fill. At least 15 and three imply Competitive. Fewer than 15 recent listings can imply Favourable with at least 20 postings and 60% dated coverage. Other cases receive a provisional Competitive label with an explicit uncertainty note.

## Known limits

Supplier coverage, truncated descriptions, staffing agencies and similar reposts can skew results. Strict location, level and work-mode filters can miss matches. The feed gives no direct candidate-supply or time-to-hire data. In live mode an exhausted API request yields a partial result or an explicit failure note. A failed model extraction uses a local matcher and a run note.

The local server serializes graph invocations and runs parallel batches within a search. It stores posting data and run state on disk. A shared deployment would need authentication, per-user storage and retention controls. Keep the local database and `.env` private.
