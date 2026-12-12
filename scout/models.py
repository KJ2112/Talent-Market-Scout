from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Mode = Literal["demo", "live"]
WorkMode = Literal["any", "remote", "hybrid", "on-site"]
COUNTRIES = {
    "at": "EUR", "au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD",
    "ch": "CHF", "de": "EUR", "es": "EUR", "fr": "EUR", "gb": "GBP",
    "in": "INR", "it": "EUR", "mx": "MXN", "nl": "EUR", "nz": "NZD",
    "pl": "PLN", "sg": "SGD", "us": "USD", "za": "ZAR",
}


class HiringRequest(BaseModel):
    role: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=100)
    seniority: str = Field(default="", max_length=60)
    work_mode: WorkMode = "any"
    currency: str = Field(default="", max_length=12)
    details: str = Field(default="", max_length=500)
    review_plan: bool = False


class Market(BaseModel):
    role: str
    location: str
    country: str
    seniority: str
    work_mode: WorkMode
    currency: str


class Question(BaseModel):
    field: Literal["role", "location", "details"]
    prompt: str


class Exchange(BaseModel):
    question: str
    answer: str


class IntakeDecision(BaseModel):
    market: Market
    questions: list[Question] = Field(max_length=3)


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]


class TitleVariants(BaseModel):
    titles: list[Title] = Field(min_length=1, max_length=4)


class SearchPlan(TitleVariants):
    days: int = Field(ge=7, le=90)
    target: int = Field(ge=5, le=300)
    minimum: int = Field(ge=5, le=100)

    @model_validator(mode="after")
    def validate_limits(self):
        if self.minimum > self.target:
            raise ValueError("Minimum postings cannot exceed the search target.")
        return self


class Query(BaseModel):
    title: Title
    location: str = Field(max_length=100)
    country: str = Field(min_length=2, max_length=2)
    days: int = Field(ge=7, le=90)
    page: int = Field(ge=1, le=10)


class Posting(BaseModel):
    id: str
    title: str
    company: str = ""
    location: str = ""
    areas: list[str] = Field(default_factory=list)
    posted: date | None = None
    url: str = ""
    snippet: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str = ""
    salary_period: str = "unknown"
    salary_predicted: bool = False


class FetchResult(BaseModel):
    query: Query
    postings: list[Posting] = Field(default_factory=list)
    provider_count: int | None = None
    issue: str = ""
    attempts: int = 0
    cached: bool = False


class PostingSkills(BaseModel):
    posting_id: str
    skills: list[str] = Field(max_length=16)


class BatchSkills(BaseModel):
    postings: list[PostingSkills]


class BatchOutcome(BaseModel):
    index: int
    postings: list[PostingSkills]
    fallback: bool = False


class Count(BaseModel):
    name: str
    postings: int


class Insight(BaseModel):
    finding: str
    confidence: Literal["High", "Medium", "Low"]
    postings: int
    evidence_ids: list[str]


class SalaryBand(BaseModel):
    currency: str
    period: Literal["annual"] = "annual"
    low: int
    high: int
    median: int
    sample_size: int


class Recommendations(BaseModel):
    title: str
    salary_band: SalaryBand | None
    skills: list[str]


class Outlook(BaseModel):
    label: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class RunNotes(BaseModel):
    mode: Mode
    source: str
    as_of: date
    clarifications: list[Exchange]
    postings_analysed: int
    retries: int
    batches: int
    plan_review: str
    plan: SearchPlan
    assumptions: list[str]
    searches: list[dict]


class Metrics(BaseModel):
    employers: list[Count]
    employer_count: int
    skills: list[Count]
    recent: int
    dated: int
    disclosed: int
    pay_share: float
    salary_sample: int


class Brief(BaseModel):
    market: Market
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    outlook: Outlook
    run_notes: RunNotes
    metrics: Metrics
    evidence: list[dict]
