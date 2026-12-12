from scout.models import Brief


def cell(value: str) -> str:
    return str(value).replace("\n", " ").replace("|", "\\|")


def markdown(brief: Brief) -> str:
    notes = brief.run_notes
    rec = brief.recommendations
    attribution = "[The Adzuna API](https://www.adzuna.co.uk/)" if notes.mode == "live" else notes.source
    lines = [
        f"# {brief.market.role} in {brief.market.location}", "",
        f"> {attribution} · As of {notes.as_of.isoformat()}", "", brief.summary, "",
        "## Evidence-backed insights", "",
        "| Finding | Confidence | Postings |", "| --- | --- | ---: |",
        *[f"| {cell(i.finding)} | {i.confidence} | {i.postings} |" for i in brief.insights], "",
        "## Recommendations", "", f"- **Job title** {rec.title}",
    ]
    band = rec.salary_band
    if band:
        lines.append(f"- **Annual salary band** {band.currency} {band.low:,}–{band.high:,} "
                     f"({band.sample_size} comparable postings)")
    else:
        lines.append("- **Annual salary band** Insufficient comparable evidence")
    lines.extend([
        "- **Skills to lead with** " + (", ".join(rec.skills) or "Insufficient skill evidence"), "",
        "## Hiring outlook", "", f"**{brief.outlook.label}** · {brief.outlook.reason}", "",
        "## Run notes", "",
        f"- Analysed {notes.postings_analysed} postings. Analysis batches — {notes.batches}. "
        f"Search expansions — {notes.retries}. Plan review {notes.plan_review}.",
        *[f"- Q: {x.question} A: {x.answer or '(no answer)'}" for x in notes.clarifications],
        *[f"- {note}" for note in notes.assumptions], "",
        "### Search log", "",
        "| Title | Location | Lookback | Page | Returned | Provider total | Issue |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ])
    for search in notes.searches:
        q = search["query"]
        total = search["provider_count"] if search["provider_count"] is not None else "—"
        lines.append(
            f"| {cell(q['title'])} | {cell(q['location'])} | {q['days']}d | {q['page']} | "
            f"{search['returned']} | {total} | {cell(search['issue']) or '—'} |"
        )
    if brief.evidence:
        lines.extend(["", "### Posting evidence", "",
                      "The JSON export maps each insight to its exact posting IDs.", "",
                      "| ID | Title | Employer | Posted | Source |", "| --- | --- | --- | --- | --- |"])
        for job in brief.evidence[:12]:
            url = job["url"]
            safe_url = url.replace(" ", "%20").replace(")", "%29").replace("(", "%28").replace("|", "%7C") if url else ""
            source = f"[Listing]({safe_url})" if safe_url else "—"
            lines.append(f"| {cell(job['id'])} | {cell(job['title'])} | {cell(job['company']) or '—'} | "
                         f"{job['date'] or '—'} | {source} |")
    return "\n".join(lines) + "\n"
