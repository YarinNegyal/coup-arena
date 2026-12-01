"""Publish locally generated tournament results to the static Coup Arena site.

Use after the organiser runs `python main.py tournament --games 1000`:
    python publish_results.py --label "Season 1 Championship"
Then re-upload the updated `website` folder to your static host.

This publishes public standings and public event logs ONLY; never bot source code
or player hands/deck contents.
"""
import argparse
import json
from pathlib import Path
import shutil


def publish(source: Path, website: Path, label: str) -> dict:
    report = json.loads(source.read_text(encoding="utf-8"))
    if report.get("format") != "coup-arena-tournament-v1":
        raise ValueError("Expected a Coup Arena tournament-v1 JSON report")
    website.mkdir(parents=True, exist_ok=True)
    (website / "results").mkdir(exist_ok=True)
    (website / "replays").mkdir(exist_ok=True)
    copied = []
    source_root = source.parent.parent
    for i, item in enumerate(report.get("highlights", []), 1):
        replay_file = source_root / item["file"]
        if not replay_file.is_file():
            raise FileNotFoundError(f"Missing highlight replay: {replay_file}")
        replay = json.loads(replay_file.read_text(encoding="utf-8"))
        if replay.get("format") != "coup-arena-replay-v1":
            raise ValueError("Unexpected replay version")
        filename = f"published_highlight_{i:02}.json"
        shutil.copyfile(replay_file, website / "replays" / filename)
        copied.append({**item, "file": "replays/" + filename})
    report["highlights"] = copied
    report["label"] = label
    (website / "results" / "public_tournament.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Publish Coup Arena results to the shareable website")
    parser.add_argument("--results", default="results/latest_tournament.json")
    parser.add_argument("--website", default="website")
    parser.add_argument("--label", default="Friends Tournament")
    args = parser.parse_args()
    report = publish(Path(args.results), Path(args.website), args.label)
    print(f"Published '{report['label']}' — {report['games']} matches, "
          f"{len(report['standings'])} bots, {len(report['highlights'])} public replays")
    print("Next: redeploy the updated WEBSITE folder to your static hosting provider.")


if __name__ == "__main__":
    main()
