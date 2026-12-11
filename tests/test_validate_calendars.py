"""scripts/validate_calendars.py: yayından önceki ICS denetimi."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from helpers import BESIKTAS

from club_calendar.feeds import feeds_for
from club_calendar.ics import render_calendar
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("validate_calendars", ROOT / "scripts" / "validate_calendars.py")
validator = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = validator  # dataclass'lar modülü sys.modules'ta arar
_spec.loader.exec_module(validator)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
CRLF = "\r\n"


def event(uid: str, start: str = "DTSTART:20261224T170000Z", *extra: str) -> list[str]:
    return ["BEGIN:VEVENT", f"UID:{uid}", "DTSTAMP:20261211T000000Z", start, *extra, "SUMMARY:A - B", "END:VEVENT"]


def calendar(*events: list[str]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//TR"]
    for lines_of_event in events:
        lines += lines_of_event
    return CRLF.join([*lines, "END:VCALENDAR"]) + CRLF


def write_feeds(directory: Path, football: list[list[str]], basketball: list[list[str]], combined=None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "kulup-football.ics").write_bytes(calendar(*football).encode())
    (directory / "kulup-basketball.ics").write_bytes(calendar(*basketball).encode())
    (directory / "kulup-all.ics").write_bytes(calendar(*(combined if combined is not None else football + basketball)).encode())
    return directory


def future(prefix: str, count: int) -> list[list[str]]:
    return [event(f"{prefix}{i}", f"DTSTART:202612{20 + i % 9:02d}T170000Z") for i in range(count)]


# --- Geçerli akışlar ------------------------------------------------------------------------------


def test_feeds_rendered_by_the_project_pass(tmp_path):
    def match(i: int, sport: str, start) -> Match:
        return Match(source="tff", source_id=str(i), sport=sport, competition="Lig " + "uzun " * 20, round_label="1. Hafta",
                     start=start, home="Beşiktaş", away=f"Rakip {i} " + "Ş" * 40, venue="Stadyum")

    matches = [
        match(1, FOOTBALL, datetime(2026, 12, 24, 20, 0, tzinfo=TURKEY_TZ)),
        match(2, FOOTBALL, date(2026, 12, 28)),
        match(3, BASKETBALL, datetime(2026, 12, 25, 19, 0, tzinfo=TURKEY_TZ)),
    ]
    for feed in feeds_for(BESIKTAS):
        text = render_calendar(feed.select(matches), feed.calendar_name, feed.description, BESIKTAS, stamp=NOW)
        (tmp_path / feed.filename).write_bytes(text.encode("utf-8"))

    assert validator.validate(tmp_path, now=NOW) == []
    assert validator.future_count(validator.parse((tmp_path / "besiktas-all.ics").read_bytes()), NOW) == 3


def test_the_published_feeds_in_docs_pass():
    assert validator.validate(ROOT / "docs", now=NOW) == []


def test_main_reports_success_and_failure(tmp_path, capsys):
    write_feeds(tmp_path / "ok", future("f", 2), future("b", 2))
    assert validator.main([str(tmp_path / "ok")]) == 0
    write_feeds(tmp_path / "bad", future("f", 2), future("b", 2), combined=future("f", 2))
    assert validator.main([str(tmp_path / "bad")]) == 1
    assert "::error::" in capsys.readouterr().out


# --- Yapısal denetimler ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda t: t.replace(CRLF, "\n"), "CRLF"),
        (lambda t: t.replace("SUMMARY:A - B", "SUMMARY:" + "x" * 80, 1), "75 oktet"),
        (lambda t: t.replace("SUMMARY:A - B", "SUMMARY:" + "ş" * 34, 1), "75 oktet"),  # 76 oktet ama 42 karakter
        (lambda t: t.replace("BEGIN:VCALENDAR" + CRLF, "", 1), "VCALENDAR"),
        (lambda t: t + "BEGIN:VCALENDAR" + CRLF + "END:VCALENDAR" + CRLF, "VCALENDAR"),
        (lambda t: t.replace("UID:f1" + CRLF, "UID:f0" + CRLF), "iki kez"),
        (lambda t: t.replace("UID:f1" + CRLF, ""), "UID"),
        (lambda t: t.replace("DTSTART:20261221T170000Z" + CRLF, ""), "DTSTART"),
        (lambda t: t.replace("DTSTART:20261221T170000Z", "DTSTART:2026-12-21"), "DTSTART"),
        (lambda t: t.replace("END:VEVENT" + CRLF, "", 1), "VEVENT"),
    ],
)
def test_structural_problems_are_reported(tmp_path, mutate, message):
    directory = write_feeds(tmp_path, future("f", 3), future("b", 2))
    path = directory / "kulup-football.ics"
    path.write_bytes(mutate(path.read_bytes().decode()).encode())

    problems = validator.validate(directory, now=NOW)

    assert len(problems) == 1 and "kulup-football.ics" in problems[0] and message in problems[0], problems


def test_folded_lines_are_unfolded_before_reading_properties():
    lines = ["BEGIN:VCALENDAR", "BEGIN:VEVENT", "UID:a", " bc", "DTSTART;VALUE=DATE:2026", " 1224", "END:VEVENT", "END:VCALENDAR"]
    (parsed,) = validator.parse((CRLF.join(lines) + CRLF).encode())
    assert (parsed.uid, parsed.start) == ("abc", date(2026, 12, 24))


def test_all_feed_must_be_exactly_football_plus_basketball(tmp_path):
    football, basketball = future("f", 3), future("b", 2)
    assert validator.validate(write_feeds(tmp_path / "a", football, basketball, combined=football), now=NOW)
    extra = football + basketball + [event("x")]
    assert validator.validate(write_feeds(tmp_path / "b", football, basketball, combined=extra), now=NOW)
    moved = football[:-1] + [event("f2", "DTSTART:20261231T170000Z")] + basketball
    assert validator.validate(write_feeds(tmp_path / "c", football, basketball, combined=moved), now=NOW)


def test_missing_or_unexpected_feed_files_are_reported(tmp_path):
    directory = write_feeds(tmp_path, future("f", 1), future("b", 1))
    (directory / "kulup-basketball.ics").unlink()
    assert "eksik" in validator.validate(directory, now=NOW)[0]
    write_feeds(tmp_path, future("f", 1), future("b", 1))
    (directory / "baska-all.ics").write_text("x", encoding="utf-8")
    assert validator.validate(directory, now=NOW)


# --- Önceki sürümle karşılaştırma -----------------------------------------------------------------


def test_a_drop_of_more_than_half_of_future_matches_fails(tmp_path):
    previous = write_feeds(tmp_path / "prev", future("f", 10), future("b", 4))
    current = write_feeds(tmp_path / "cur", future("f", 4), future("b", 4))

    problems = validator.validate(current, previous, now=NOW)

    assert any("kulup-football.ics" in p and "10 → 4" in p for p in problems), problems
    assert any("kulup-all.ics" in p for p in problems) is False  # 14 → 8: yarıdan fazla değil


def test_half_or_less_of_a_drop_and_played_matches_are_fine(tmp_path):
    past = [event(f"p{i}", "DTSTART:20261101T170000Z") for i in range(10)]
    previous = write_feeds(tmp_path / "prev", future("f", 6) + past, future("b", 4))
    current = write_feeds(tmp_path / "cur", future("f", 3), future("b", 4))  # geçmiş maçlar sayılmaz
    assert validator.validate(current, previous, now=NOW) == []


def test_small_previous_counts_and_missing_previous_files_skip_the_drop_check(tmp_path):
    previous = write_feeds(tmp_path / "prev", future("f", 2), future("b", 1))
    current = write_feeds(tmp_path / "cur", [], [])
    assert validator.validate(current, previous, now=NOW) == []
    assert validator.validate(current, tmp_path / "yok", now=NOW) == []


def test_cancelled_and_all_day_events_are_counted_correctly():
    events = validator.parse(calendar(
        event("a", "DTSTART;VALUE=DATE:20261211"),  # bugün (Türkiye günü): sayılır
        event("b", "DTSTART;VALUE=DATE:20261210"),
        event("c", "DTSTART:20261224T170000Z", "STATUS:CANCELLED"),
        event("d", "DTSTART;TZID=Europe/Istanbul:20261211T160000"),  # 13:00 UTC: sayılır
    ).encode())
    assert validator.future_count(events, NOW) == 2
    assert validator.future_count(events, NOW + timedelta(days=1)) == 0


# --- icalendar ------------------------------------------------------------------------------------


def test_missing_icalendar_fails_only_when_required(tmp_path, monkeypatch):
    directory = write_feeds(tmp_path, future("f", 1), future("b", 1))
    monkeypatch.setitem(sys.modules, "icalendar", None)  # import icalendar -> ImportError
    assert validator.validate(directory, now=NOW) == []
    assert validator.validate(directory, now=NOW, require_icalendar=True) == ["icalendar kurulu değil (--require-icalendar)"]


def test_icalendar_agrees_with_the_structural_parse(tmp_path):
    pytest.importorskip("icalendar")
    directory = write_feeds(tmp_path, future("f", 3), future("b", 2))
    assert validator.validate(directory, now=NOW, require_icalendar=True) == []
    assert validator.validate(ROOT / "docs", now=NOW, require_icalendar=True) == []
