import argparse
from pathlib import Path

from scout.models import HiringRequest
from scout.service import ScoutService
from scout.settings import ConfigurationError, default_mode


def main():
    parser = argparse.ArgumentParser(description="Generate a Talent Market Scout brief.")
    parser.add_argument("role")
    parser.add_argument("location")
    parser.add_argument("--seniority", default="")
    parser.add_argument("--work-mode", choices=["any", "remote", "hybrid", "on-site"], default="any")
    parser.add_argument("--currency", default="")
    parser.add_argument("--details", default="")
    parser.add_argument("--review-plan", action="store_true")
    parser.add_argument("--mode", choices=["demo", "live"], default=default_mode())
    parser.add_argument("--out", type=Path, help="Folder for brief.json and brief.md")
    args = parser.parse_args()
    request = HiringRequest(role=args.role, location=args.location, seniority=args.seniority,
                            work_mode=args.work_mode, currency=args.currency,
                            details=args.details, review_plan=args.review_plan)
    service = ScoutService()
    try:
        result = service.start(request, args.mode)
        while result["status"] == "paused":
            pause = result["pause"]
            print(f"Paused on thread {result['thread_id']}")
            if pause["kind"] == "clarify":
                answers = {q["field"]: input(q["prompt"] + "\n> ") for q in pause["questions"]}
                result = service.resume(result["thread_id"], result["pause_id"], answers=answers)
            else:
                plan = pause["plan"]
                print(f"Planned titles: {', '.join(plan['titles'])}. Lookback: {plan['days']} days. "
                      f"Target: {plan['target']} postings.")
                edit = input("Press Enter to approve, or enter replacement titles separated by commas.\n> ").strip()
                if edit:
                    plan["titles"] = [title.strip() for title in edit.split(",") if title.strip()]
                result = service.resume(result["thread_id"], result["pause_id"], plan=plan if edit else None)
        if result["status"] != "complete":
            parser.exit(2, "The role or location is still unclear. Restart with a specific hiring request.\n")
        print(result["markdown"], end="")
        if args.out:
            from scout.models import Brief
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "brief.json").write_text(
                Brief.model_validate(result["brief"]).model_dump_json(indent=2) + "\n", encoding="utf-8")
            (args.out / "brief.md").write_text(result["markdown"], encoding="utf-8")
    except (EOFError, ConfigurationError, ValueError) as error:
        parser.exit(2, f"{error or 'Input closed.'}\n")
    finally:
        service.close()


if __name__ == "__main__":
    main()
