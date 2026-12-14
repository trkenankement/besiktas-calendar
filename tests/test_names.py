import pytest

from club_calendar.names import display_name, english_title, fold, join_parts


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BEŞİKTAŞ A.Ş.", "Beşiktaş"),
        ("GAZİANTEP FUTBOL KULÜBÜ A.Ş.", "Gaziantep Futbol Kulübü"),
        ("İSTANBUL BAŞAKŞEHİR FK", "İstanbul Başakşehir FK"),
        ("ÇAYKUR RİZESPOR A.Ş.", "Çaykur Rizespor"),
        ("AMED SPORTİF FAALİYETLER", "Amed Sportif Faaliyetler"),
        ("1923 AFYONKARAHİSAR SPOR KULÜBÜ", "1923 Afyonkarahisar Spor Kulübü"),
        ("GALATASARAY MCT TECHNIC", "Galatasaray MCT Technic"),
        ("PİZZABULLS BORDO BANDIRMA", "Pizzabulls Bordo Bandırma"),
        ("IĞDIR", "Iğdır"),
        ("İSTANBUL", "İstanbul"),
        ("Turkcell Basketbol Gelişim Merkezi", "Turkcell Basketbol Gelişim Merkezi"),
        ("Real Madrid", "Real Madrid"),
        ("", ""),
    ],
)
def test_display_name(raw, expected):
    assert display_name(raw) == expected


def test_display_name_keeps_dotted_abbreviations():
    assert display_name("GAZİEMİR G.O.G. SPOR YAT. A.Ş.") == "Gaziemir G.O.G. Spor Yat."






def test_fold_removes_turkish_accents():
    assert fold("ÇAĞRI ÖZŞİŞLİ ıİ") == "cagri ozsisli ii"


def test_english_title_only_touches_all_caps():
    assert english_title("TURKCELL BASKETBALL DEVELOPMENT CENTER") == "Turkcell Basketball Development Center"
    assert english_title("Buesa Arena") == "Buesa Arena"


def test_join_parts_skips_empty_values():
    assert join_parts("Stadyum", "", "Şehir") == "Stadyum, Şehir"
    assert join_parts("", "") == ""


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CHOBANİ STADYUMU FB ŞÜKRÜ SARACOĞLU SPOR KOMPLEKSİ", "Chobani Stadyumu FB Şükrü Saracoğlu Spor Kompleksi"),
        ("ISONEM PARK GÜRSEL AKSEL SPOR VE SAĞLIKLI YAŞAM M.", "Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam M."),
        ("BMW PARK", "BMW Park"),
        ("LDLC ASVEL", "LDLC ASVEL"),
        ("AEK", "AEK"),
    ],
)
def test_display_name_keeps_acronyms_foreign_words_and_lowercase_ve(raw, expected):
    assert display_name(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BMW PARK", "BMW Park"),
        ("SAP GARDEN", "SAP Garden"),
        ("LDLC ARENA", "LDLC Arena"),
        ("PEACE AND FRIENDSHIP STADIUM", "Peace and Friendship Stadium"),
        ("ULKER SPORTS AND EVENT HALL", "Ulker Sports and Event Hall"),
        ("THE ARENA OF THE CITY", "The Arena of the City"),
        ("RHEIN-NECKAR-ARENA", "Rhein-Neckar-Arena"),
        ("ARENA 8888 SOFIA", "Arena 8888 Sofia"),
    ],
)
def test_english_title_keeps_acronyms_and_small_words(raw, expected):
    assert english_title(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Ulker Sports And Event Hall", "Ülker Spor ve Etkinlik Salonu, İstanbul"),
        ("Ülker Spor ve Etkinlik Salonu, İstanbul", "Ülker Spor ve Etkinlik Salonu, İstanbul"),
        ("Bmw Park", "BMW Park, Münih"),
        ("BMW Park", "BMW Park, Münih"),
        ("Sap Garden", "SAP Garden, Münih"),
        ("Chobanı Stadyumu Fb Şükrü Saracoğlu Spor Kompleksi", "Chobani Stadyumu Fenerbahçe Şükrü Saracoğlu, İstanbul"),
        ("Fenerbahçe Şükrü Saracoğlu Spor Kompleksi, Istanbul", "Chobani Stadyumu Fenerbahçe Şükrü Saracoğlu, İstanbul"),
        ("Beşiktaş Stadium, Istanbul", "Beşiktaş Park, İstanbul"),
        ("Turkcell Basketball Development Center", "Turkcell Basketbol Gelişim Merkezi, İstanbul"),
        ("Ali Sami Yen Spor Kompleksi, Istanbul", "Ali Sami Yen Spor Kompleksi Rams Park, İstanbul"),
        ("Esenyurt Necmi Kadıoğlu Stadı, Istanbul", "Esenyurt Necmi Kadıoğlu Stadı, İstanbul"),
        # TFF'nin kısalttığı ya da şehirsiz yazdığı stadyumlar (yayımlanmış takvimlerdeki LOCATION değerleri)
        ("Başakşehir Fatih Terim, İstanbul", "Başakşehir Fatih Terim Stadyumu, İstanbul"),
        ("Çaykur Didi", "Çaykur Didi Stadyumu, Rize"),
        ("ÇAYKUR DİDİ", "Çaykur Didi Stadyumu, Rize"),
        ("Diyarbakır Stadyumu", "Diyarbakır Stadyumu, Diyarbakır"),
        ("Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam M.", "Isonem Park Gürsel Aksel Spor ve Sağlıklı Yaşam Merkezi, İzmir"),
        ("Erzurum Kazım Karabekir", "Kazım Karabekir Stadyumu, Erzurum"),
        ("Samsun Yeni 19 Mayıs, Samsun", "Samsun Yeni 19 Mayıs Stadyumu, Samsun"),
        ("Sunel Arena", "Sunel Arena, Atina"),
        ("Unipol Hall", "Unipol Hall, Bologna"),
        ("Unipol Forum", "Unipol Forum, Milano"),
        ("Celtic Park, Glasgow", "Celtic Park, Glasgow"),
        ("", ""),
    ],
)
def test_the_same_venue_gets_one_turkish_name_with_its_city(raw, expected):
    from club_calendar.club import canonical_venue

    assert canonical_venue(raw) == expected
    assert canonical_venue(expected) == expected  # kararlı: önceki takvimden okunan ad değişmez


