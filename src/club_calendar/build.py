"""Tüm kaynaklardan maçları toplar, doğrular ve çıktı klasörüne (docs/) yazar."""

from __future__ import annotations

import itertools
import os
import time
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

import requests

from . import ics, site
from .club import Club, canonical_team_name, canonical_venue
from .console import error, log, warn
from .feeds import feeds_for
from .http import SourceError, new_session
from .models import BASKETBALL, FOOTBALL, SPORT_LABELS, TURKEY_TZ, Match
from .names import fan_name
from .providers import MAX_DROPPED_SHARE, Provider, providers_for, tff
from .providers._league_history import read_league_history
from .providers.bein import fetch_super_lig as fetch_backup_super_lig
from .published import in_season, read_published_file
from .stats import load_stats

MIN_MATCHES_PER_SPORT = 5  # bunun altı, kaynakların ciddi biçimde bozulduğu anlamına gelir
MAX_DISTANCE_DAYS = 500  # bir sezonluk takvimde bugünden bundan uzak tarih, ayrıştırma hatası demektir


@dataclass
class Outcome:
    provider: Provider
    matches: list[Match]
    error: str | None = None
    shrunk: bool = False  # kaynak yanıt verdi ama bilinen maçların çoğunu döndürmedi: yayın her durumda durur

    @property
    def stops_publication(self) -> bool:
        return self.error is not None and (self.shrunk or self.provider.stops_publication_on_error)


def collect(providers: Iterable[Provider], session: requests.Session, today: date, club: Club) -> list[Outcome]:
    def fetch(provider: Provider) -> tuple[Outcome, bool]:
        try:
            matches = provider.fetch(session, today, club)
            if len(matches) < provider.min_matches:
                raise SourceError(
                    f"beklenenden az maç bulundu ({len(matches)} < {provider.min_matches}); "
                    "kaynak sayfanın yapısı değişmiş olabilir"
                )
        except Exception as exc:  # noqa: BLE001 - diğer kaynakların sonuçları da raporlanır
            cause = exc.__cause__ if isinstance(exc, SourceError) else exc
            retryable = isinstance(cause, (requests.ConnectionError, requests.Timeout, requests.exceptions.RetryError))
            return Outcome(provider, [], f"{type(exc).__name__}: {exc}"), retryable
        return Outcome(provider, matches), False

    outcomes = []
    pending = []
    for provider in providers:
        outcome, retryable = fetch(provider)
        if retryable:
            pending.append(len(outcomes))
        outcomes.append(outcome)
    if pending:
        names = ", ".join(outcomes[i].provider.name for i in pending)
        warn(f"Bağlantı sorunu: {names}. Bu kaynaklar 2 dakika sonra bir kez daha denenecek.")
        time.sleep(120)
        for i in pending:
            outcomes[i], _ = fetch(outcomes[i].provider)
    return outcomes


def unique(matches: Iterable[Match]) -> list[Match]:
    by_uid: dict[str, Match] = {}
    for match in matches:
        # Önceki takvimden korunan maçlar da (eski yazımlarla) aynı kanonik adlarla yayınlanır.
        match = replace(
            match,
            home=canonical_team_name(match.home) or fan_name(match.home, match.sport),
            away=canonical_team_name(match.away) or fan_name(match.away, match.sport),
            venue=canonical_venue(match.venue),
        )
        by_uid.setdefault(match.uid, match)
    return sorted(by_uid.values(), key=lambda m: m.sort_key)


def keep_known_venues(matches: Iterable[Match], published: list[Match]) -> list[Match]:
    """Kaynak bu çalışmada stadyum vermediyse (ör. TFF oynanmış maçın sayfasını artık sorgulamaz ya da maç
    sayfası geçici olarak okunamadı) önceki takvimdeki aynı etkinliğin stadyumu korunur.

    Aksi halde pazartesi tam taramasında oynanmış Süper Lig maçlarının konumu abonelerin takviminden silinir.
    """
    known = {m.uid: m.venue for m in published if m.venue}
    return [m if m.venue or m.uid not in known else replace(m, venue=known[m.uid]) for m in matches]


