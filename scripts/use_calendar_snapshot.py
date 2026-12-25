"""Apply a validated club output from the public Beşiktaş snapshot branch."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from club_calendar.club import CLUBS, load_club
from club_calendar.models import TURKEY_TZ

FEED_SUFFIXES = ("all", "football", "basketball")
RETRY = 75


def feed_names(club: str) -> tuple[str, ...]:
    return tuple(f"{club}-{suffix}.ics" for suffix in FEED_SUFFIXES)


def output_names(club: str) -> tuple[str, ...]:
    return (*feed_names(club), "index.html", "stats.json", "last_check.txt")


def checksum(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def apply(snapshot: Path, docs: Path, club: str, now: datetime, *, scheduled: bool = False) -> int:
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != 1 or set(manifest["clubs"]) != set(CLUBS):
        raise ValueError("Merkezi takvim bildiriminin sürümü veya kulüp listesi geçersiz.")
    stamp = datetime.fromisoformat(manifest["generated_at"])
    if stamp.utcoffset() is None:
        raise ValueError("Merkezi çıktı zamanının saat dilimi yok.")
    stamp = stamp.astimezone(TURKEY_TZ)
    if scheduled:
        hour = 8 if now.hour >= 8 else 0
        earliest = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    else:
        earliest = now - timedelta(hours=24)
    if not earliest <= stamp <= now + timedelta(minutes=5):
        print(f"Bu çalışma için yeni merkezi çıktı henüz hazır değil: {stamp.isoformat()}")
        return RETRY

    entry = manifest["clubs"][club]
    feeds = feed_names(club)
    expected = output_names(club)
    if set(entry["previous"]) != set(feeds) or set(entry["output"]) != set(expected):
        raise ValueError(f"{club}: merkezi dosya listesi geçersiz.")

    # Accept the collection's exact baseline, or an output that was already applied.
    local = {name: checksum((docs / name).read_bytes()) for name in feeds}
    if local != entry["previous"] and local != {name: entry["output"][name] for name in feeds}:
        print(f"{club}: yayımlanmış akışlar değişmiş; yeni merkezi çıktı bekleniyor.")
        return RETRY

    payloads = {}
    for name in expected:
        path = snapshot / club / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{club}: merkezi çıktı eksik veya dosya değil: {name}")
        data = path.read_bytes()
        if checksum(data) != entry["output"][name]:
            raise ValueError(f"{club}: merkezi çıktı özeti uyuşmuyor: {name}")
        payloads[name] = data
    for name, data in payloads.items():
        (docs / name).write_bytes(data)
    print(f"{club}: {stamp.isoformat()} tarihli merkezi çıktı alındı.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("docs", type=Path)
    parser.add_argument("--scheduled", action="store_true")
    args = parser.parse_args()
    return apply(args.snapshot, args.docs, load_club().key, datetime.now(TURKEY_TZ), scheduled=args.scheduled)


if __name__ == "__main__":
    raise SystemExit(main())
