"""Türkçe büyük harfli kulüp ve salon adlarını okunur hale getirir."""

from __future__ import annotations

import re
import unicodedata

# Başlık biçimine çevrilmemesi gereken kısaltmalar.
KEEP_UPPER = {
    "FK", "SK", "KK", "TED", "MCT", "BB", "İBB", "GSK", "FB",
    "AEK", "ASVEL", "BMW", "CSKA", "LASK", "LDLC", "PAOK", "SAP",
}
# Türkçe kurallarla yanlış küçülen yabancı sözcükler (büyük I noktasız ı olurdu: "Technıc").
WORD_OVERRIDES = {"TECHNIC": "Technic", "CHOBANI": "Chobani", "CHOBANİ": "Chobani"}
# Ad içinde küçük kalan bağlaçlar (ilk sözcük değilse).
TR_SMALL_WORDS = {"VE": "ve"}
EN_SMALL_WORDS = {"and", "of", "the", "de", "des", "du", "la", "le", "di", "del", "der", "ir"}
_CORPORATE_SUFFIX = re.compile(r"\s+A\.\s?Ş\.?$", re.IGNORECASE)
_DOTTED_ACRONYM = re.compile(r"(?:[^\W\d_]\.)+[^\W\d_]?")  # G.O.G.


def tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def fold(text: str) -> str:
    """Karşılaştırma için: küçük harf ve aksansız ASCII (Çaykur Rizespor -> caykur rizespor)."""
    lowered = tr_lower(text).replace("ı", "i")
    decomposed = unicodedata.normalize("NFKD", lowered)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _capitalize(word: str) -> str:
    lower = tr_lower(word)
    return tr_upper(lower[:1]) + lower[1:]


def _title_token(token: str) -> str:
    if token in WORD_OVERRIDES:
        return WORD_OVERRIDES[token]
    if token in KEEP_UPPER or _DOTTED_ACRONYM.fullmatch(token) or any(ch.isdigit() for ch in token):
        return token
    parts = re.split(r"([-/'])", token)
    return "".join(part if part in {"-", "/", "'"} else _capitalize(part) for part in parts)


def display_name(raw: str) -> str:
    """"KASIMPAŞA A.Ş." -> "Kasımpaşa"; zaten karışık harfli adları olduğu gibi bırakır."""
    text = _CORPORATE_SUFFIX.sub("", " ".join((raw or "").split()))
    if not text or text != tr_upper(text):
        return text
    tokens = text.split(" ")
    return " ".join(
        TR_SMALL_WORDS[token] if i and token in TR_SMALL_WORDS else _title_token(token) for i, token in enumerate(tokens)
    )


def _english_token(token: str, first: bool) -> str:
    if token in KEEP_UPPER or _DOTTED_ACRONYM.fullmatch(token) or any(ch.isdigit() for ch in token):
        return token
    if not first and token.lower() in EN_SMALL_WORDS:
        return token.lower()
    parts = re.split(r"([-/'])", token)
    return "".join(part if part in {"-", "/", "'"} else part[:1].upper() + part[1:].lower() for part in parts)


def english_title(raw: str) -> str:
    """İngilizce büyük harfli adlar (ör. EuroLeague salonları) için başlık biçimi.

    str.title() kısaltmaları ("Bmw") ve bağlaçları ("Peace And Friendship") bozar; burada korunur.
    """
    text = " ".join((raw or "").split())
    if not text or text != text.upper():
        return text
    return " ".join(_english_token(token, i == 0) for i, token in enumerate(text.split(" ")))


# Rakipler taraftarın kullandığı kısa adla yazılır (resmî/ticari unvan, İngilizce kısaltma yerine).
# Anahtarlar fold() ile karşılaştırılır; büyük harfli ve aksansız yazımlar da eşleşir.
FAN_NAMES = {
    "Gaziantep Futbol Kulübü": "Gaziantep FK",
    "Eskişehirspor Kulübü": "Eskişehirspor",
    "Muş Spor Kulübü": "Muşspor",
    "Erzincan Futbol Yatırımları": "Erzincanspor",
    "Amed Sportif Faaliyetler": "Amedspor",
    "Bayern Munich": "Bayern Münih",
    "Bayern München": "Bayern Münih",
    "AEK Athens": "AEK",
    "Atleti": "Atletico Madrid",
    "Lask": "LASK",
    "Hapoel TLV": "Hapoel Tel Aviv",
    "H. Beer-Sheva": "Hapoel Beer-Sheva",
}
# Aynı kısa ad iki branşta farklı kulübü gösterir (UEFA'da "Paris" PSG, EuroLeague'de Paris Basketball).
SPORT_FAN_NAMES = {
    "basketball": {"Paris": "Paris Basketball", "Maccabi": "Maccabi Tel Aviv"},
    "football": {"Paris": "Paris Saint-Germain"},
}
_FAN_NAMES = {fold(raw): name for raw, name in FAN_NAMES.items()}
_SPORT_FAN_NAMES = {sport: {fold(raw): name for raw, name in names.items()} for sport, names in SPORT_FAN_NAMES.items()}


