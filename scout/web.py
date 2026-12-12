from contextlib import asynccontextmanager
import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from scout.render import markdown
from scout.models import Brief, HiringRequest, Mode, SearchPlan
from scout.service import RunConflict, ScoutService
from scout.settings import ConfigurationError, ROOT, credentials, default_mode, provider, call_limit

STATIC = ROOT / "scout" / "static"
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.scout = ScoutService()
    try:
        yield
    finally:
        app.state.scout.close()


app = FastAPI(title="Talent Market Scout", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class StartRun(BaseModel):
    request: HiringRequest
    mode: Mode | None = None


class ResumeRun(BaseModel):
    pause_id: str = Field(min_length=1, max_length=120)
    answers: dict[str, Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=3)
    plan: SearchPlan | None = None


def execute(action, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Run not found.") from error
    except ConfigurationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValidationError as error:
        raise HTTPException(status_code=422, detail="Check the search plan values and try again.") from error
    except Exception as error:
        log.error("Scout graph failed (%s)", type(error).__name__)
        raise HTTPException(status_code=500, detail="The run could not complete. Check the server log.") from error


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def configuration():
    try:
        credentials()
    except ConfigurationError:
        return {"live_enabled": False, "mode": "demo"}
    return {"live_enabled": True, "mode": default_mode(), "max_calls": call_limit(),
            "provider": "Gemini" if provider() == "gemini" else "OpenAI"}


@app.post("/api/runs")
def start(payload: StartRun):
    return execute(app.state.scout.start, payload.request, payload.mode or default_mode())


@app.get("/api/runs/{thread_id}")
def status(thread_id: str):
    return execute(app.state.scout.status, thread_id)


@app.post("/api/runs/{thread_id}/resume")
def resume(thread_id: str, payload: ResumeRun):
    return execute(
        app.state.scout.resume, thread_id, payload.pause_id, answers=payload.answers,
        plan=payload.plan.model_dump() if payload.plan else None,
    )


class CurrencyPreference(BaseModel):
    currency: str = Field(pattern=r"^([A-Z]{3})?$")


@app.get("/api/preferences/{profile}")
def get_preferences(profile: UUID):
    return {"currency": app.state.scout.currency(profile.hex)}


@app.put("/api/preferences/{profile}")
def save_preferences(profile: UUID, preference: CurrencyPreference):
    return {"currency": app.state.scout.currency(profile.hex, preference.currency)}


@app.get("/api/example")
def example(case: Literal["clear", "ambiguous"] = "clear"):
    source = ROOT / "samples" / case / "brief.json"
    brief = Brief.model_validate_json(source.read_text(encoding="utf-8"))
    return {"status": "complete", "mode": brief.run_notes.mode, "snapshot": True, "brief": brief.model_dump(mode="json"),
            "markdown": markdown(brief)}
