"""Build independent club calendars with one HTTP session, without publishing."""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from club_calendar.build import accept_shrink, run
from club_calendar.club import CLUBS
from club_calendar.http import SharedFetchSession, new_session
from club_calendar.models import TURKEY_TZ
from scripts.use_calendar_snapshot import checksum, feed_names, output_names
from scripts.validate_calendars import FEED_KINDS, find_feeds, is_future, parse, validate


def compare_feeds(previous: Path, candidate: Path, now: datetime) -> dict[str, dict[str, int]]:
    old_paths, new_paths = find_feeds(previous), find_feeds(candidate)
    comparisons = {}
    for kind in FEED_KINDS:
        before = {event.uid: event for event in parse(old_paths[kind].read_bytes(), old_paths[kind].name)}
        after = {event.uid: event for event in parse(new_paths[kind].read_bytes(), new_paths[kind].name)}
        shared = before.keys() & after.keys()
        removed = before.keys() - after.keys()
        comparisons[kind] = {
            "before": len(before),
            "after": len(after),
            "added": len(after.keys() - before.keys()),
            "removed": len(removed),
            "removed_upcoming": sum(is_future(before[uid], now) and not before[uid].cancelled for uid in removed),
            "rescheduled": sum(before[uid].dtstart != after[uid].dtstart for uid in shared),
            "cancellation_changes": sum(before[uid].cancelled != after[uid].cancelled for uid in shared),
        }
    return comparisons


def collect(reference: Path, output: Path, *, recent: bool) -> int:
    now = datetime.now(TURKEY_TZ)
    problems = []
    clubs = {}
    output.mkdir(parents=True, exist_ok=False)
    with new_session(share_responses=True) as session:
        for key, club in CLUBS.items():
            before = reference / key / "docs"
            candidate = output / key
            old_problems = validate(before, now=now, require_icalendar=True)
            if old_problems:
                problems.extend(f"{key}: published feed: {problem}" for problem in old_problems)
                continue
            shutil.copytree(before, candidate)
            if run(candidate, club, session=session, now=now, recent=recent):
                problems.append(f"{key}: calendar generation failed")
                continue
            validation = validate(candidate, before, now=now, require_icalendar=True)
            if validation:
                problems.extend(f"{key}: {problem}" for problem in validation)
                continue
            comparison = compare_feeds(before, candidate, now)
            clubs[key] = comparison
            if not accept_shrink() and any(feed["removed_upcoming"] for feed in comparison.values()):
                problems.append(f"{key}: at least one upcoming event disappeared from the candidate")
        if not isinstance(session, SharedFetchSession):
            raise RuntimeError("Group collection requires a shared HTTP session")
        report = {
            "generated_at": now.isoformat(timespec="seconds"),
            "scope": "recent" if recent else "full",
            "requests": session.requests_made,
            "reused_responses": session.cache_hits,
            "clubs": clubs,
            "problems": problems,
        }
    summary = json.dumps(report, ensure_ascii=False, indent=2)
    (output / "comparison.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)
    if problems:
        return 1
    prepare_snapshot(reference, output, report["generated_at"])
    return 0


def prepare_snapshot(reference: Path, output: Path, generated_at: str) -> None:
    snapshot = output / "snapshot"
    clubs = {}
    for key in CLUBS:
        destination = snapshot / key
        destination.mkdir(parents=True)
        previous = reference / key / "docs"
        source = output / key
        files = {}
        for name in output_names(key):
            data = (source / name).read_bytes()
            files[name] = checksum(data)
            (destination / name).write_bytes(data)
        clubs[key] = {
            "previous": {name: checksum((previous / name).read_bytes()) for name in feed_names(key)},
            "output": files,
        }
    manifest = {"schema": 1, "generated_at": generated_at, "clubs": clubs}
    (snapshot / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Directory containing the three repository checkouts")
    parser.add_argument("output", type=Path, help="New directory to hold the candidates and comparison")
    parser.add_argument("--scope", choices=("full", "recent"), default="recent")
    args = parser.parse_args()
    return collect(args.reference, args.output, recent=args.scope == "recent")


if __name__ == "__main__":
    raise SystemExit(main())
