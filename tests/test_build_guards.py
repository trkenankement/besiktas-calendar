"""Önceki takvime karşı korumalar: maçlar sessizce kaybolmaz (icalendar gerektirmez)."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from helpers import BESIKTAS

from club_calendar import build
from club_calendar.http import SourceError
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match
from club_calendar.providers import Provider

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=TURKEY_TZ)
CUP = "Ziraat Türkiye Kupası"


def matches(sport, count, *, source, competition="Test Ligi", days=1, prefix=""):
    return [
        Match(source=source, source_id=f"{prefix}{sport}-{i}", sport=sport, competition=competition, round_label="",
              start=NOW + timedelta(days=days + 7 * i), home="Beşiktaş", away=f"Rakip {i}")
        for i in range(count)
    ]


def source(id_, result=(), *, error=None, required=True, owns=None):
    def fetch(session, today, club):
        if error is not None:
            raise error
        return list(result)

    return Provider(id_, id_, fetch, required=required, owns=owns)


LEAGUES = [
    source("futbol", matches(FOOTBALL, 6, source="tff")),
    source("basketbol", matches(BASKETBALL, 6, source="tbf")),
]
EUROPE = matches(FOOTBALL, 4, source="uefa", competition="UEFA Avrupa Ligi", prefix="u")


def is_cup(match):
    return match.competition == CUP


def is_uefa(match):
    return match.source == "uefa"


def feed_texts(out):
    return {p.name: p.read_bytes() for p in sorted(out.glob("*.ics"))}


def test_a_failing_optional_cup_source_keeps_its_published_events(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    cup = matches(FOOTBALL, 1, source="tff", competition=CUP, days=3, prefix="k")
    past_cup = matches(FOOTBALL, 1, source="tff", competition=CUP, days=-20, prefix="p")
    working = [*LEAGUES, source("tff-kupa", cup + past_cup, required=False, owns=is_cup)]
    assert build.run(tmp_path, BESIKTAS, providers=working, session=object(), now=NOW) == 0
    before = feed_texts(tmp_path)

    failing = [*LEAGUES, source("tff-kupa", error=SourceError("sayfa değişti"), required=False, owns=is_cup)]
    assert build.run(tmp_path, BESIKTAS, providers=failing, session=object(), now=NOW + timedelta(hours=1)) == 0

    assert feed_texts(tmp_path) == before  # kupa maçları (geçmiş ve gelecek) yerinde, revizyon değişmedi
    assert "2 maç korundu" in capsys.readouterr().out


def test_a_required_source_returning_nothing_stops_the_publication(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert build.run(tmp_path, BESIKTAS, providers=[*LEAGUES, source("uefa", EUROPE, owns=is_uefa)],
                     session=object(), now=NOW) == 0
    before = feed_texts(tmp_path)

    assert build.run(tmp_path, BESIKTAS, providers=[*LEAGUES, source("uefa", [], owns=is_uefa)],
                     session=object(), now=NOW) == 1

    assert feed_texts(tmp_path) == before
    assert "kaynak hiç maç döndürmedi" in capsys.readouterr().out


@pytest.mark.parametrize(("kept", "status"), [(1, 1), (2, 0), (4, 0)])
def test_a_required_source_may_not_drop_more_than_half_of_the_known_future_events(tmp_path, kept, status):
    assert build.run(tmp_path, BESIKTAS, providers=[*LEAGUES, source("uefa", EUROPE, owns=is_uefa)],
                     session=object(), now=NOW) == 0
    result = build.run(tmp_path, BESIKTAS, providers=[*LEAGUES, source("uefa", EUROPE[:kept], owns=is_uefa)],
                       session=object(), now=NOW)
    assert result == status


def test_only_future_events_of_the_current_season_are_guarded():
    past = matches(FOOTBALL, 3, source="uefa", days=-30, prefix="past")
    assert build.shrink_problem(past, [], NOW.date()) is None
    assert build.shrink_problem(EUROPE, [], NOW.date()) is not None
    last_season = matches(FOOTBALL, 2, source="uefa", days=-120, prefix="old")
    outcome = build.Outcome(source("uefa", owns=is_uefa), [])
    build.apply_published([outcome], last_season, NOW.date())
    assert outcome.error is None


def test_one_vanished_match_does_not_stop_the_publish():
    # Ertelenen ya da yeniden numaralanan tek bir maç, bütün takvimlerin güncellenmesini haftalarca durdurmamalı.
    assert build.shrink_problem(EUROPE[:2], EUROPE[:1], NOW.date()) is None
    assert build.shrink_problem(EUROPE[:1], EUROPE[1:2], NOW.date()) is None
    assert build.shrink_problem(EUROPE, EUROPE[3:], NOW.date()) is not None


def test_the_owner_can_accept_a_real_drop_for_one_run(tmp_path, monkeypatch):
    assert build.run(tmp_path, BESIKTAS, providers=[*LEAGUES, source("uefa", EUROPE, owns=is_uefa)],
                     session=object(), now=NOW) == 0
    shrunk = [*LEAGUES, source("uefa", EUROPE[:1], owns=is_uefa)]
    assert build.run(tmp_path, BESIKTAS, providers=shrunk, session=object(), now=NOW) == 1
    monkeypatch.setenv(build.ACCEPT_SHRINK_ENV, "1")
    assert build.run(tmp_path, BESIKTAS, providers=shrunk, session=object(), now=NOW) == 0


def test_a_source_that_omits_the_venue_keeps_the_published_one(tmp_path):
    # TFF, oynanmış maçların stadyumunu tam taramada yeniden sorgulamaz; konum takvimden silinmemeli.
    with_venue = [replace(m, venue="Beşiktaş Park, İstanbul") for m in matches(FOOTBALL, 6, source="tff")]
    basketball = source("basketbol", matches(BASKETBALL, 6, source="tbf"))
    assert build.run(tmp_path, BESIKTAS, providers=[source("futbol", with_venue), basketball],
                     session=object(), now=NOW) == 0
    without_venue = [replace(m, venue="") for m in with_venue]
    moved = [replace(without_venue[0], venue="Başka Stat, Ankara"), *without_venue[1:]]
    assert build.run(tmp_path, BESIKTAS, providers=[source("futbol", moved), basketball],
                     session=object(), now=NOW) == 0

    text = (tmp_path / "besiktas-football.ics").read_text(encoding="utf-8")
    assert text.count("LOCATION:Beşiktaş Park\\, İstanbul") == 5
    assert text.count("LOCATION:Başka Stat\\, Ankara") == 1
