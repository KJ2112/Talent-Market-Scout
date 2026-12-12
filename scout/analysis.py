from collections import Counter
from datetime import date
import math
from statistics import median, quantiles

from scout.intake import normalize
from scout.models import (
    BatchOutcome, Count, Insight, Market, Outlook, Posting, PostingSkills, SalaryBand,
)

SKILL_ALIASES = {
    "sql": ["sql", "structured query language"],
    "postgresql": ["postgresql", "postgres", "postgre sql", "pgsql"],
    "python": ["python"], "r": ["r programming", "rstudio"],
    "microsoft excel": ["microsoft excel", "ms excel", "excel"],
    "power bi": ["power bi", "powerbi"], "tableau": ["tableau"], "dbt": ["dbt"],
    "aws": ["aws", "amazon web services"], "azure": ["azure", "microsoft azure"],
    "google cloud": ["google cloud", "gcp"],
    "typescript": ["typescript"], "javascript": ["javascript", "ecmascript"],
    "docker": ["docker"], "react": ["react", "react.js", "reactjs"],
    "kubernetes": ["kubernetes", "k8s"], "java": ["java"],
    "c++": ["c++"], "c#": ["c#"], "go": ["golang", "go programming"],
    "node.js": ["node.js", "nodejs", "node js"], ".net": [".net", "dotnet"],
    "git": ["git"], "terraform": ["terraform"], "spark": ["apache spark", "pyspark"],
    "snowflake": ["snowflake"], "machine learning": ["machine learning"],
    "data modelling": ["data modelling", "data modeling"], "etl": ["etl", "elt"],
    "autocad": ["autocad"], "revit": ["revit"], "solidworks": ["solidworks"],
    "project management": ["project management"],
}
DISPLAY = dict(zip(SKILL_ALIASES, [
    "SQL", "PostgreSQL", "Python", "R", "Microsoft Excel", "Power BI", "Tableau", "dbt",
    "AWS", "Azure", "Google Cloud", "TypeScript", "JavaScript", "Docker", "React",
    "Kubernetes", "Java", "C++", "C#", "Go", "Node.js", ".NET", "Git", "Terraform",
    "Apache Spark", "Snowflake", "Machine learning", "Data modelling", "ETL",
    "AutoCAD", "Revit", "SolidWorks", "Project management",
]))
ALIAS_MAP = {
    normalize(alias): key for key, aliases in SKILL_ALIASES.items() for alias in [key, *aliases]
}
PERIOD_FACTORS = {"annual": 1, "monthly": 12, "weekly": 52, "hourly": 2080}


def mentioned(phrase: str, normalized_text: str) -> bool:
    return f" {normalize(phrase)} " in f" {normalized_text} " and bool(normalize(phrase))


def literal_skills(posting: Posting) -> list[str]:
    snippet = normalize(posting.snippet)
    return [DISPLAY[key] for key, aliases in SKILL_ALIASES.items()
            if any(mentioned(alias, snippet) for alias in aliases)]


SKILL_CASE = {"ai": "AI", "llm": "LLM", "llms": "LLMs", "ml": "ML", "nlp": "NLP",
              "slm": "SLM", "slms": "SLMs", "api": "API", "apis": "APIs", "ui": "UI",
              "ux": "UX", "devops": "DevOps", "ci": "CI", "cd": "CD", "saas": "SaaS"}


def normalize_skills(row: Posting, suggestions: list[str]) -> list[str]:
    snippet = normalize(row.snippet)
    output = set()
    for label in suggestions:
        key = normalize(label)
        if not key or len(label) > 60:
            continue
        canonical = ALIAS_MAP.get(key)
        if canonical and any(mentioned(alias, snippet) for alias in [canonical, *SKILL_ALIASES[canonical]]):
            output.add(DISPLAY[canonical])
        elif not canonical and mentioned(label, snippet):
            output.add(" ".join(SKILL_CASE.get(word, word.title()) for word in key.split()))
    return sorted(output)


def valid_skills(postings: list[Posting], model_rows: list[PostingSkills]) -> list[PostingSkills]:
    suggested: dict[str, list[str]] = {}
    for row in model_rows:
        suggested.setdefault(row.posting_id, []).extend(row.skills)
    return [
        PostingSkills(posting_id=job.id,
                      skills=normalize_skills(job, suggested.get(job.id, []) + literal_skills(job)))
        for job in postings
    ]


def disclosed(posting: Posting) -> bool:
    return not posting.salary_predicted and any(
        value is not None and math.isfinite(value) and value > 0
        for value in (posting.salary_min, posting.salary_max)
    )


def annual_pay(posting: Posting, currency: str) -> int | None:
    if not disclosed(posting) or posting.salary_currency != currency:
        return None
    factor = PERIOD_FACTORS.get(posting.salary_period)
    values = [v for v in (posting.salary_min, posting.salary_max) if v is not None]
    if not factor or not all(math.isfinite(v) and v > 0 for v in values):
        return None
    if len(values) == 2 and values[0] > values[1]:
        return None
    annual = sum(values) / len(values) * factor
    if not math.isfinite(annual):
        return None
    result = round(annual)
    return result if result > 0 else None


