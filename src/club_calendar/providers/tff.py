"""TFF (Türkiye Futbol Federasyonu): Trendyol Süper Lig, Ziraat Türkiye Kupası ve Süper Kupa."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date

import requests
from bs4 import BeautifulSoup, Tag

from ..club import Club
from ..console import log, warn
from ..http import SourceError, get_html
from ..models import FOOTBALL, Match, kickoff_or_day
from ..names import display_name, fold, join_parts, tr_lower
from ..published import in_season
from ._common import is_club_side
from ._league_history import DEFAULT_LEAGUE_NAME, recent_weeks, same_teams, season_start

BASE_URL = "https://www.tff.org/Default.aspx"
ENCODING = "windows-1254"  # TFF sayfaları Windows-1254 ile yayınlanır
LEAGUE_PAGE = 198  # lig fikstürü; "Haftanın Maçları" bileşeni ?hafta=N ile değişir
CUP_PAGE = 598  # Türkiye Kupası fikstürü
SUPER_CUP_PAGE = 329  # Süper Kupa arşivi (yeni maç belli olunca aynı tabloya eklenir)
MATCH_PAGE = 29  # maç detayı (stadyum burada)
CUP_NAME = "Ziraat Türkiye Kupası"
SUPER_CUP_NAME = "Süper Kupa"  # sponsor adı her yıl değişir; sponsorsuz ad kullanılır

_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
_PENALTIES = re.compile(r"\((\d+)\s*-\s*(\d+)\s*P\.?\)", re.IGNORECASE)
_TIME = re.compile(r"(\d{1,2}):(\d{2})")
_MAC_ID = re.compile(r"macId=(\d+)", re.IGNORECASE)
_SCORE = re.compile(r"(\d+)\s*-\s*(\d+)")
_VENUE_SEPARATOR = re.compile(r"\s+-(?:\s+|$)")
_WEEK_LABEL = re.compile(r"\d+\.\s*Hafta")
_CUP_DATE = re.compile(r"(\d{1,2})\s+([^\d\s]+)\s+(\d{4})(?:\s+(\d{1,2}):(\d{2}))?")
_TR_MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}


@dataclass(frozen=True)
class Fixture:
    mac_id: str
    day: date
    hour: int | None
    minute: int | None
    home: str
    away: str
    score: str


def _text(node: Tag | None) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _score(text: str) -> str:
    found = _SCORE.search(text)  # "0 - 0" -> "0-0"; "-" -> ""; "1-1 (Uzt. 2-1)" -> "1-1"
    return f"{found.group(1)}-{found.group(2)}" if found else ""


def _mac_id(node: Tag | None) -> str:
    """Maç kimliğini, düğümün kendisi ya da içindeki bağlantıdan alır."""
    if node is None:
        return ""
    link = node if node.name == "a" and node.has_attr("href") else node.find("a", href=True)
    found = _MAC_ID.search(link["href"]) if link else None
    return found.group(1) if found else ""


def _to_match(fixture: Fixture, competition: str, round_label: str, club: Club) -> Match:
    source_id = fixture.mac_id or f"{competition}-{round_label}-{fold(fixture.home)}-{fold(fixture.away)}"
    return Match(
        source="tff",
        source_id=source_id,
        sport=FOOTBALL,
        competition=competition,
        round_label=round_label,
        start=kickoff_or_day(fixture.day, fixture.hour, fixture.minute),
        home=club.team_name(fixture.home),
        away=club.team_name(fixture.away),
        result=fixture.score,
        info_url=f"{BASE_URL}?pageId={MATCH_PAGE}&macId={fixture.mac_id}" if fixture.mac_id else "",
    )


# --- Süper Lig -------------------------------------------------------------------------------


def parse_league_overview(html: str) -> tuple[str, int]:
    """Lig adını ve sezondaki hafta sayısını döndürür."""
    soup = BeautifulSoup(html, "html.parser")
    weeks = [cell for cell in soup.select("td.belirginYazi") if _WEEK_LABEL.fullmatch(_text(cell))]
    if not weeks:
        raise SourceError("TFF: sezon fikstür tablosu bulunamadı (sayfa yapısı değişmiş olabilir)")
    title = _text(soup.title)
    name = re.sub(r"\s+Fikstürü.*$", "", title).strip() or DEFAULT_LEAGUE_NAME
    return name, len(weeks)


def parse_week(html: str, club: Club) -> list[Fixture]:
    """"Haftanın Maçları" bileşeninden yalnızca kulübün maçlarını çıkarır."""
    soup = BeautifulSoup(html, "html.parser")
    fixtures: list[Fixture] = []
    for row in soup.select("tr.haftaninMaclariTr"):
        home = _text(row.select_one("td.haftaninMaclariEv"))
        away = _text(row.select_one("td.haftaninMaclariDeplasman"))
        if not (is_club_side(club, home) or is_club_side(club, away)):
            continue
        date_text = _text(row.find("span", id=re.compile(r"lblTarih$")))
        time_text = _text(row.find("span", id=re.compile(r"lblSaat$")))
        day = _DATE.search(date_text)
        if not day:  # ör. ertelenmiş maç: tek bir maç yüzünden bütün güncelleme durmasın
            warn(f"TFF: '{home} - {away}' maçının tarihi okunamadı ({date_text!r}); bu maç takvime eklenmedi")
            continue
        clock = _TIME.search(time_text)  # saat henüz belli değilse boş gelir
        score_cell = row.select_one("td.haftaninMaclariSkor")
        fixtures.append(
            Fixture(
                mac_id=_mac_id(score_cell),
                day=date(int(day.group(3)), int(day.group(2)), int(day.group(1))),
                hour=int(clock.group(1)) if clock else None,
                minute=int(clock.group(2)) if clock else None,
                home=home,
                away=away,
                score=_score(_text(score_cell)),
            )
        )
    return fixtures


def parse_venue(html: str) -> str:
    """Maç detay sayfasından "Stadyum, Şehir" bilgisini çıkarır."""
    link = BeautifulSoup(html, "html.parser").find("a", id=re.compile(r"lnkStad$"))
    # Biçim "STADYUM - ŞEHİR - İLÇE"; ilçe boş olabilir ("... - İSTANBUL -"). İlçe şehirle birlikte gereksizdir.
    parts = [part for part in _VENUE_SEPARATOR.split(_text(link)) if part.strip(" -")]
    return join_parts(*(display_name(part) for part in parts[:2]))


def _with_venues(session: requests.Session, matches: list[Match]) -> list[Match]:
    """Oynanmamış maçlar için stadyum bilgisini maç sayfasından ekler (alınamazsa boş bırakılır).

    İlk başarısız istekten sonra diğer maç sayfaları denenmez: her istek yeniden denemelerle dakikalar sürebilir ve
    yalnızca stadyum için iş zaman aşımına uğrayıp hiçbir şey yayınlanmamalı. Bilinen stadyumlar önceki
    takvimden korunur (build.keep_known_venues).
    """
    if len(matches) > 200:
        raise SourceError("TFF: maç sayısı sınırı aşıldı")
    enriched: list[Match] = []
    available = True
    for match in matches:
        if not available or match.result or not match.source_id.isdigit():
            enriched.append(match)
            continue
        try:
            venue = parse_venue(get_html(session, BASE_URL, encoding=ENCODING, pageId=MATCH_PAGE, macId=match.source_id))
        except SourceError as exc:
            warn(f"TFF: maç sayfası okunamadı, bu çalışmada stadyum bilgisi aranmayacak: {exc}")
            available = False
            venue = ""
        enriched.append(replace(match, venue=venue) if venue else match)
    return enriched


def fetch_super_lig(
    session: requests.Session, today: date, club: Club, *, history: dict[int, Match] | None = None,
) -> list[Match]:
    overview = get_html(session, BASE_URL, encoding=ENCODING, pageID=LEAGUE_PAGE)
    competition, weeks = parse_league_overview(overview)
    if weeks > 50:
        raise SourceError("TFF: hafta sayısı sınırı aşıldı")
    all_weeks = range(1, weeks + 1)
    if history is not None and (weeks < 30 or set(history) != set(all_weeks)):
        log("TFF · Süper Lig: aynı sezon için tam fikstür bulunamadı, tam tarama yapılıyor.")
        history = None
    selected = list(all_weeks) if history is None else recent_weeks(history, today)
    log(f"TFF · Süper Lig: {len(selected)}/{weeks} hafta sorgulanıyor.")
    matches: list[tuple[int, Match]] = []
    for week in selected:
        html = get_html(session, BASE_URL, encoding=ENCODING, pageID=LEAGUE_PAGE, hafta=week)
        fixtures = parse_week(html, club)
        if history is not None:
            if len(fixtures) != 1:
                raise SourceError(f"TFF: {week}. haftada kulübün tek maçı bulunamadı")
            fixture = fixtures[0]
            if not same_teams(history[week], club.team_name(fixture.home), club.team_name(fixture.away)):
                raise SourceError(f"TFF: {week}. haftanın eşleşmesi önceki takvimden farklı")
        matches.extend((week, _to_match(f, competition, f"{week}. Hafta", club)) for f in fixtures)

    enriched = _with_venues(session, [match for _, match in matches])
    if history is None:
        return enriched
    merged = dict(history)
    for (week, _), match in zip(matches, enriched, strict=True):
        old = history[week]
        merged[week] = replace(match, calendar_uid=old.uid, venue=match.venue or old.venue)
    return list(merged.values())


# --- Ziraat Türkiye Kupası -------------------------------------------------------------------


def _cup_round(text: str) -> str:
    text = re.sub(r"\s*Maçları\s*$", "", text, flags=re.IGNORECASE)
    return re.sub(r"(\d)\.(?=\S)", r"\1. ", text).strip()


def parse_cup(html: str, club: Club) -> list[Match]:
    """Kupa sayfasındaki güncel tur listesinden kulübün maçlarını çıkarır."""
    soup = BeautifulSoup(html, "html.parser")
    matches: list[Match] = []
    round_label = ""
    for span in soup.find_all("span", id=re.compile(r"(lblGrup|lblTarih)$")):
        if span["id"].endswith("lblGrup"):
            round_label = _cup_round(_text(span)) or round_label
            continue
        row = span.find_parent("tr")
        if row is None:
            continue
        home = _text(row.find(id=re.compile(r"lblTakim1$")))
        away = _text(row.find(id=re.compile(r"lblTakim2$")))
        if not (is_club_side(club, home) or is_club_side(club, away)):
            continue
        found = _CUP_DATE.search(_text(span))
        month = _TR_MONTHS.get(tr_lower(found.group(2))) if found else None
        if not found or month is None:
            warn(f"TFF kupa: '{home} - {away}' maçının tarihi okunamadı ({_text(span)!r}); bu maç takvime eklenmedi")
            continue
        score_cell = row.find(id=re.compile(r"lblSkor$"))
        fixture = Fixture(
            mac_id=_mac_id(score_cell),
            day=date(int(found.group(3)), month, int(found.group(1))),
            hour=int(found.group(4)) if found.group(4) else None,
            minute=int(found.group(5)) if found.group(5) else None,
            home=home,
            away=away,
            score=_score(_text(score_cell)),
        )
        matches.append(_to_match(fixture, CUP_NAME, round_label, club))
    return matches


def fetch_cup(
    session: requests.Session, today: date, club: Club, *, previous: Iterable[Match] = (),
) -> list[Match]:
    """Kupa sayfası yalnızca güncel turu gösterir; önceki turların yayımlanmış maçları korunur.

    `previous`: önceki takvimdeki maçlar. Bu sezonun kupa maçları UID (TFF macId) ile birleştirilir;
    aynı maç sayfada da varsa sayfadaki güncel bilgi kullanılır.
    """
    html = get_html(session, BASE_URL, encoding=ENCODING, pageID=CUP_PAGE)
    fresh = _with_venues(session, parse_cup(html, club))
    merged = {m.uid: m for m in previous if m.competition == CUP_NAME and m.sport == FOOTBALL and in_season(m, today)}
    merged.update((m.uid, m) for m in fresh)
    return sorted(merged.values(), key=lambda m: m.sort_key)


# --- Süper Kupa ------------------------------------------------------------------------------


def parse_super_cup(html: str, since: date, club: Club) -> list[Match]:
    """Arşiv tablosundan (tarih | stat | 1. takım | skor | 2. takım) güncel sezondaki kulüp maçlarını çıkarır.

    Tabloda saat yoktur; maç tüm gün etkinliği olarak yayınlanır. Eski sezonlar takvime girmez.
    """
    matches: list[Match] = []
    for row in BeautifulSoup(html, "html.parser").find_all("tr"):
        cells = row.find_all("td")
        if len(cells) != 5:
            continue
        day = _DATE.fullmatch(_text(cells[0]))
        home, away = _text(cells[2]), _text(cells[4])
        if not day or not (is_club_side(club, home) or is_club_side(club, away)):
            continue
        played = date(int(day.group(3)), int(day.group(2)), int(day.group(1)))
        if played < since:
            continue
        score_text = _text(cells[3])
        result = _score(score_text)
        shootout = _PENALTIES.search(score_text)
        if result and shootout:
            result += f" (pen. {shootout.group(1)}-{shootout.group(2)})"
        fixture = Fixture(mac_id=_mac_id(cells[3]), day=played, hour=None, minute=None, home=home, away=away, score=result)
        match = _to_match(fixture, SUPER_CUP_NAME, "", club)
        if not fixture.mac_id:  # henüz maç sayfası yoksa kimlik sezondan ve takımlardan türetilir
            match = replace(match, source_id=f"super-kupa-{since.year}-{fold(home)}-{fold(away)}")
        matches.append(replace(match, venue=display_name(_text(cells[1]))))
    return matches


def fetch_super_cup(session: requests.Session, today: date, club: Club) -> list[Match]:
    html = get_html(session, BASE_URL, encoding=ENCODING, pageID=SUPER_CUP_PAGE)
    return parse_super_cup(html, season_start(today), club)
