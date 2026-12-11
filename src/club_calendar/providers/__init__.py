"""Veri kaynakları. Her sağlayıcı kulübün maçlarını ortak `Match` biçiminde döndürür."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import requests

from ..club import Club
from ..models import Match
from . import euroleague, tbf, tff, uefa


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    fetch: Callable[[requests.Session, date, Club], list[Match]]
    required: bool = True  # True: hata verirse yayın durdurulur; False: yalnızca uyarı verilir
    min_matches: int = 0  # bulunması beklenen en az maç; altı sayfa yapısı bozulmuş demektir
    # Önceki takvimdeki hangi maçlardan bu kaynak sorumlu? Verilirse: isteğe bağlı kaynak okunamadığında
    # bu maçlar korunur; zorunlu kaynak bilinen gelecek maçların çoğunu döndürmezse yayın durdurulur.
    owns: Callable[[Match], bool] | None = None


def _source(name: str) -> Callable[[Match], bool]:
    return lambda match: match.source == name


def _competition(name: str) -> Callable[[Match], bool]:
    return lambda match: match.competition == name


def providers_for(club: Club) -> tuple[Provider, ...]:
    """Kulüp için kullanılacak kaynaklar (EuroLeague yalnızca orada oynayan kulüplerde)."""
    # required=False olanlar editöryel HTML sayfalarıdır (yapıları haber duyurusuna göre değişebilir);
    # bozulurlarsa yalnızca uyarı verilir, diğer müsabakalar yayınlanmaya devam eder.
    providers = [
        Provider("tff-super-lig", "TFF · Trendyol Süper Lig", tff.fetch_super_lig, min_matches=30),
        Provider("tff-kupa", "TFF · Ziraat Türkiye Kupası", tff.fetch_cup, required=False,
                 owns=_competition(tff.CUP_NAME)),
        Provider("tff-super-kupa", "TFF · Süper Kupa", tff.fetch_super_cup, required=False,
                 owns=_competition(tff.SUPER_CUP_NAME)),
        Provider("uefa", "UEFA · Avrupa kupaları", uefa.fetch, owns=_source("uefa")),
    ]
    if club.euroleague_code:
        providers.append(Provider("euroleague", "EuroLeague Basketball", euroleague.fetch, owns=_source("euroleague")))
    providers += [
        Provider("tbf-bsl", "TBF · Basketbol Süper Ligi", tbf.fetch_bsl, min_matches=20),
        Provider("tbf-kupalar", "TBF · Basketbol kupaları", tbf.fetch_cups, owns=tbf.is_cup),
    ]
    return tuple(providers)
