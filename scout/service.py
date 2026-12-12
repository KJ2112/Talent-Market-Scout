import os
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4

import httpx
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from langgraph.store.sqlite import SqliteStore

from scout.graph import build_graph, initial_state
from scout.models import Brief, HiringRequest, Mode, SearchPlan
from scout.render import markdown
from scout.settings import ROOT, credentials


class RunConflict(ValueError):
    pass


class ScoutService:
    def __init__(self, db_path: str | Path | None = None):
        if db_path is None:
            db_path = Path(os.getenv("SCOUT_DB", ".scout/checkpoints.sqlite3"))
            if not db_path.is_absolute():
                db_path = ROOT / db_path
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(db_path, check_same_thread=False)
        self.checkpointer = SqliteSaver(self.connection)
        self.store = SqliteStore(self.connection)
        self.store.setup()
        self.connection.commit()
        self.client = None
        self.graphs = {"demo": build_graph("demo", self.checkpointer, store=self.store)}
        self.lock = Lock()

    def close(self):
        if self.client is not None:
            self.client.close()
        self.connection.close()

    def currency(self, profile: str, value: str | None = None) -> str:
        namespace = ("preferences", profile)
        with self.lock:
            if value is not None:
                self.store.put(namespace, "currency", {"code": value})
            saved = self.store.get(namespace, "currency")
            return saved.value["code"] if saved else ""

    def graph(self, mode: Mode):
        if mode not in self.graphs:
            openai, app_id, app_key = credentials()
            model = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), api_key=openai,
                               temperature=0, timeout=18, max_retries=0)
            self.client = httpx.Client(timeout=httpx.Timeout(8.0, connect=4.0))
            self.graphs[mode] = build_graph(mode, self.checkpointer, model=model, client=self.client,
                                            app_id=app_id, app_key=app_key, store=self.store)
        return self.graphs[mode]

    @staticmethod
    def config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": 40, "max_concurrency": 4}

    def response(self, thread_id: str, snapshot) -> dict:
        state = snapshot.values
        if not state:
            raise KeyError(thread_id)
        pauses = snapshot.interrupts
        output = {"thread_id": thread_id, "mode": state["mode"]}
        if pauses:
            pending = pauses[0]
            return {**output, "status": "paused", "pause_id": pending.id, "pause": pending.value}
        if "brief" in state:
            brief = Brief.model_validate(state["brief"])
            return {**output, "status": "complete", "brief": brief.model_dump(mode="json"),
                    "markdown": markdown(brief)}
        if state.get("unresolved"):
            return {**output, "status": "unresolved", "questions": state["questions"],
                    "clarifications": state.get("clarifications", [])}
        return {**output, "status": "failed", "message": "Run was interrupted by an execution error. Start a new run."}

    def start(self, request: HiringRequest, mode: Mode) -> dict:
        thread_id = uuid4().hex
        config = self.config(thread_id)
        with self.lock:
            graph = self.graph(mode)
            graph.invoke(initial_state(request, mode), config)
            return self.response(thread_id, graph.get_state(config))

    def status(self, thread_id: str) -> dict:
        with self.lock:
            return self.response(thread_id, self.graphs["demo"].get_state(self.config(thread_id)))

    def resume(self, thread_id: str, pause_id: str, *, answers=None, plan=None) -> dict:
        config = self.config(thread_id)
        with self.lock:
            snapshot = self.graphs["demo"].get_state(config)
            if not snapshot.values:
                raise KeyError(thread_id)
            pauses = snapshot.interrupts
            if not pauses or pauses[0].id != pause_id:
                raise RunConflict("This question is no longer pending. Reload the current run.")
            pending = pauses[0].value
            if pending["kind"] == "clarify":
                if answers is None or plan is not None:
                    raise RunConflict("Submit answers for this clarification.")
                resume = {"answers": answers}
            else:
                if answers is not None:
                    raise RunConflict("Approve the search plan or submit an edited plan.")
                resume = {"plan": SearchPlan.model_validate(plan).model_dump() if plan is not None else None}
            graph = self.graph(snapshot.values["mode"])
            graph.invoke(Command(resume=resume), config)
            return self.response(thread_id, graph.get_state(config))
