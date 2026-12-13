"""Deterministic, entirely synthetic job markets for offline demonstrations."""
from datetime import date, timedelta
from random import Random

from scout.intake import normalize
from scout.models import FetchResult, Posting, Query

DEMO_DATE = date(2026, 12, 1)
MARKETS = {
    ("in", "bangalore"): (
        "Data Analyst", "Business Intelligence Analyst", 58, "INR", 900_000, 210_000,
        ["SQL", "Python", "Excel", "Power BI", "Tableau", "Postgres", "dbt"],
        ["Aster Commerce", "Cedar Metrics", "Indigo Retail", "Nimble Ledger", "Orchid Labs",
         "Cobalt Works", "Mosaic Energy", "Ripple Studio", "Cloudmint", "Westbridge"],
    ),
    ("us", "austin texas"): (
        "Software Engineer", "Software Developer", 34, "USD", 126_000, 22_000,
        ["Python", "AWS", "TypeScript", "Docker", "PostgreSQL", "React", "Kubernetes"],
        ["Barton Systems", "Clearfork Cloud", "Juniper Works", "Mesa Logic", "Sunline Robotics",
         "Longhorn Software", "Blue Oak", "Brightwave"],
    ),
}
PROJECTS = (
    "inventory forecasting", "subscription analytics", "regional logistics", "support triage",
    "merchant reconciliation", "customer identity", "fraud reporting", "billing migration",
    "data quality", "pricing experiments", "demand planning", "order tracking",
)


def demo_search(query: Query) -> FetchResult:
    city = normalize(query.location)
    if city in {"austin", "austin tx"}:
        city = "austin texas"
    statewide = query.country == "us" and city == "texas"
    market = MARKETS.get((query.country, "austin texas" if statewide else city))
    if market is None:
        return FetchResult(query=query, provider_count=0)
    role, alternate, size, currency, centre, spread, skills, companies = market
    requested = normalize(query.title)
    alias = "bi analyst" if currency == "INR" else "application developer"
    if requested not in {normalize(role), normalize(alternate), alias}:
        return FetchResult(query=query, provider_count=0)

    jobs = []
    # Preserve Austin's existing IDs and add distinct Dallas and Houston jobs.
    for i in range(size + 16 if statewide else size):
        location = query.location
        if statewide:
            location = "Austin, Texas" if i < size else ("Dallas, Texas", "Houston, Texas")[i % 2]
        rng = Random(930 + i)
        age = (i * 3) % 46 if currency == "USD" else rng.randrange(30)
        title = alternate if i % 5 == 4 else role
        if age > query.days or (requested != normalize(role) and title != alternate):
            continue
        company = companies[int(rng.random() ** 1.6 * len(companies))]
        midpoint = max(centre * .45, round(rng.gauss(centre, spread), -3))
        period = "hourly" if currency == "USD" and i % 8 == 2 else "annual"
        unit = 2080 if period == "hourly" else 1
        chosen = [skill for skill, probability in zip(skills, (.89, .72, .64, .51, .42, .32, .19))
                  if rng.random() < probability]
        if "Postgres" in chosen and i % 2:
            chosen[chosen.index("Postgres")] = "PostgreSQL"
        context = f"Work on {PROJECTS[i % len(PROJECTS)]} for the {company} team."
        schedule = ["Hybrid", "On-site", "Fully remote"][i % 3]
        jobs.append(Posting(
            id=f"demo-{query.country}-{i + 1:03}", title=title,
            company=company, location=location, areas=[location],
            posted=DEMO_DATE - timedelta(days=age),
            snippet=f"{schedule}. {context} Required skills: {', '.join(chosen)}.",
            salary_min=round(midpoint * .9 / unit, 2) if i % 4 else None,
            salary_max=round(midpoint * 1.1 / unit, 2) if i % 4 and i % 11 else None,
            salary_currency=currency, salary_period=period, salary_predicted=i % 13 == 0,
        ))
    jobs.sort(key=lambda job: job.posted, reverse=True)
    if jobs:
        jobs.insert(1, jobs[0].model_copy(update={"id": jobs[0].id + "-repost"}))
    start = (query.page - 1) * 50
    return FetchResult(query=query, postings=jobs[start:start + 50], provider_count=len(jobs))
