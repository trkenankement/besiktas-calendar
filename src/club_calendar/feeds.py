"""Yayınlanan takvim akışları."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .club import Club
from .models import BASKETBALL, FOOTBALL, SPORT_LABELS, Match


@dataclass(frozen=True)
class Feed:
    filename: str
    calendar_name: str  # takvim uygulamasında görünen ad
    label: str  # web sayfasındaki başlık
    description: str
    sports: frozenset[str]
    coverage: str = ""  # hangi müsabakaları içerdiği, ör. "Futbol: Süper Lig, ...; Basketbol: ..."

    @property
    def slug(self) -> str:
        """Sayfadaki bölümün bağlantı kimliği: `<kulüp>-football.ics` -> `football` (README düğmeleri `#football`a gider)."""
        return self.filename.removesuffix(".ics").split("-", 1)[1]

    @property
    def recommended(self) -> bool:
        """Sayfada "Önerilen" olarak işaretlenen akış: futbol ve basketbol birlikte."""
        return len(self.sports) > 1

    @property
    def calendar_description(self) -> str:
        """Takvim uygulamasında görünen açıklama (X-WR-CALDESC): içerik ve kapsam."""
        return f"{self.description}. {self.coverage}." if self.coverage else self.description

    def select(self, matches: list[Match]) -> list[Match]:
        return [m for m in matches if m.sport in self.sports]


def coverage(club: Club, sport: str) -> str:
    """Bir sporun takvime giren müsabakaları; kulüp ayarından (EuroLeague/EuroCup kodu) türetilir."""
    if sport == FOOTBALL:
        return "Süper Lig, Türkiye Kupası, Süper Kupa ve UEFA kupaları"
    if club.euroleague_code:
        return "Süper Lig, kupalar ve EuroLeague/EuroCup"
    return "Süper Lig ve kupalar; FIBA Avrupa maçları bu takvimde yok"


def coverage_text(club: Club, sports: frozenset[str] = frozenset({FOOTBALL, BASKETBALL})) -> str:
    """Ör. "Futbol: Süper Lig, .... Basketbol: Süper Lig ve kupalar; FIBA Avrupa maçları bu takvimde yok"."""
    return ". ".join(f"{SPORT_LABELS[sport]}: {coverage(club, sport)}" for sport in (FOOTBALL, BASKETBALL) if sport in sports)


def feeds_for(club: Club) -> tuple[Feed, ...]:
    """Kulübün üç akışı: tümü, futbol, basketbol (dosya adları `<kulüp>-all.ics` gibi)."""
    feeds = (
        Feed(
            f"{club.key}-all.ics",
            f"{club.name} Tüm Maçlar",
            "Tüm maçlar",
            f"{club.name} erkek futbol ve basketbol takımlarının maçları",
            frozenset({FOOTBALL, BASKETBALL}),
        ),
        Feed(
            f"{club.key}-football.ics",
            f"{club.name} Futbol Maçları",
            "Futbol",
            f"{club.name} erkek futbol takımının maçları",
            frozenset({FOOTBALL}),
        ),
        Feed(
            f"{club.key}-basketball.ics",
            f"{club.name} Basketbol Maçları",
            "Basketbol",
            f"{club.name} erkek basketbol takımının maçları",
            frozenset({BASKETBALL}),
        ),
    )
    return tuple(replace(feed, coverage=coverage_text(club, feed.sports)) for feed in feeds)
