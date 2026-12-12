# Talent Market Scout design

## Architecture

The `StateGraph` runs intake, planning, gathering, parallel batch analysis, and brief generation. The intake edge chooses whether to request clarification or continue. The fetch edge measures unique, relevant postings and broadens the search at most twice. Each expansion adds 30 days and prioritises an untried title variant within the approved role and geography. Thin or empty markets still produce a brief with the observed coverage.

`ScoutState` keeps the raw request, normalized market, clarification history, approved plan, retry count, query log, accepted postings, analysis batches and the brief. This exposes the facts each routing decision used. In live mode Gemini chooses calls from eligible `search_jobs` arguments exposed by a LangChain tool. The collector applies title and location filters, deduplicates, and tracks the results of each call.

LangGraph `Send` dispatches bounded batches in parallel. The model extracts skills grounded in description snippets. Python combines batches and computes counts, recency, quartiles, and confidence. The Pydantic brief links every insight to its supporting posting IDs. In the Bangalore sample from [The Adzuna API](https://www.adzuna.co.uk/), 49 matches support the demand count. Just six support the median salary, so it carries low confidence.

## Human review

Clarification and optional plan review use `interrupt()`. A SQLite checkpointer stores the pause and preceding state under a thread ID. The web app and CLI use `Command(resume=…)` on that thread. Clarification records each answer before intake reruns. Three unresolved clarification rounds end with a request to restart with clearer scope. The API checks the pause ID so a stale form cannot advance a newer question. A separate LangGraph Store remembers an opt-in currency preference across searches.

## Failure modes

Adzuna can omit salaries, abbreviate skills, return duplicates, or cover one city better than another. The search count describes the retrieved sample. Comparing annualised midpoints obscures different schedules and seniority levels. The hiring outlook estimates demand pressure from postings. Candidate supply, fill rates, and time-to-hire need independent data. The default cap of three Adzuna requests includes retries. A six-hour page cache saves quota at the cost of freshness. Fewer than five comparable salaries suppress the band. Failed model extraction falls back to phrase matching with a run note.

## Next steps

Calibrate relevance and duplicate detection against labeled real searches, measure skill extraction against complete descriptions, and validate the hiring outlook with candidate-supply and fill-rate data. Add authentication and a service-grade checkpoint store before deploying a shared app.