ACCEPT_SHRINK_ENV = "CLUB_CALENDAR_ACCEPT_SHRINK"


def accept_shrink() -> bool:
    """Sahibi maç sayısındaki büyük düşüşün gerçek olduğunu onayladıysa (tek çalışmalık elle seçim) True."""
    return os.environ.get(ACCEPT_SHRINK_ENV) == "1"


def ended_series_games(known: list[Match], fresh_uids: set[str]) -> set[str]:
    """Erken biten bir serinin (ör. basketbol play-off'u) artık oynanmayacak son maçları.

    Seri maçları aynı müsabakada aynı rakiple art arda oynanır; "gerekirse" oynanacak son maçlar seri erken
    bitince kaynaktan silinir. Kaynak bu maçları ayrıca işaretlemediği için yapıdan tanınır: aynı iki takımın
    art arda en az üç maçından baştakiler hâlâ kaynakta, yalnızca sondakiler yoksa ve kalanlar kaybolanlardan
    fazlaysa (yediden dört, beşten üç, üçten iki maç: seri ancak böyle erken biter), bu kayıp normaldir.
    Normal lig fikstüründe aynı rakiple art arda üç maç olmadığından lig maçlarının kaybı bu istisnaya girmez.
    """
    ended: set[str] = set()
    ordered = sorted(known, key=lambda m: (m.competition, *m.sort_key))
    for _, run in itertools.groupby(ordered, key=lambda m: (m.competition, frozenset((m.home, m.away)))):
        games = list(run)
        present = [m.uid in fresh_uids for m in games]
        kept = present.index(False) if False in present else len(games)
        dropped = len(games) - kept
        if dropped and not any(present[kept:]) and kept > dropped:
            ended.update(m.uid for m in games[kept:])
    return ended


def shrink_problem(
    known: list[Match], fresh: list[Match], today: date, max_share: float = MAX_DROPPED_SHARE,
) -> str | None:
    """Önceki takvimde bilinen gelecek maçlar kaynağın yeni yanıtında büyük ölçüde yoksa sorun bildirir.

    Zorunlu kaynaklar (ligler, UEFA, EuroLeague, TBF kupaları) boş ya da eksik yanıt verdiğinde maçlar sessizce
    silinmesin; yayındaki son sağlam sürüm korunur. Erken biten serilerin son maçları sayılmaz.
    """
    fresh_uids = {m.uid for m in fresh}
    future = {m.uid for m in known if m.day >= today} - ended_series_games(known, fresh_uids)
    if not future:
        return None
    if not fresh:
        return f"kaynak hiç maç döndürmedi, oysa önceki takvimde {len(future)} gelecek maç vardı"
    missing = future - fresh_uids
    if len(missing) < 2:
        # Tek bir maçın kaybolması (ertelenen ya da yeniden numaralanan bir maç) bütün yayını durdurmaz.
        return None
    if missing == future:
        return f"önceki takvimde bilinen {len(future)} gelecek maçın hiçbiri kaynakta bulunamadı"
    if len(missing) > max_share * len(future):
        return f"önceki takvimde bilinen {len(future)} gelecek maçın {len(missing)} tanesi kaynakta bulunamadı"
    return None


def apply_published(outcomes: list[Outcome], published: list[Match], today: date) -> None:
    """Önceki takvime göre: okunamayan isteğe bağlı kaynağın maçlarını korur, zorunlu kaynağın küçülmesini durdurur."""
    for outcome in outcomes:
        owns = outcome.provider.owns
        if owns is None:
            continue
        known = [m for m in published if owns(m) and in_season(m, today)]
        if outcome.error is not None and not outcome.provider.stops_publication_on_error:
            outcome.matches = known
            if known:
                warn(f"{outcome.provider.name}: önceki takvimdeki {len(known)} maç korundu.")
        elif outcome.error is None and outcome.provider.required:
            problem = shrink_problem(known, outcome.matches, today, outcome.provider.max_dropped_share)
            if problem and accept_shrink():
                warn(f"{outcome.provider.name}: {problem}; {ACCEPT_SHRINK_ENV}=1 olduğu için yine de yayınlanıyor.")
            elif problem:
                outcome.shrunk = True
                outcome.error = (
                    f"SourceError: {problem}; kaynak eksik veri döndürmüş olabilir. Düşüş gerçekse iş akışını "
                    "elle 'accept_shrink' seçeneğiyle bir kez çalıştırın."
                )


