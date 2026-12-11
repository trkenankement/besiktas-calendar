"""Yayımlanmış takvimdeki maçları geri okur (kaynak geçici olarak okunamazsa maç kaybolmasın diye)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from pathlib import Path

from . import ics
from .club import Club
from .models import SOURCE_LABELS, SPORT_LABELS, TURKEY_TZ, Match

_UID = re.compile(r"[0-9a-f]{24}")
_MAC_ID = re.compile(r"[?&]macId=([0-9]+)", re.IGNORECASE)
_SPORTS = {label: sport for sport, label in SPORT_LABELS.items()}
_SOURCES = {label: source for source, label in SOURCE_LABELS.items()}


def season_start(today: date) -> date:
    """Futbol ve basketbol sezonları temmuzda başlar."""
    return date(today.year if today.month >= 7 else today.year - 1, 7, 1)


def in_season(match: Match, today: date) -> bool:
    start = season_start(today)
    return start <= match.day < date(start.year + 1, 7, 1)


def _unescape(value: str) -> str:
    return re.sub(r"\\([,;\\nN])", lambda m: "\n" if m[1] in "nN" else m[1], value)


def _categories(value: str) -> list[str]:
    return [_unescape(part) for part in re.split(r"(?<!\\),", value)]


def _start(event: list[str]) -> date | datetime | None:
    timestamp = ics._property(event, "DTSTART")
    if timestamp:
        return datetime.strptime(timestamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).astimezone(TURKEY_TZ)
    day = ics._property(event, "DTSTART;VALUE=DATE")
    return datetime.strptime(day, "%Y%m%d").date() if day else None


def _to_match(uid: str, event: list[str], club: Club) -> Match | None:
    digest, _, domain = uid.partition("@")
    categories = _categories(ics._property(event, "CATEGORIES") or "")
    description = _unescape(ics._property(event, "DESCRIPTION") or "").split("\n")
    teams = ics.summary_teams(_unescape(ics._property(event, "SUMMARY") or ""))
    home, away = teams or ("", "")
    sep = teams is not None
    start = _start(event)
    if (
        domain != club.uid_domain or not _UID.fullmatch(digest) or len(categories) != 3 or not sep
        or start is None or categories[1] not in _SPORTS
    ):
        return None
    sport_label, competition = categories[1], categories[2]
    heading = description[0]
    prefix = f"{sport_label} · {competition}"
    if heading != prefix and not heading.startswith(prefix + " · "):
        return None
    details = dict(line.split(": ", 1) for line in description[1:] if ": " in line)
    label, _, url = details.get("Kaynak", "").partition(" — ")
    source = _SOURCES.get(label)
    if source is None:
        return None
    mac_id = _MAC_ID.search(url) if source == "tff" else None
    return Match(
        source=source,
        source_id=mac_id[1] if mac_id else digest,
        sport=_SPORTS[sport_label],
        competition=competition,
        round_label=heading[len(prefix) + 3:] if heading != prefix else "",
        start=start,
        home=home,
        away=away,
        venue=_unescape(ics._property(event, "LOCATION") or ""),
        result=details.get("Sonuç", ""),
        info_url=url,
        broadcast=details.get("Yayın", ""),
        calendar_uid=digest,
    )


def read_published(text: str, club: Club) -> list[Match]:
    """Bu üreticinin yazdığı takvimdeki maçlar; tanınmayan etkinlikler atlanır, bozuk dosya ValueError verir."""
    matches = (_to_match(uid, event, club) for uid, event in ics._previous_events(text).items())
    return [match for match in matches if match is not None]


def read_published_file(path: Path, club: Club) -> list[Match]:
    return read_published(path.read_text(encoding="utf-8"), club) if path.exists() else []
