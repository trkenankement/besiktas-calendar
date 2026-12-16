"""Veri kaynakları. Her sağlayıcı kulübün maçlarını ortak `Match` biçiminde döndürür."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import requests

from ..club import Club
from ..models import FOOTBALL, Match
from . import euroleague, tbf, tff, uefa

# Zorunlu kaynak, önceki takvimde bilinen gelecek maçların bu oranından fazlasını döndürmezse yayın durur.
MAX_DROPPED_SHARE = 0.5
# Lig fikstürü sezon başında bütünüyle bellidir; ertelenip tarihi silinen tek tük maç dışında küçülmez.
# Bu yüzden ligler için sınır daha sıkıdır (ör. 17 gelecek maçtan 7'si kaybolursa yayın durur).
LEAGUE_MAX_DROPPED_SHARE = 0.25


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    fetch: Callable[[requests.Session, date, Club], list[Match]]
    required: bool = True  # True: hata verirse yayın durdurulur; False: yalnızca uyarı verilir
    min_matches: int = 0  # bulunması beklenen en az maç; altı sayfa yapısı bozulmuş demektir
    # Önceki takvimdeki hangi maçlardan bu kaynak sorumlu? Verilirse: isteğe bağlı kaynak okunamadığında
    # bu maçlar korunur; zorunlu kaynak bilinen gelecek maçların `max_dropped_share` oranından fazlasını
    # döndürmezse yayın durdurulur.
    owns: Callable[[Match], bool] | None = None
    max_dropped_share: float = MAX_DROPPED_SHARE
    # True: zorunlu kaynak hiç okunamazsa (ör. site otomatik istekleri engelliyor) yayın durmaz; önceki takvimdeki
    # maçları korunur ve uyarı verilir. Kaynak yanıt verip eksik veri döndürürse küçülme denetimi yine yayını durdurur.
    keep_published_on_error: bool = False

    @property
    def stops_publication_on_error(self) -> bool:
        return self.required and not self.keep_published_on_error


def _source(name: str) -> Callable[[Match], bool]:
    return lambda match: match.source == name


def _competition(name: str) -> Callable[[Match], bool]:
    return lambda match: match.competition == name


def _super_lig(match: Match) -> bool:
    """Futbol Süper Lig maçı mı? (Yedek kaynak beIN SPORTS'tan güncellenenler de dahil; lig adı sponsorla değişebilir.)"""
    return (
        match.sport == FOOTBALL and match.source in ("tff", "bein")
        and match.competition not in (tff.CUP_NAME, tff.SUPER_CUP_NAME)
    )


def providers_for(club: Club) -> tuple[Provider, ...]:
    """Kulüp için kullanılacak kaynaklar (EuroLeague yalnızca orada oynayan kulüplerde)."""
    # required=False olanlar editöryel HTML sayfalarıdır (yapıları haber duyurusuna göre değişebilir);
    # bozulurlarsa yalnızca uyarı verilir, diğer müsabakalar yayınlanmaya devam eder.
    providers = [
        Provider("tff-super-lig", "TFF · Trendyol Süper Lig", tff.fetch_super_lig, min_matches=30,
                 owns=_super_lig, max_dropped_share=LEAGUE_MAX_DROPPED_SHARE),
        Provider("tff-kupa", "TFF · Ziraat Türkiye Kupası", tff.fetch_cup, required=False,
                 owns=_competition(tff.CUP_NAME)),
        Provider("tff-super-kupa", "TFF · Süper Kupa", tff.fetch_super_cup, required=False,
                 owns=_competition(tff.SUPER_CUP_NAME)),
        Provider("uefa", "UEFA · Avrupa kupaları", uefa.fetch, owns=_source("uefa")),
    ]
    if club.euroleague_code:
        providers.append(Provider("euroleague", "EuroLeague Basketball", euroleague.fetch, owns=_source("euroleague")))
    providers += [
        # TBF sitesi Aralık 2026'dan beri GitHub sunucularından gelen istekleri bot denetimiyle (Cloudflare) reddediyor.
        # Okunamadığında basketbol maçları son yayınlanan haliyle kalır, futbol takvimi güncellenmeye devam eder.
        Provider("tbf-bsl", "TBF · Basketbol Süper Ligi", tbf.fetch_bsl, min_matches=20,
                 owns=tbf.is_league, max_dropped_share=LEAGUE_MAX_DROPPED_SHARE, keep_published_on_error=True),
        Provider("tbf-kupalar", "TBF · Basketbol kupaları", tbf.fetch_cups, owns=tbf.is_cup,
                 keep_published_on_error=True),
    ]
    return tuple(providers)