def confidence(count: int, *, coverage: float = 1.0) -> str:
    if count >= 30 and coverage >= 0.35:
        return "High"
    if count >= 10 and coverage >= 0.15:
        return "Medium"
    return "Low"


def rank(values: list[str]) -> list[Count]:
    counts = Counter(values)
    return [Count(name=name, postings=count)
            for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))]


def analyse(
    postings: list[Posting], batches: list[BatchOutcome], market: Market, today: date
) -> tuple[list[Insight], dict, list[dict], SalaryBand | None, Outlook]:
    now = [job.id for job in postings if job.posted and 0 <= (today - job.posted).days <= 14]
    known_dates = [job.id for job in postings if job.posted and job.posted <= today]
    opted_pay = [job.id for job in postings if disclosed(job)]
    pay = {job.id: value for job in postings if (value := annual_pay(job, market.currency)) is not None}
    skills = {row.posting_id: row.skills for batch in batches for row in batch.postings}
    employers = {}
    employer_labels = {}
    for job in postings:
        if normalize(job.company) and normalize(job.company) not in {"confidential", "unknown", "undisclosed"}:
            employer_labels.setdefault(normalize(job.company), job.company)
            employers[job.id] = employer_labels[normalize(job.company)]
    employer_counts = rank(list(employers.values()))
    skill_counts = rank([skill for row in skills.values() for skill in row])
    count, salary_count = len(postings), len(pay)
    band = None
    if salary_count >= 5:
        low, _, high = quantiles(pay.values(), n=4, method="inclusive")
        band = SalaryBand(currency=market.currency, low=round(low), high=round(high),
                          median=round(median(pay.values())), sample_size=salary_count)

    def insight(finding, ids, coverage=1.0):
        return Insight(finding=finding, confidence=confidence(len(ids), coverage=coverage),
                       postings=len(ids), evidence_ids=ids)

    insights = [
        insight(f"{count} unique, relevant postings matched the search.", [job.id for job in postings]),
        insight(f"{len(now)} of {len(known_dates)} dated postings were listed in the last 14 days.",
                known_dates, len(known_dates) / (count or 1)),
        insight(f"{len(opted_pay)} of {count} postings disclosed pay ({len(opted_pay) / (count or 1):.0%}).",
                [job.id for job in postings]),
    ]
    if employer_counts:
        top = employer_counts[:3]
        names = {row.name for row in top}
        detail = ", ".join(f"{row.name} ({row.postings})" for row in top)
        insights.append(insight(f"The most active named employers were {detail}.",
                                [key for key, name in employers.items() if name in names],
                                len(employers) / (count or 1)))
    if band:
        insights.append(insight(
            f"Median annual pay was {band.currency} {band.median:,}. The middle 50% was "
            f"{band.currency} {band.low:,}–{band.high:,}.", list(pay), salary_count / (count or 1)))
    else:
        insights.append(insight(
            f"{salary_count} comparable pay records in {market.currency or 'the requested currency'}. "
            "At least 5 are needed to recommend a band.", list(pay), salary_count / (count or 1)))
    for row in skill_counts[:5]:
        noun = "posting" if row.postings == 1 else "postings"
        insights.append(insight(f"{row.name} appeared in {row.postings} {noun}.",
                                [key for key, items in skills.items() if row.name in items],
                                row.postings / (count or 1)))
    if len(now) >= 45 and len(employer_counts) >= 8:
        outlook = Outlook(label="Hard to fill", reason=(
            f"{len(now)} recent postings across a sample with {len(employer_counts)} named employers "
            "suggest strong competition. Candidate supply is unknown."))
    elif len(now) >= 15 and len(employer_counts) >= 3:
        outlook = Outlook(label="Competitive", reason=(
            f"{len(now)} recent postings and {len(employer_counts)} named employers indicate active demand. "
            "Candidate supply is unknown."))
    elif count >= 20 and len(known_dates) / count >= 0.6 and len(now) < 15:
        outlook = Outlook(label="Favourable", reason=(
            f"Only {len(now)} of {len(known_dates)} dated postings are recent; lower observed competition "
            "is directional because candidate supply is unknown."))
    else:
        outlook = Outlook(label="Competitive", reason=(
            "Evidence is insufficient to estimate demand pressure. This is a provisional label."))
    evidence = [
        {"id": job.id, "title": job.title, "company": job.company, "location": job.location,
         "employer_group": employers.get(job.id),
         "description": job.snippet, "date": job.posted.isoformat() if job.posted else None, "url": job.url or None,
         "skills": skills.get(job.id, []), "pay_disclosed": job.id in opted_pay,
         "salary_min": job.salary_min, "salary_max": job.salary_max, "salary_currency": job.salary_currency,
         "salary_period": job.salary_period, "salary_predicted": job.salary_predicted,
         "annual_pay": pay.get(job.id)}
        for job in postings
    ]
    metrics = {
        "employer_count": len(employer_counts),
        "employers": [row.model_dump() for row in employer_counts[:10]],
        "skills": [row.model_dump() for row in skill_counts[:20]],
        "recent": len(now), "dated": len(known_dates), "disclosed": len(opted_pay),
        "pay_share": round(len(opted_pay) / (count or 1), 4), "salary_sample": salary_count,
    }
    return insights, metrics, evidence, band, outlook
