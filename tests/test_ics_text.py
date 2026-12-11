"""ICS metin kaçışı ve önceki dosyanın okunması (icalendar gerektirmeyen regresyon testleri)."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from helpers import BESIKTAS

from club_calendar import ics
from club_calendar.models import FOOTBALL, TURKEY_TZ, Match

FIRST = datetime(2026, 9, 1, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)


def sample(**changes) -> Match:
    match = Match(
        source="tff", source_id="1", sport=FOOTBALL, competition="Trendyol Süper Lig", round_label="1. Hafta",
        start=datetime(2026, 10, 1, 20, 0, tzinfo=TURKEY_TZ), home="Beşiktaş", away="Rakip",
    )
    return replace(match, **changes)


@pytest.mark.parametrize("separator", ["\x85", " ", " "])
def test_unicode_line_separators_never_reach_the_file(separator):
    escaped = ics.escape_text(f"Stadyum{separator}Şehir")
    assert escaped == "Stadyum\\nŞehir"
    text = ics.render_calendar([sample(venue=f"Stadyum{separator}Şehir")], "T", "A", BESIKTAS, stamp=FIRST)
    assert separator not in text
    assert text.splitlines() == text.split("\r\n")[:-1]


def test_unchanged_events_keep_their_revision_across_runs():
    matches = [sample(venue="Stadyum Şehir", away="Rakip\x85Takım")]
    first = ics.render_calendar(matches, "T", "A", BESIKTAS, stamp=FIRST)
    second = ics.render_calendar(matches, "T", "A", BESIKTAS, stamp=LATER, previous=first)
    assert second == first
    assert "SEQUENCE:0" in first
    # Dosya CRLF'yi koruyarak ya da evrensel satır sonlarıyla (LF) okunduğunda aynı sonuç çıkar.
    assert ics.render_calendar(matches, "T", "A", BESIKTAS, stamp=LATER, previous=first.replace("\r\n", "\n")) == first


def test_a_previous_file_with_raw_separators_is_read_by_crlf_only():
    """Eski sürümlerin ham U+2028 yazdığı dosyalar etkinlikleri bölmeden okunur."""
    old = ics.render_calendar([sample()], "T", "A", BESIKTAS, stamp=FIRST)
    poisoned = old.replace("LOCATION:", "LOCATION:x y") if "LOCATION:" in old else old.replace(
        "SUMMARY:", "SUMMARY:x y"
    )
    events = ics._previous_events(poisoned)
    (event,) = events.values()
    assert any(" " in line for line in event)


def _event_blocks(text: str) -> dict[str, str]:
    blocks = {}
    for chunk in text.split("BEGIN:VEVENT\r\n")[1:]:
        body = chunk.split("END:VEVENT\r\n")[0]
        uid = next(line for line in body.split("\r\n") if line.startswith("UID:"))
        blocks[uid] = body
    return blocks


def test_all_and_sport_feeds_publish_the_same_revision_for_an_event(tmp_path):
    from club_calendar import build
    from club_calendar.feeds import feeds_for

    all_feed, football_feed, _ = (tmp_path / feed.filename for feed in feeds_for(BESIKTAS))
    match = sample()
    build.write_outputs(tmp_path, [match], FIRST, BESIKTAS)
    # Eski sürümlerde akışlar ayrı ayrı hesaplandığı için branş akışı -all'dan ileri gitmiş olabilir.
    drifted = football_feed.read_bytes().replace(b"SEQUENCE:0", b"SEQUENCE:3")
    football_feed.write_bytes(drifted)

    build.write_outputs(tmp_path, [replace(match, result="2-1")], LATER, BESIKTAS)

    all_events = _event_blocks(all_feed.read_bytes().decode("utf-8"))
    football_events = _event_blocks(football_feed.read_bytes().decode("utf-8"))
    assert all_events == football_events
    (event,) = all_events.values()
    assert "SEQUENCE:4" in event  # hiçbir akışta geri gitmez
    assert "DTSTAMP:20260902T090000Z" in event and "LAST-MODIFIED:20260902T090000Z" in event

    # Değişiklik yoksa ikinci çalışma hiçbir akışı değiştirmez.
    snapshot = {p.name: p.read_bytes() for p in tmp_path.glob("*.ics")}
    build.write_outputs(tmp_path, [replace(match, result="2-1")], LATER.replace(hour=12), BESIKTAS)
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.ics")} == snapshot
