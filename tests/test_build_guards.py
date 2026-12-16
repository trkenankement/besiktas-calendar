"""Önceki takvime karşı korumalar: maçlar sessizce kaybolmaz (icalendar gerektirmez)."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from helpers import BESIKTAS

from club_calendar import build
from club_calendar.http import SourceError
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match
from club_calendar.providers import Provider, providers_for

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=TURKEY_TZ)
CUP = "Ziraat Türkiye Kupası"


def matches(sport, count, *, source, competition="Test Ligi", days=1, prefix=""):
    return [
        Match(source=source, source_id=f"{prefix}{sport}-{i}", sport=sport, competition=competition, round_label="",
              start=NOW + timedelta(days=days + 7 * i), home="Beşiktaş", away=f"Rakip {i}")
        for i in range(count)
    ]


def source(id_, result=(), *, error=None, required=True, owns=None, keep_published_on_error=False):
    def fetch(session, today, club):
        if error is not None:
            raise error
        return list(result)

    return Provider(id_, id_, fetch, required=required, owns=owns, keep_published_on_error=keep_published_on_error)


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


def is_tbf(match):
    return match.source == "tbf"


def test_an_unreachable_basketball_source_keeps_its_events_and_football_still_updates(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    football = source("futbol", matches(FOOTBALL, 6, source="tff"))
    basketball = matches(BASKETBALL, 6, source="tbf")
    working = [football, source("tbf-bsl", basketball, owns=is_tbf, keep_published_on_error=True)]
    assert build.run(tmp_path, BESIKTAS, providers=working, session=object(), now=NOW) == 0

    more_football = source("futbol", matches(FOOTBALL, 7, source="tff"))
    blocked = SourceError("403 Client Error: Forbidden")
    failing = [more_football, source("tbf-bsl", error=blocked, owns=is_tbf, keep_published_on_error=True)]
    assert build.run(tmp_path, BESIKTAS, providers=failing, session=object(), now=NOW + timedelta(hours=1)) == 0

    published = (tmp_path / "besiktas-all.ics").read_text(encoding="utf-8")
    assert published.count("BEGIN:VEVENT") == 13  # 7 futbol (biri yeni) + korunan 6 basketbol
    out = capsys.readouterr().out
    assert "6 maç korundu" in out
    assert "okunamadı; önceki takvimdeki maçları korunarak yayınlanıyor" in out


def test_an_unreachable_basketball_source_still_stops_when_nothing_was_published(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    failing = [source("futbol", matches(FOOTBALL, 6, source="tff")),
               source("tbf-bsl", error=SourceError("403"), owns=is_tbf, keep_published_on_error=True)]
    assert build.run(tmp_path, BESIKTAS, providers=failing, session=object(), now=NOW) == 1  # basketbol kapsamı yok


def test_tbf_sources_keep_published_events_while_the_others_stop_the_publication():
    by_id = {p.id: p for p in providers_for(BESIKTAS)}
    assert not by_id["tbf-bsl"].stops_publication_on_error
    assert not by_id["tbf-kupalar"].stops_publication_on_error
    assert by_id["tff-super-lig"].stops_publication_on_error
    assert by_id["uefa"].stops_publication_on_error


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


# --- Lig kaynakları (K-3) --------------------------------------------------------------------

BSL = "Türkiye Sigorta Basketbol Süper Ligi"


def league_provider(provider_id, result):
    """Gerçek sağlayıcı yapılandırması (owns, eşik), yalnızca veri sahte."""
    (provider,) = [p for p in providers_for(BESIKTAS) if p.id == provider_id]
    return replace(provider, fetch=lambda session, today, club: list(result), min_matches=0)


def series(count, *, first_day, opponent="Anadolu Efes", prefix="s"):
    """Aynı rakiple art arda oynanan seri maçları (iki günde bir)."""
    return [
        Match(source="tbf", source_id=f"{prefix}{i}", sport=BASKETBALL, competition=BSL, round_label="Play-Off",
              start=NOW + timedelta(days=first_day + 2 * i), home="Beşiktaş", away=opponent)
        for i in range(count)
    ]


def test_league_providers_own_their_published_events():
    owners = {p.id: p.owns for p in providers_for(BESIKTAS)}
    league = matches(FOOTBALL, 1, source="tff", competition="Trendyol Süper Lig")[0]
    assert owners["tff-super-lig"](league) and owners["tff-super-lig"](replace(league, source="bein"))
    assert not owners["tff-super-lig"](replace(league, competition=CUP))
    assert not owners["tff-super-lig"](replace(league, source="uefa"))
    basket = matches(BASKETBALL, 1, source="tbf", competition=BSL)[0]
    assert owners["tbf-bsl"](basket) and not owners["tbf-bsl"](replace(basket, competition="Türkiye Kupası"))
    assert not owners["tbf-bsl"](league)


@pytest.mark.parametrize("provider_id", ["tff-super-lig", "tbf-bsl"])
def test_a_league_source_dropping_7_of_17_future_matches_stops_the_publication(tmp_path, provider_id, capsys):
    sport = FOOTBALL if provider_id == "tff-super-lig" else BASKETBALL
    src = "tff" if sport == FOOTBALL else "tbf"
    competition = "Trendyol Süper Lig" if sport == FOOTBALL else BSL
    full = matches(sport, 17, source=src, competition=competition, prefix="l")
    other = source("diğer", matches(BASKETBALL if sport == FOOTBALL else FOOTBALL, 6, source="x"))
    assert build.run(tmp_path, BESIKTAS, providers=[league_provider(provider_id, full), other],
                     session=object(), now=NOW) == 0
    before = feed_texts(tmp_path)

    assert build.run(tmp_path, BESIKTAS, providers=[league_provider(provider_id, full[:10]), other],
                     session=object(), now=NOW) == 1
    assert feed_texts(tmp_path) == before
    assert "17 gelecek maçın 7 tanesi" in capsys.readouterr().out
    # Ertelenip tarihi silinen bir iki maç ise yayını durdurmaz.
    assert build.run(tmp_path, BESIKTAS, providers=[league_provider(provider_id, full[:15]), other],
                     session=object(), now=NOW) == 0


@pytest.mark.parametrize(("length", "played"), [(3, 2), (5, 3), (7, 4)])
def test_a_playoff_series_that_ends_early_does_not_stop_the_publication(tmp_path, length, played):
    # Seri erken bitince TBF "gerekirse" maçlarını siler; kalan gelecek maç olmasa bile yayın sürmeli.
    regular = matches(BASKETBALL, 6, source="tbf", competition=BSL, days=-60)
    games = series(length, first_day=-2 * played)
    football = source("futbol", matches(FOOTBALL, 6, source="tff"))
    assert build.run(tmp_path, BESIKTAS, providers=[football, league_provider("tbf-bsl", regular + games)],
                     session=object(), now=NOW) == 0

    next_round = series(3, first_day=10, opponent="Sonraki Rakip", prefix="n")
    for fresh in (regular + games[:played], regular + games[:played] + next_round):
        assert build.run(tmp_path, BESIKTAS, providers=[football, league_provider("tbf-bsl", fresh)],
                         session=object(), now=NOW) == 0
    assert (tmp_path / "besiktas-basketball.ics").read_text(encoding="utf-8").count("BEGIN:VEVENT") == 6 + played + 3


def test_only_the_last_games_of_a_series_may_vanish():
    games = series(7, first_day=-3)  # 2 maç oynandı, 5'i gelecekte
    today = NOW.date()
    assert build.ended_series_games(games, {m.uid for m in games[:4]}) == {m.uid for m in games[4:]}
    # Bir seri tek maçla ya da yarısından azıyla bitmez; ortadan kaybolan maç da seri sonu değildir.
    assert build.ended_series_games(games, {m.uid for m in games[:3]}) == set()
    assert build.ended_series_games(games, {m.uid for m in games[:4] + games[5:]}) == set()
    assert build.shrink_problem(games, games[:2], today, 0.25) is not None
    # Lig fikstüründe rakipler art arda gelmez; sondaki maçların kaybı istisna sayılmaz.
    regular = matches(BASKETBALL, 6, source="tbf", competition=BSL)
    assert build.ended_series_games(regular, {m.uid for m in regular[:4]}) == set()
    assert build.shrink_problem(regular, regular[:4], today, 0.25) is not None