def fan_name(name: str, sport: str | None = None) -> str:
    """Bilinen resmî/kısaltılmış rakip adlarını taraftar biçimine çevirir; diğerleri olduğu gibi kalır."""
    key = fold(" ".join((name or "").split()))
    if sport is not None and key in _SPORT_FAN_NAMES.get(sport, {}):
        return _SPORT_FAN_NAMES[sport][key]
    return _FAN_NAMES.get(key, name)


def join_parts(*parts: str) -> str:
    return ", ".join(part for part in parts if part)


# Aynı salon/stadyum kaynaklara göre farklı yazılır (İngilizce, şehirsiz, eski sponsor adı); takvimde tek,
# Türkçe şehir adlı biçim kullanılır. Anahtarlar fold() ile karşılaştırılır; şehirsiz yazım da eşleşir.
# Kulüp adı geçen tesisler club.py'dedir (motor kulüp adlarını yalnızca orada tutar).
VENUE_ALIASES: dict[str, tuple[str, ...]] = {
    "Ülker Spor ve Etkinlik Salonu, İstanbul": ("Ulker Sports and Event Hall", "Ülker Spor ve Etkinlik Salonu"),
    "Turkcell Basketbol Gelişim Merkezi, İstanbul": (
        "Turkcell Basketball Development Center", "Turkcell Basketbol Gelişim Merkezi",
    ),
    "Ali Sami Yen Spor Kompleksi Rams Park, İstanbul": ("Ali Sami Yen Spor Kompleksi", "Rams Park"),
    "Recep Tayyip Erdoğan Stadyumu, İstanbul": ("Recep Tayyip Erdoğan Stadyumu",),
    "Sinan Erdem Spor Salonu, İstanbul": ("Sinan Erdem Spor Salonu", "Sinan Erdem Dome"),
    # TFF maç sayfası tesis adını kısaltır ya da şehri yazmaz (ör. "... Yaşam M.", "Çaykur Didi").
    "Başakşehir Fatih Terim Stadyumu, İstanbul": ("Başakşehir Fatih Terim",),
    "Çaykur Didi Stadyumu, Rize": ("Çaykur Didi",),
    "Diyarbakır Stadyumu, Diyarbakır": ("Diyarbakır Stadyumu",),
    "Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam Merkezi, İzmir": (
        "Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam M.", "Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam Merkezi",
    ),
    "Kazım Karabekir Stadyumu, Erzurum": ("Erzurum Kazım Karabekir", "Kazım Karabekir Stadyumu"),
    "Samsun Yeni 19 Mayıs Stadyumu, Samsun": ("Samsun Yeni 19 Mayıs",),
    "BMW Park, Münih": ("BMW Park",),
    "SAP Garden, Münih": ("SAP Garden",),
    "Accor Arena, Paris": ("Accor Arena",),
    "Adidas Arena, Paris": ("Adidas Arena",),
    "Aleksandar Nikolić Salonu, Belgrad": ("Aleksandar Nikolic Hall", "Aleksandar Nikolić Hall"),
    "Belgrad Arena, Belgrad": ("Belgrade Arena",),
    "Arena 8888, Sofya": ("Arena 8888 Sofia",),
    "Buesa Arena, Vitoria-Gasteiz": ("Buesa Arena",),
    "Coca-Cola Arena, Dubai": ("Coca-Cola Arena",),
    "LDLC Arena, Lyon": ("LDLC Arena",),
    "Astroballe, Villeurbanne": ("Astroballe",),
    "Movistar Arena, Madrid": ("Movistar Arena",),
    "Paladozza, Bologna": ("Paladozza",),
    "Virtus Arena, Bologna": ("Virtus Arena",),
    "Palau Blaugrana, Barselona": ("Palau Blaugrana",),
    "Barış ve Dostluk Stadyumu, Pire": ("Peace and Friendship Stadium",),
    "Roig Arena, Valensiya": ("Roig Arena",),
    "Sunel Arena, Atina": ("Sunel Arena",),  # AEK'in Ano Liosia salonu; Olympiacos 2026'da geçici olarak burada
    "Telekom Center, Atina": ("Telekom Center Athens",),
    "Unipol Forum, Milano": ("Unipol Forum",),
    "Unipol Hall, Bologna": ("Unipol Hall",),  # BolognaFiere
    "Žalgirio Arena, Kaunas": ("Zalgirio Arena", "Žalgirio Arena"),
    "Spyros Kyprianou Spor Merkezi, Limasol": ("Spyros Kyprianou Athletic Center",),
}
_ISTANBUL = re.compile(r"\bIstanbul\b")


def venue_index(aliases: dict[str, tuple[str, ...]]) -> dict[str, str]:
    return {fold(name): canonical for canonical, names in aliases.items() for name in (canonical, *names)}


def canonical_venue(raw: str, index: dict[str, str]) -> str:
    """Tanınan tesisleri tek biçime çevirir; "Istanbul" her durumda "İstanbul" yazılır."""
    venue = " ".join((raw or "").split())
    if not venue:
        return venue
    found = index.get(fold(venue)) or index.get(fold(venue.split(", ", 1)[0]))
    return found or _ISTANBUL.sub("İstanbul", venue)