def coverage_problems(matches: list[Match]) -> list[str]:
    problems = []
    for sport in (FOOTBALL, BASKETBALL):
        count = sum(1 for m in matches if m.sport == sport)
        if count < MIN_MATCHES_PER_SPORT:
            problems.append(f"{SPORT_LABELS[sport]} için yalnızca {count} maç bulundu (en az {MIN_MATCHES_PER_SPORT} bekleniyor)")
    return problems


def date_problems(matches: list[Match], today: date) -> list[str]:
    """Mantıksız tarihli maçlar (ör. yanlış okunmuş yıl) yayınlanmadan yakalanır."""
    off = [m for m in matches if abs((m.day - today).days) > MAX_DISTANCE_DAYS]
    return [f"{m.home} - {m.away} ({m.competition}) maçının tarihi mantıksız: {m.day:%d.%m.%Y}" for m in off[:5]]


def name_warnings(matches: list[Match], club: Club) -> list[str]:
    """Kulübün kendi tarafı kanonik adla yazılmamışsa (yeni sponsor adı vb.) takma ad eksik demektir."""
    unknown = sorted({
        f"{m.home} - {m.away} ({m.competition})" for m in matches if club.name not in (m.home, m.away)
    })
    return [
        f"Kulübün kendi takım adı tanınmadı: {item}; club.py'deki TEAM_ALIASES güncellenmeli" for item in unknown[:5]
    ]


def write_outputs(out_dir: Path, matches: list[Match], now: datetime, club: Club) -> dict[str, bool]:
    """Dosyaları yazar; yalnızca gerçekten değişenler için True döndürür."""
    out_dir.mkdir(parents=True, exist_ok=True)
    changed: dict[str, bool] = {}
    calendars: dict[str, str] = {}
    feeds = feeds_for(club)
    previous = {
        feed.filename: (out_dir / feed.filename).read_text(encoding="utf-8")
        if (out_dir / feed.filename).exists() else None
        for feed in feeds
    }
    # Revizyonlar (DTSTAMP/SEQUENCE/LAST-MODIFIED) UID başına bir kez, ilk akışta (tüm maçlar) hesaplanır;
    # branş akışları aynı etkinliği aynı revizyonla yayınlar.
    history = ics.merged_history(previous.values())
    for feed in feeds:
        calendars[feed.filename] = ics.render_calendar(
            feed.select(matches), feed.calendar_name, feed.calendar_description, club, stamp=now.astimezone(UTC),
            history=history,
        )
        if feed is feeds[0]:
            history = ics._previous_events(calendars[feed.filename])
    # Validate every feed's history before changing any published output.
    for filename, content in calendars.items():
        changed[filename] = ics.write_if_changed(out_dir / filename, content)
    page = site.render_index(matches, now, club, load_stats(out_dir / "stats.json"))
    changed["index.html"] = ics.write_if_changed(out_dir / "index.html", page)
    # Son kontrol zamanı her çalışmada değişir; bu yüzden git'te izlenmez (.gitignore) ama siteye girer.
    # ISO 8601 ve saat farkıyla yazılır; sayfa betiği saat dilimini tahmin etmeden okur.
    (out_dir / "last_check.txt").write_text(
        now.astimezone(TURKEY_TZ).isoformat(timespec="seconds") + "\n", encoding="utf-8"
    )
    return changed


