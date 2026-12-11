"""Sağlayıcıların ortak yardımcıları."""

from __future__ import annotations

from ..club import Club
from ..console import warn
from ..http import SourceError

SKIPPED_WITHOUT_ANY_MATCH = 3


def guard_skipped(source: str, skipped: int, kept: int) -> None:
    """Tek tük maçın atlanması normaldir (ör. ertelenmiş); hiçbir maç okunamıyorsa kaynak biçimi değişmiştir."""
    if skipped >= SKIPPED_WITHOUT_ANY_MATCH and kept == 0:
        raise SourceError(
            f"{source}: {skipped} maçın tarihi okunamadı ve hiçbir maç alınamadı; kaynağın biçimi değişmiş olabilir"
        )


_REPORTED_NEAR_MISSES: set[tuple[str, str]] = set()


def is_club_side(club: Club, name: str | None) -> bool:
    """Satırdaki takım takip edilen kulüp mü? Adı geçen ama tanınmayan yazımlar bir kez uyarılır.

    Seçim kesin eşlemeyle yapılır; kulübün yeni bir sponsor adı (ör. TBF'de yeni bir sponsorlu yazım) ise
    sessizce kaçmasın diye bildirilir ve club.py'deki TEAM_ALIASES'a eklenmesi gerekir.
    """
    if club.matches(name):
        return True
    if club.mentions(name) and (club.key, name or "") not in _REPORTED_NEAR_MISSES:
        _REPORTED_NEAR_MISSES.add((club.key, name or ""))
        warn(
            f"Takım adı '{name}' kulübün adını içeriyor ama tanınan bir yazım değil; seçilmedi. "
            "Kulübün kendi takımıysa club.py'deki TEAM_ALIASES'a eklenmeli."
        )
    return False
