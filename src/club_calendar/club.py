"""Takip edilen kulüp: hangi takımın maçlarının hangi kaynaklarda hangi kimlikle aranacağı.

Motorun geri kalanı kulüpten bağımsızdır. Bir depo hangi kulübü takip ettiğini kökündeki `club.toml` dosyasıyla
söyler (`club = "besiktas"`); yeni bir kulüp eklemek için buraya bir profil eklemek yeterlidir.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .names import VENUE_ALIASES, display_name, fan_name, fold, venue_index
from .names import canonical_venue as _canonical_venue

_HEX_COLOUR = re.compile(r"#[0-9A-F]{6}")


@dataclass(frozen=True)
class Theme:
    """Kulübün web sayfasındaki tek vurgu rengi: yalnızca düğmeler, üst kenar çizgisi ve tarayıcı çubuğu (theme-color).

    Düğme metni ile düğme rengi arasındaki karşıtlık açık ve koyu temada en az 4.5:1 olmalı (testle denetlenir).
    """

    accent: str  # açık tema: düğme zemini, üst çizgi ve theme-color
    on_accent: str  # açık tema: düğme metni
    highlight: str  # üst çizginin altındaki ince ikinci renk
    dark_accent: str  # koyu tema: düğme zemini ve üst çizgi
    dark_on_accent: str  # koyu tema: düğme metni

    def __post_init__(self) -> None:
        # Değerler sayfanın CSS'ine yazılır: yalnızca büyük harfli #RRGGBB kabul edilir.
        for value in (self.accent, self.on_accent, self.highlight, self.dark_accent, self.dark_on_accent):
            if not _HEX_COLOUR.fullmatch(value):
                raise ValueError(f"Renk #RRGGBB biçiminde (büyük harf) olmalı: {value!r}")


NEUTRAL_THEME = Theme("#111111", "#FFFFFF", "#888888", "#F2F2F2", "#111111")


@dataclass(frozen=True)
class Club:
    key: str  # dosya adları ve UID alanı için ASCII ad, ör. "besiktas"
    name: str  # başlıklarda ve maç özetlerinde görünen ad, ör. "Beşiktaş"
    match_terms: tuple[str, ...]  # tanınmayan yeni yazımları fark etmek için adda aranan ASCII ve küçük harfli parçalar
    uefa_team_id: str  # match.uefa.com takım kimliği (kulüp o sezon Avrupa'da oynamıyorsa da geçerlidir)
    euroleague_code: str | None = None  # EuroLeague/EuroCup takım kodu; kulüp orada oynamıyorsa None
    theme: Theme = NEUTRAL_THEME  # web sayfasının vurgu rengi
    pages_url: str = ""  # yayımlanan sitenin kök adresi (canonical, og:url, og:image); boşsa bu etiketler yazılmaz

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9]*", self.key):
            raise ValueError(f"Kulüp anahtarı küçük harfli ASCII olmalı: {self.key!r}")
        if not self.match_terms or any(term != fold(term) or not term for term in self.match_terms):
            raise ValueError(f"{self.key}: match_terms boş olmamalı ve ASCII, küçük harfli parçalardan oluşmalı")
        if not self.uefa_team_id.isdigit():
            raise ValueError(f"{self.key}: UEFA takım kimliği sayı olmalı: {self.uefa_team_id!r}")
        if self.pages_url and not re.fullmatch(r"https://[a-z0-9.-]+/(?:[A-Za-z0-9._-]+/)*", self.pages_url):
            raise ValueError(f"{self.key}: site adresi https:// ile başlayıp / ile bitmeli: {self.pages_url!r}")

    @property
    def uid_domain(self) -> str:
        """Takvim etkinliklerinin UID alanı; değişirse aboneler etkinlikleri yeniden yükler, o yüzden sabit kalmalı."""
        return f"{self.key}-calendar"

    def matches(self, team_name: str | None) -> bool:
        """Takımın kendisi mi? Yalnızca kanonik ad ve TEAM_ALIASES'taki yazımlar kabul edilir.

        Alt dize eşlemesi "Fenerbahçe Koleji", "Beşiktaş Belediyesi" gibi başka takımları da seçerdi.
        """
        return canonical_team_name(team_name) == self.name

    def mentions(self, team_name: str | None) -> bool:
        """Adda kulübün adı geçiyor mu (kulübün kendisi olmasa da)? Yeni sponsor yazımlarını fark etmek için."""
        folded = fold(team_name or "")
        return any(term in folded for term in self.match_terms)

    def team_name(self, raw: str) -> str:
        """Tanınan kulüpler iki tarafta da aynı sponsorsuz adla yazılır."""
        return canonical_team_name(raw) or fan_name(display_name(raw))


CLUBS: dict[str, Club] = {
    club.key: club
    for club in (
        Club(
            "besiktas", "Beşiktaş", ("besiktas",), uefa_team_id="50157", euroleague_code="BES",
            theme=Theme("#000000", "#FFFFFF", "#E30613", "#FFFFFF", "#000000"),  # siyah-beyaz, ince kırmızı çizgi
            pages_url="https://trkenankement.github.io/besiktas-calendar/",
        ),
        Club(
            "fenerbahce", "Fenerbahçe", ("fenerbahce",), uefa_team_id="52692", euroleague_code="ULK",
            theme=Theme("#0B1F4B", "#FFED00", "#FFED00", "#FFED00", "#0B1F4B"),  # lacivert, sarı vurgu
            pages_url="https://trkenankement.github.io/fenerbahce-calendar/",
        ),
        Club(
            "galatasaray", "Galatasaray", ("galatasaray",), uefa_team_id="50067",
            theme=Theme("#A90432", "#FFFFFF", "#FDB912", "#FDB912", "#4A0016"),  # kırmızı, sarı vurgu
            pages_url="https://trkenankement.github.io/galatasaray-calendar/",
        ),
    )
}


# Yalnızca doğrulanmış kaynak adları eşlenir; benzer adlı başka takımlar eşlenmez.
# Yeni sponsor yazımları görüldüğünde bu sözlük ve regresyon örnekleri birlikte güncellenir.
TEAM_ALIASES = {
    "besiktas": ("Besiktas", "Besiktas Istanbul", "Besiktas Fuzul", "Besiktas Gain", "Besiktas Gain Istanbul"),
    "fenerbahce": (
        "Fenerbahce", "Fenerbahce Tarfin", "Fenerbahce Tarfin Istanbul",
        "Fenerbahce Beko", "Fenerbahce Beko Istanbul",
    ),
    "galatasaray": ("Galatasaray", "Galatasaray MCT Technic"),
}


def _team_key(raw: str | None) -> str:
    text = unicodedata.normalize("NFC", raw or "")
    return fold(display_name(text))


TEAM_NAMES = {
    _team_key(alias): club.name
    for key, club in CLUBS.items()
    for alias in (club.name, *TEAM_ALIASES.get(key, ()))
}


def canonical_team_name(raw: str | None) -> str | None:
    """Tanınan kaynak adını kanonik ada çevirir; bilinmeyen adlar için None döndürür."""
    return TEAM_NAMES.get(_team_key(raw))


# Kulüp adı geçen tesisler (bkz. names.VENUE_ALIASES); kaynaklar aynı stadı farklı adlarla yazar.
CLUB_VENUE_ALIASES: dict[str, tuple[str, ...]] = {
    "Beşiktaş Park, İstanbul": ("Besiktas Park", "Beşiktaş Stadium", "Tüpraş Stadyumu", "Vodafone Park"),
    "Chobani Stadyumu Fenerbahçe Şükrü Saracoğlu, İstanbul": (
        "Chobani Stadyumu FB Şükrü Saracoğlu Spor Kompleksi",
        "Chobani Stadyumu Fenerbahçe Şükrü Saracoğlu",
        "Chobani Stadium Fenerbahçe Şükrü Saracoğlu",
        "Fenerbahçe Şükrü Saracoğlu Spor Kompleksi",
        "Fenerbahçe Şükrü Saracoğlu Stadyumu",
        "Şükrü Saracoğlu Stadyumu",
    ),
}
_VENUES = venue_index({**VENUE_ALIASES, **CLUB_VENUE_ALIASES})


def canonical_venue(raw: str) -> str:
    """Tesis adını tek biçime çevirir (ör. "Bmw Park" -> "BMW Park, Münih"); tanınmayanlar olduğu gibi kalır."""
    return _canonical_venue(raw, _VENUES)


def get_club(key: str) -> Club:
    try:
        return CLUBS[key]
    except KeyError:
        raise ValueError(f"Bilinmeyen kulüp {key!r}; seçenekler: {', '.join(sorted(CLUBS))}") from None


def load_club(path: Path = Path("club.toml")) -> Club:
    """Deponun kökündeki `club.toml` dosyasından takip edilen kulübü okur."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{path} bulunamadı; içine örneğin `club = \"besiktas\"` yazın ya da --club verin") from None
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path} okunamadı: {exc}") from exc
    if not isinstance(data.get("club"), str):
        raise ValueError(f"{path} içinde `club = \"...\"` satırı olmalı")
    return get_club(data["club"])
