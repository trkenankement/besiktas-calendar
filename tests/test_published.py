"""Yayımlanmış takvimden maçların geri okunması ve kupa turlarının korunması (icalendar gerektirmez)."""

from dataclasses import replace
from datetime import UTC, date, datetime

from helpers import BESIKTAS, FakeSession, fixture_text

from club_calendar import ics
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match
from club_calendar.providers import tff
from club_calendar.published import read_published

STAMP = datetime(2026, 9, 1, tzinfo=UTC)
TODAY = date(2026, 10, 1)


def first_round() -> Match:
    return Match(
        source="tff", source_id="888001", sport=FOOTBALL, competition=tff.CUP_NAME, round_label="1. Tur",
        start=datetime(2026, 9, 16, 19, 0, tzinfo=TURKEY_TZ), home="Örnek Spor", away="Beşiktaş", result="0-3",
        venue="Örnek Stadyumu, Ankara", info_url=f"{tff.BASE_URL}?pageId=29&macId=888001",
    )


def test_published_events_are_read_back_unchanged():
    matches = [
        first_round(),
        Match(source="tbf", source_id="42", sport=BASKETBALL, competition="Cumhurbaşkanlığı Kupası", round_label="",
              start=date(2026, 9, 22), home="Fenerbahçe", away="Beşiktaş", broadcast="beIN, S Sport",
              venue="Sinan Erdem Spor Salonu, İstanbul"),
    ]
    text = ics.render_calendar(matches, "T", "A", BESIKTAS, stamp=STAMP)
    read = read_published(text, BESIKTAS)
    assert {m.uid for m in read} == {m.uid for m in matches}
    by_uid = {m.uid: m for m in read}
    for match in matches:
        back = by_uid[match.uid]
        assert ics._event_content(ics.event_lines(back, "X", BESIKTAS)) == ics._event_content(
            ics.event_lines(match, "X", BESIKTAS)
        )
    assert by_uid[matches[0].uid].source_id == "888001"  # TFF maç kimliği bağlantıdan geri alınır


def test_events_of_another_club_are_ignored():
    from club_calendar.club import get_club

    text = ics.render_calendar([first_round()], "T", "A", get_club("galatasaray"), stamp=STAMP)
    assert read_published(text, BESIKTAS) == []


def cup_session():
    def route(url, params):
        if params.get("pageId") == 29:
            return fixture_text("tff_match_page.html")
        return fixture_text("tff_cup_with_besiktas.html")  # sayfa yalnızca 2. turu gösteriyor

    return FakeSession(route)


def test_cup_keeps_earlier_rounds_once_the_page_shows_the_next_round():
    published = read_published(ics.render_calendar([first_round()], "T", "A", BESIKTAS, stamp=STAMP), BESIKTAS)
    matches = tff.fetch_cup(cup_session(), TODAY, BESIKTAS, previous=published)
    assert [m.round_label for m in matches] == ["1. Tur", "2. Tur"]
    assert matches[0].uid == first_round().uid and matches[0].result == "0-3"


def test_fresh_cup_data_wins_over_the_published_copy():
    (current,) = tff.fetch_cup(cup_session(), TODAY, BESIKTAS)
    stale = replace(current, start=date(2026, 10, 6), venue="")
    published = read_published(ics.render_calendar([stale], "T", "A", BESIKTAS, stamp=STAMP), BESIKTAS)
    (match,) = tff.fetch_cup(cup_session(), TODAY, BESIKTAS, previous=published)
    assert match.start == current.start and match.venue == current.venue


def test_cup_matches_of_an_earlier_season_or_other_competitions_are_not_carried():
    old_season = replace(first_round(), source_id="1", start=datetime(2026, 2, 1, 19, 0, tzinfo=TURKEY_TZ))
    league = replace(first_round(), source_id="2", competition="Trendyol Süper Lig")
    matches = tff.fetch_cup(cup_session(), TODAY, BESIKTAS, previous=[old_season, league])
    assert [m.round_label for m in matches] == ["2. Tur"]


def _league(sport, count, source):
    return [
        Match(source=source, source_id=f"{sport}-{i}", sport=sport, competition="Test Ligi", round_label="",
              start=datetime(2026, 10, 1 + i, 20, 0, tzinfo=TURKEY_TZ), home="Beşiktaş", away=f"Rakip {i}")
        for i in range(6)
    ]


def test_default_cup_source_receives_the_published_calendar(tmp_path, monkeypatch):
    from club_calendar import build
    from club_calendar.providers import Provider

    football, basketball = _league(FOOTBALL, 6, "tff"), _league(BASKETBALL, 6, "tbf")
    sources = (
        Provider("tff-super-lig", "lig", lambda s, t, c: football),
        Provider("tff-kupa", "kupa", lambda s, t, c: [], required=False),
        Provider("tbf-bsl", "bsl", lambda s, t, c: basketball),
    )
    monkeypatch.setattr(build, "providers_for", lambda club: sources)
    now = datetime(2026, 10, 1, 12, 0, tzinfo=TURKEY_TZ)
    monkeypatch.setattr(build.tff, "fetch_cup", lambda s, t, c, *, previous=(): [first_round()])
    assert build.run(tmp_path, BESIKTAS, session=object(), now=now) == 0

    received = []
    monkeypatch.setattr(build.tff, "fetch_cup", lambda s, t, c, *, previous=(): received.extend(previous) or [])
    assert build.run(tmp_path, BESIKTAS, session=object(), now=now) == 0
    assert first_round().uid in {m.uid for m in received}