def write_step_summary(
    outcomes: list[Outcome], matches: list[Match], club: Club, warnings: Iterable[str] = (),
) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = [f"### {club.name} takvimi", "", "| Kaynak | Durum | Maç |", "| --- | --- | ---: |"]
    for outcome in outcomes:
        status = "✅" if outcome.error is None else ("❌" if outcome.stops_publication else "⚠️")
        lines.append(f"| {outcome.provider.name} | {status} | {len(outcome.matches)} |")
    football = sum(1 for m in matches if m.sport == FOOTBALL)
    lines += ["", f"Toplam: **{football}** futbol, **{len(matches) - football}** basketbol maçı."]
    lines += [f"- ⚠️ {message}" for message in warnings]
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def run(
    out_dir: Path,
    club: Club,
    *,
    providers: Iterable[Provider] | None = None,
    session: requests.Session | None = None,
    now: datetime | None = None,
    recent: bool = False,
) -> int:
    now = now or datetime.now(TURKEY_TZ)
    use_default_sources = providers is None
    providers = providers_for(club) if providers is None else providers
    session = session or new_session()
    previous = out_dir / f"{club.key}-football.ics"
    try:
        published = read_published_file(out_dir / feeds_for(club)[0].filename, club)
    except (OSError, ValueError) as exc:
        warn(f"Önceki takvim okunamadı; önceki maçlar korunamayacak: {exc}")
        published = []
    if use_default_sources:
        providers = tuple(
            replace(provider, fetch=partial(tff.fetch_cup, previous=published)) if provider.id == "tff-kupa" else provider
            for provider in providers
        )
    if use_default_sources and recent:
        try:
            history = read_league_history(previous, now.date(), club)
        except (OSError, ValueError, SourceError) as exc:
            warn(f"Süper Lig: önceki fikstür okunamadı, tam tarama yapılıyor: {exc}")
            recent = False
        else:
            providers = tuple(
                replace(provider, fetch=partial(tff.fetch_super_lig, history=history))
                if provider.id == "tff-super-lig" else provider
                for provider in providers
            )
    log(f"Fikstür taraması: {'günlük yakın maçlar' if recent else 'tam sezon'}.")
    outcomes = collect(providers, session, now.date(), club)
    if use_default_sources:
        for outcome in outcomes:
            failure = outcome.error
            if outcome.provider.id != "tff-super-lig" or failure is None or not failure.startswith("SourceError:"):
                continue
            warn(f"{outcome.provider.name} okunamadı, beIN SPORTS deneniyor: {outcome.error}")
            try:
                outcome.matches = fetch_backup_super_lig(session, now.date(), club, previous, recent=recent)
            except SourceError as exc:
                outcome.error = f"{failure} | Yedek kaynak: {exc}"
            else:
                outcome.provider = replace(outcome.provider, name="beIN SPORTS · Trendyol Süper Lig")
                outcome.error = None
            break

    apply_published(outcomes, published, now.date())

    errors: list[str] = []
    for outcome in outcomes:
        name = outcome.provider.name
        if outcome.error is None:
            log(f"✓ {name}: {len(outcome.matches)} maç")
        elif outcome.stops_publication:
            errors.append(f"{name}: {outcome.error}")
            log(f"✗ {name}: {outcome.error}")
        elif outcome.matches:
            warn(f"{name} okunamadı; önceki takvimdeki maçları korunarak yayınlanıyor: {outcome.error}")
        else:
            warn(f"{name} okunamadı, bu kaynak bu çalışmada atlandı: {outcome.error}")

    matches = unique(keep_known_venues((m for outcome in outcomes for m in outcome.matches), published))
    errors += coverage_problems(matches) + date_problems(matches, now.date())
    warnings = name_warnings(matches, club)
    for message in warnings:
        warn(message)
    write_step_summary(outcomes, matches, club, warnings)

    if errors:
        for message in errors:
            error(message)
        error("Takvimler güncellenmedi; yayındaki son sağlam sürüm korunuyor.")
        return 1

    changed = write_outputs(out_dir, matches, now, club)
    football = sum(1 for m in matches if m.sport == FOOTBALL)
    log(f"Toplam {football} futbol + {len(matches) - football} basketbol maçı.")
    for filename, did_change in changed.items():
        log(f"  {'güncellendi' if did_change else 'değişmedi  '}  {out_dir / filename}")
    return 0
