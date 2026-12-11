"""Kulüp seçimi kesin eşlemeyle yapılır (icalendar gerektirmez)."""

from datetime import datetime

import pytest
from helpers import BESIKTAS

from club_calendar import build
from club_calendar.club import CLUBS, get_club
from club_calendar.models import BASKETBALL, TURKEY_TZ, Match
from club_calendar.names import tr_upper
from club_calendar.providers import _common

FENERBAHCE = get_club("fenerbahce")
GALATASARAY = get_club("galatasaray")


@pytest.mark.parametrize(
    ("club", "name"),
    [
        (FENERBAHCE, "Fenerbahçe Koleji"),
        (BESIKTAS, "Beşiktaş Belediyesi"),
        (GALATASARAY, "Galatasaray Üniversitesi"),
        (FENERBAHCE, "FENERBAHÇE KOLEJİ"),
        (BESIKTAS, "Besiktas Belediyesi"),
        (GALATASARAY, "Galatasaray Universitesi"),
    ],
)
def test_other_teams_carrying_the_clubs_name_are_not_selected(club, name):
    assert club.mentions(name)
    assert not club.matches(name)
    assert club.team_name(name) != club.name


@pytest.mark.parametrize("name", ["Beşiktaş Fuzul", "Besiktas Fuzul", "BEŞİKTAŞ FUZUL", "BESIKTAS FUZUL", "beşiktaş fuzul"])
def test_tbf_sponsor_spelling_is_beşiktaş(name):
    assert BESIKTAS.matches(name)
    assert BESIKTAS.team_name(name) == "Beşiktaş"
    assert not FENERBAHCE.matches(name) and not GALATASARAY.matches(name)


@pytest.mark.parametrize("club", list(CLUBS.values()), ids=list(CLUBS))
def test_each_club_still_selects_its_own_plain_and_corporate_names(club):
    for name in (club.name, tr_upper(club.name), f"{tr_upper(club.name)} A.Ş."):
        assert club.matches(name)


def test_unknown_spelling_with_the_clubs_name_is_reported_once(capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(_common, "_REPORTED_NEAR_MISSES", set())
    assert not _common.is_club_side(BESIKTAS, "Beşiktaş Yeni Sponsor")
    assert not _common.is_club_side(BESIKTAS, "Beşiktaş Yeni Sponsor")
    assert capsys.readouterr().out.count("TEAM_ALIASES") == 1
    assert not _common.is_club_side(BESIKTAS, "Kasımpaşa")
    assert capsys.readouterr().out == ""


def test_build_warns_when_the_clubs_own_side_is_not_canonical(tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    match = Match(
        source="euroleague", source_id="E1", sport=BASKETBALL, competition="EuroLeague", round_label="",
        start=datetime(2026, 10, 1, 20, 0, tzinfo=TURKEY_TZ), home="Beşiktaş Yeni", away="Real Madrid",
    )
    warnings = build.name_warnings([match], BESIKTAS)
    assert len(warnings) == 1 and "Beşiktaş Yeni - Real Madrid" in warnings[0]
    build.write_step_summary([], [match], BESIKTAS, warnings)
    assert "TEAM_ALIASES" in summary.read_text(encoding="utf-8")
    assert build.name_warnings([match.__class__(**{**match.__dict__, "home": "Beşiktaş"})], BESIKTAS) == []


def test_published_spellings_of_the_club_are_rewritten_canonically():
    match = Match(
        source="tbf", source_id="1", sport=BASKETBALL, competition="Türkiye Sigorta Basketbol Süper Ligi",
        round_label="", start=datetime(2026, 10, 1, 20, 0, tzinfo=TURKEY_TZ), home="Beşiktaş Fuzul", away="Tofaş",
    )
    (published,) = build.unique([match])
    assert (published.home, published.away) == ("Beşiktaş", "Tofaş")
    assert build.name_warnings([published], BESIKTAS) == []
