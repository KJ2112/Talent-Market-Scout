"""Regenerate both demonstration briefs through the checkpointed graph."""

import json

from scout.models import HiringRequest
from scout.service import ScoutService
from scout.settings import ROOT


def main():
    cases = [
        ("clear", HiringRequest(role="Data Analyst", location="Bangalore"), None),
        ("ambiguous", HiringRequest(role="Engineer", location="Texas"),
         {"role": "Software Engineer", "location": "Austin, Texas"}),
    ]
    service = ScoutService(":memory:")
    try:
        for name, request, answers in cases:
            result = service.start(request, "demo")
            if answers is not None:
                assert result["status"] == "paused"
                result = service.resume(result["thread_id"], result["pause_id"], answers=answers)
            assert result["status"] == "complete"
            folder = ROOT / "samples" / name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "brief.md").write_text(result["markdown"], encoding="utf-8")
            (folder / "brief.json").write_text(
                json.dumps(result["brief"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
            interaction = {"request": request.model_dump(),
                           "clarifications": result["brief"]["run_notes"]["clarifications"]}
            (folder / "interaction.json").write_text(
                json.dumps(interaction, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
    finally:
        service.close()


if __name__ == "__main__":
    main()