def test_build_publishes_canonical_venues():
    from datetime import datetime

    from club_calendar.build import unique
    from club_calendar.models import BASKETBALL, TURKEY_TZ, Match

    match = Match(
        source="euroleague", source_id="E1", sport=BASKETBALL, competition="EuroLeague", round_label="",
        start=datetime(2026, 10, 1, 20, 0, tzinfo=TURKEY_TZ), home="Real Madrid", away="Rakip", venue="Movistar Arena",
    )
    (published,) = unique([match])
    assert published.venue == "Movistar Arena, Madrid"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Gaziantep Futbol Kulübü", "Gaziantep FK"),
        ("GAZİANTEP FUTBOL KULÜBÜ", "Gaziantep FK"),
        ("Eskişehirspor Kulübü", "Eskişehirspor"),
        ("Muş Spor Kulübü", "Muşspor"),
        ("Erzincan Futbol Yatırımları", "Erzincanspor"),
        ("Amed Sportif Faaliyetler", "Amedspor"),
        ("Bayern Munich", "Bayern Münih"),
        ("AEK Athens", "AEK"),
        ("Atleti", "Atletico Madrid"),
        ("Lask", "LASK"),
        ("Hapoel TLV", "Hapoel Tel Aviv"),
        ("H. Beer-Sheva", "Hapoel Beer-Sheva"),
        ("Real Madrid", "Real Madrid"),
        ("Paris", "Paris"),  # branş bilinmeden belirsiz: dokunulmaz
        ("Maccabi", "Maccabi"),
    ],
)
def test_fan_names_for_official_and_abbreviated_opponents(raw, expected):
    from club_calendar.names import fan_name

    assert fan_name(display_name(raw)) == expected


def test_sport_specific_fan_names_do_not_cross_sports():
    from club_calendar.names import fan_name

    assert fan_name("Paris", "basketball") == "Paris Basketball"
    assert fan_name("Paris", "football") == "Paris Saint-Germain"
    assert fan_name("Maccabi", "basketball") == "Maccabi Tel Aviv"
    assert fan_name("Maccabi", "football") == "Maccabi"
    assert fan_name("Gaziantep Futbol Kulübü", "football") == "Gaziantep FK"


def test_opponents_get_fan_names_but_clubs_keep_their_canonical_names():
    from club_calendar.club import get_club

    besiktas = get_club("besiktas")
    assert besiktas.team_name("AMED SPORTİF FAALİYETLER") == "Amedspor"
    assert besiktas.team_name("Fenerbahce Beko") == "Fenerbahçe"


def test_league_history_treats_fan_and_official_names_as_the_same_team():
    from datetime import date

    from club_calendar.models import FOOTBALL, Match
    from club_calendar.providers._league_history import same_teams

    old = Match(
        source="tff", source_id="1", sport=FOOTBALL, competition="Trendyol Süper Lig", round_label="1. Hafta",
        start=date(2026, 9, 1), home="Amed Sportif Faaliyetler", away="Beşiktaş",
    )
    assert same_teams(old, "Amedspor", "Beşiktaş")
    assert same_teams(old, "AMED SPORTİF FAALİYETLER", "Beşiktaş")


def test_build_publishes_fan_names_by_sport():
    from datetime import datetime

    from club_calendar.build import unique
    from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match

    start = datetime(2026, 10, 1, 20, 0, tzinfo=TURKEY_TZ)
    basketball = Match(source="euroleague", source_id="E1", sport=BASKETBALL, competition="EuroLeague",
                       round_label="", start=start, home="Paris", away="Beşiktaş")
    football = Match(source="uefa", source_id="1", sport=FOOTBALL, competition="UEFA", round_label="",
                     start=start, home="Paris", away="Beşiktaş")
    assert {(m.sport, m.home) for m in unique([basketball, football])} == {
        (BASKETBALL, "Paris Basketball"), (FOOTBALL, "Paris Saint-Germain"),
    }
