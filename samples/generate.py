"""Generate two complete briefs. Offline checks never overwrite the published runs."""

import argparse
import json
from pathlib import Path

from scout.models import Brief, HiringRequest
from scout.render import markdown
from scout.service import ScoutService
from scout.settings import ROOT, credentials


CASES = {
    "clear": (HiringRequest(role="Data Analyst", location="Bangalore"), None),
    "ambiguous": (HiringRequest(role="Engineer", location="Texas"),
                  {"role": "Software Engineer", "location": "Austin, Texas"}),
}


def export(results: dict, destination: Path, mode: str):
    files = {}
    for name, (request, answers) in CASES.items():
        result = results[name]
        if result["status"] != "complete":
            raise ValueError(f"{name}: search did not complete.")
        brief = Brief.model_validate(result["brief"])
        notes = brief.run_notes
        if notes.mode != mode or not brief.evidence or bool(notes.clarifications) != bool(answers):
            raise ValueError(f"{name}: missing evidence or unexpected clarification path.")
        if any(q["issue"] for q in notes.searches):
            raise ValueError(f"{name}: job search failed. Check the provider and retry.")
        if mode == "live" and any("did not provide valid search calls" in a for a in notes.assumptions):
            raise ValueError(f"{name}: no valid model tool call. Check the configured model.")
        interaction = {"request": request.model_dump(), "clarifications": notes.model_dump()["clarifications"]}
        folder = destination / name
        files[folder / "brief.md"] = markdown(brief)
        files[folder / "brief.json"] = brief.model_dump_json(indent=2) + "\n"
        files[folder / "interaction.json"] = json.dumps(interaction, ensure_ascii=False, indent=2) + "\n"
    if mode == "live" and any(key in data for data in files.values() for key in credentials()):
        raise ValueError("A credential appeared in the output. No files written.")
    for path, data in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["demo", "live"], default="demo")
    mode = parser.parse_args().mode
    destination = ROOT / "samples" if mode == "live" else ROOT / ".scout" / "demo-samples"
    service = ScoutService(":memory:")
    results = {}
    try:
        for name, (request, answers) in CASES.items():
            result = service.start(request, mode)
            if answers and result["status"] == "paused":
                result = service.resume(result["thread_id"], result["pause_id"], answers=answers)
            results[name] = result
        export(results, destination, mode)
        print(f"Saved {mode} samples to {destination}")
    finally:
        service.close()


if __name__ == "__main__":
    main()
