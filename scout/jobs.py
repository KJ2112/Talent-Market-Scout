from datetime import date
import math
import re
import time
from urllib.parse import urlparse

import httpx
from langchain_core.tools import tool

from scout.demo_data import demo_search
from scout.intake import normalize
from scout.models import COUNTRIES, FetchResult, Mode, Posting, Query

PAGE_SIZE = 50
TRANSIENT = {408, 425, 429, 500, 502, 503, 504}


def salary_number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def parse_posting(raw: dict, country: str) -> Posting | None:
    if not raw.get("id") or not isinstance(raw.get("title"), str) or not raw["title"].strip():
        return None
    location = raw.get("location") if isinstance(raw.get("location"), dict) else {}
    company = raw.get("company") if isinstance(raw.get("company"), dict) else {}
    try:
        posted = date.fromisoformat(str(raw.get("created"))[:10])
    except ValueError:
        posted = None
    url = str(raw.get("redirect_url") or "")
    try:
        parsed = urlparse(url)
        url = url if parsed.scheme in {"http", "https"} and parsed.hostname else ""
    except ValueError:
        url = ""
    period = normalize(str(raw.get("salary_period") or "annual"))
    period = {
        "year": "annual", "yearly": "annual", "per year": "annual", "annual": "annual",
        "hour": "hourly", "hourly": "hourly", "per hour": "hourly",
        "month": "monthly", "monthly": "monthly", "per month": "monthly",
        "week": "weekly", "weekly": "weekly", "per week": "weekly",
    }.get(period, "unknown")
    areas = location.get("area")
    return Posting(
        id=f"adzuna-{country}-{raw['id']}", title=raw["title"].strip()[:200],
        company=str(company.get("display_name") or "")[:160],
        location=str(location.get("display_name") or "")[:200],
        areas=[str(area) for area in areas[:12]] if isinstance(areas, list) else [],
        posted=posted, url=url, snippet=str(raw.get("description") or "")[:1200],
        salary_min=salary_number(raw.get("salary_min")), salary_max=salary_number(raw.get("salary_max")),
        salary_currency=str(raw.get("salary_currency") or raw.get("currency") or COUNTRIES[country]).upper(),
        salary_period=period,
        salary_predicted=str(raw.get("salary_is_predicted", "0")).lower() not in {"0", "false"},
    )


def adzuna_search(
    query: Query, app_id: str, app_key: str, client: httpx.Client, sleep=time.sleep
) -> FetchResult:
    params = {
        "app_id": app_id, "app_key": app_key, "results_per_page": PAGE_SIZE,
        "what": query.title, "where": query.location, "max_days_old": query.days,
        "sort_by": "date", "content-type": "application/json",
    }
    url = f"https://api.adzuna.com/v1/api/jobs/{query.country}/search/{query.page}"
    issue = ""
    for attempt in range(3):
        delay = 0.5 * 2**attempt
        try:
            response = client.get(url, params=params)
            if response.status_code == 200:
                data = response.json()
                if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                    return FetchResult(query=query, issue="Adzuna returned an unexpected response.")
                rows = [
                    item for raw in data["results"] if isinstance(raw, dict)
                    if (item := parse_posting(raw, query.country)) is not None
                ]
                count = data.get("count")
                return FetchResult(query=query, postings=rows, provider_count=count if type(count) is int else None)
            issue = f"Adzuna returned HTTP {response.status_code}."
            if response.status_code not in TRANSIENT:
                break
            retry_after = response.headers.get("Retry-After", "")
            if re.fullmatch(r"[0-9]{1,7}", retry_after):
                delay = max(delay, int(retry_after))
                if delay > 5:
                    issue += f" Retry-After was {retry_after}s, exceeding this run's wait budget."
                    break
        except httpx.RequestError:
            issue = "Adzuna timed out or could not be reached."
        except ValueError:
            issue = "Adzuna returned invalid JSON."
            break
        if attempt < 2:
            sleep(delay)
    return FetchResult(query=query, issue=issue)


def make_search_tool(mode: Mode, app_id="", app_key="", client: httpx.Client | None = None):
    @tool("search_jobs", args_schema=Query)
    def search_jobs(title: str, location: str, country: str, days: int, page: int) -> dict:
        """Search one page of jobs for the supplied role title, geography and posting age."""
        query = Query(title=title, location=location, country=country, days=days, page=page)
        if country not in COUNTRIES:
            return FetchResult(query=query, issue="Unsupported Adzuna market.").model_dump(mode="json")
        if mode == "demo":
            return demo_search(query).model_dump(mode="json")
        if client is None:
            raise RuntimeError("Live job search needs an HTTP client.")
        return adzuna_search(query, app_id, app_key, client).model_dump(mode="json")
    return search_jobs
