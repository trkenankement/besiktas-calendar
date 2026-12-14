import re
import struct
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from helpers import BESIKTAS

from club_calendar.club import CLUBS, Theme
from club_calendar.donate import ANCHOR
from club_calendar.feeds import feeds_for
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match
from club_calendar.site import (
    CSS,
    FAVICON,
    OG_IMAGE,
    SCRIPT,
    UPCOMING_LIMIT,
    format_when,
    page_style,
    render_index,
    upcoming,
)

NOW = datetime(2026, 9, 20, 15, 0, tzinfo=TURKEY_TZ)


def match(source_id, start, *, sport=FOOTBALL, home="Beşiktaş", away="Rakip", **extra):
    return Match(
        source="tff",
        source_id=str(source_id),
        sport=sport,
        competition="Trendyol Süper Lig",
        round_label="7. Hafta",
        start=start,
        home=home,
        away=away,
        **extra,
    )


def at(day, hour, minute=0):
    return datetime(2026, 9, day, hour, minute, tzinfo=TURKEY_TZ)


def test_upcoming_drops_finished_matches_but_keeps_unfinished_and_all_day_ones():
    finished = match(1, at(20, 12))  # 14:15'te bitti
    tonight = match(2, at(20, 20))
    all_day_today = match(3, date(2026, 9, 20))
    all_day_yesterday = match(4, date(2026, 9, 19))
    tomorrow = match(5, at(21, 19))

    result = upcoming([tomorrow, finished, all_day_yesterday, tonight, all_day_today], NOW)

    assert [m.source_id for m in result] == ["3", "2", "5"]


def test_a_match_in_progress_still_counts_as_upcoming():
    in_progress = match(1, at(20, 14))  # 16:15'e kadar sürer
    assert upcoming([in_progress], NOW) == [in_progress]


def test_upcoming_is_limited():
    matches = [match(i, at(21, 12) + timedelta(days=i)) for i in range(UPCOMING_LIMIT + 5)]
    result = upcoming(matches, NOW)
    assert len(result) == UPCOMING_LIMIT
    assert result == sorted(result, key=lambda m: m.sort_key)


def test_format_when_uses_turkish_weekdays_and_flags_unknown_times():
    assert format_when(match(1, at(20, 20))) == "20 Eylül Pazar · 20:00"
    assert format_when(match(2, date(2026, 10, 31))) == "31 Ekim Cumartesi · gün ve saat kesinleşmedi"
    assert format_when(match(3, datetime(2026, 12, 10, 23, 0, tzinfo=TURKEY_TZ))) == "10 Aralık Perşembe · 23:00"
    assert format_when(match(4, datetime(2027, 2, 1, 1, 30, tzinfo=TURKEY_TZ))) == "1 Şubat Pazartesi · 01:30"


def test_index_lists_feeds_matches_and_source_information():
    html = render_index(
        [match(1, at(20, 20), home="Amed Sportif Faaliyetler", away="Beşiktaş", venue="Diyarbakır Stadyumu, Diyarbakır")],
        NOW,
        BESIKTAS,
    )
    for filename in ("besiktas-all.ics", "besiktas-football.ics", "besiktas-basketball.ics"):
        assert f'data-feed="{filename}"' in html
    assert "Amed Sportif Faaliyetler - Beşiktaş" in html
    assert '<div class="teams"><span aria-hidden="true">\u26bd</span> Amed Sportif' in html
    assert "Diyarbakır Stadyumu, Diyarbakır" in html
    assert "last_check.txt" in html
    assert '<html lang="tr">' in html


def test_each_feed_has_named_primary_buttons_a_row_of_alternatives_and_a_download_link():
    html = render_index([], NOW, BESIKTAS)
    cards = re.findall(r'<section class="feed" id="[a-z]+"><h3>.*?</section>', html, re.DOTALL)
    assert len(cards) == 3  # bağış bölümünün kimliği ve <h3>'ü yok
    for card, kind in zip(cards, ("all", "football", "basketball"), strict=True):
        assert f'<section class="feed" id="{kind}">' in card  # README düğmeleri bu bölümlere bağlanır
        filename = f"besiktas-{kind}.ics"
        assert f'<a class="btn for-apple" data-feed="{filename}" href="{filename}">Apple Takvim\'e ekle</a>' in card
        assert f'class="btn for-google" data-google="{filename}"' in card and "Google Takvim'e ekle</a>" in card
        assert "Takvime abone ol" not in card  # düğmeler hedefini söyler
        assert '<p class="alt"><span>Başka bir takvim mi kullanıyorsunuz?</span>' in card
        assert ">Google</a> · <a " in card and ">Apple</a> · <a " in card and ">Outlook</a> · <button " in card
        assert f'<a data-outlook="{filename}" data-name="' in card and 'aria-label="Outlook\'a ekle"' in card
        assert f'<button type="button" class="link" data-copy="{filename}" data-status="copied-{kind}">Bağlantıyı kopyala</button>' in card
        assert f'<span class="status" id="copied-{kind}" role="status" aria-live="polite"></span>' in card
        assert f'<a class="dl" href="{filename}" download>.ics indir</a>' in card


def test_apple_and_google_parts_are_tagged_so_each_device_sees_only_its_own():
    html = render_index([], NOW, BESIKTAS)
    assert html.count('class="btn for-apple" data-feed=') == 3
    assert html.count('class="btn for-google" data-google=') == 3
    assert html.count('<li class="for-apple">') == 1 and html.count('<li class="for-google">') == 1
    assert '[data-platform="android"] .for-apple,[data-platform="apple"] .for-google{display:none}' in CSS
    # indirme bağlantısı ve adres kutusu her cihazda görünür kalır
    assert html.count('<a class="dl" href=') == 3 and html.count("<code data-url=") == 3


def test_script_detects_apple_and_android_and_leaves_both_buttons_on_computers():
    assert "/iPhone|iPad|iPod/.test(ua)" in SCRIPT and "/Android/.test(ua)" in SCRIPT
    assert "navigator.maxTouchPoints > 1" in SCRIPT  # iPadOS masaüstü tarayıcı kimliğiyle gelir
    assert "document.documentElement.dataset.platform = platform" in SCRIPT
    assert "Takvime abone ol" not in SCRIPT  # düğme etiketleri cihaza göre genelleştirilmez


def test_only_the_all_matches_feed_is_recommended_and_the_page_says_to_pick_one():
    html = render_index([], NOW, BESIKTAS)
    assert html.count('<span class="badge">Önerilen</span>') == 1
    assert '<h3>Tüm maçlar <span class="badge">Önerilen</span></h3>' in html
    assert 'Yalnızca birini seçin; "Tüm maçlar" futbol ve basketbolu birlikte içerir.' in html


def test_script_builds_outlook_links_and_copies_the_feed_address():
    assert "'https://outlook.live.com/calendar/0/addfromweb?url=' + encodeURIComponent(url.href)" in SCRIPT
    assert "'&name=' + encodeURIComponent(a.dataset.name)" in SCRIPT
    assert "navigator.clipboard.writeText(text)" in SCRIPT
    assert "querySelectorAll('[data-copy]')" in SCRIPT and "getElementById('copy-address')" in SCRIPT


def test_page_explains_android_outlook_notifications_and_unknown_kickoff_times():
    html = render_index([], NOW, BESIKTAS)
    assert "Android:</strong> Düğme Google Takvim'i tarayıcıda açar, \"Ekle\"ye dokunun." in html
    assert "Masaüstü sitesi" in html and "\"Senkronize et\"i açın" in html
    assert "outlook.office.com/calendar/0/addfromweb?url=…" in html  # iş ve okul hesapları
    assert "Bildirim almak için:</strong> iPhone'da Ayarlar &gt; Takvim &gt; Varsayılan Uyarı Saatleri" in html
    assert "yalnızca bir kez ekler" in html  # .ics indirmek abonelik değildir
    assert (
        'Günü ve saati henüz kesinleşmeyen maçlar takviminizde tahmini bir günde "tüm gün" olarak görünür; '
        "kesinleşince kendiliğinden güncellenir." in html
    )


def test_match_list_marks_basketball_games_with_their_own_icon():
    html = render_index([match(1, at(21, 20), sport=BASKETBALL, away="Rakip Basket")], NOW, BESIKTAS)
    assert '<span aria-hidden="true">\U0001f3c0</span> Beşiktaş - Rakip Basket' in html


def test_index_escapes_team_names():
    html = render_index([match(1, at(20, 20), away="<script>alert(1)</script>")], NOW, BESIKTAS)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_index_without_upcoming_matches_says_so():
    html = render_index([match(1, at(1, 20))], NOW, BESIKTAS)
    assert "Yaklaşan maç bulunamadı." in html


def test_index_has_social_preview_and_accessibility_basics():
    html = render_index([], NOW, BESIKTAS)
    assert '<meta property="og:title" content="Beşiktaş Maç Takvimi">' in html
    assert '<meta property="og:locale" content="tr_TR">' in html
    assert '<html lang="tr">' in html
    assert html.count("<h1>") == 1  # tek ana başlık
    assert '<meta name="viewport" content="width=device-width,initial-scale=1">' in html


def test_index_is_deterministic_for_the_same_input():
    matches = [match(1, at(20, 20)), match(2, at(25, 20), sport=BASKETBALL)]
    assert render_index(matches, NOW, BESIKTAS) == render_index(matches, NOW, BESIKTAS)


def test_last_check_time_is_read_as_iso_8601_without_a_hard_coded_offset():
    from club_calendar.site import SCRIPT, _csp_hash, content_security_policy

    assert "new Date(text.trim())" in SCRIPT
    assert "- 3" not in SCRIPT and "UTC+3" not in SCRIPT
    assert _csp_hash(SCRIPT) in content_security_policy(page_style(BESIKTAS))


@pytest.mark.parametrize("club", list(CLUBS.values()), ids=list(CLUBS))
def test_each_feed_card_states_its_coverage_derived_from_the_club_profile(club):
    html = render_index([], NOW, club)
    football, basketball = "Süper Lig, Türkiye Kupası, Süper Kupa ve UEFA kupaları", (
        "Süper Lig, kupalar ve EuroLeague/EuroCup" if club.euroleague_code else "Süper Lig ve kupalar; FIBA Avrupa maçları bu takvimde yok"
    )
    all_feed, football_feed, basketball_feed = feeds_for(club)
    assert all_feed.coverage == f"Futbol: {football}. Basketbol: {basketball}"
    assert football_feed.coverage == f"Futbol: {football}"
    assert basketball_feed.coverage == f"Basketbol: {basketball}"
    for feed in (all_feed, football_feed, basketball_feed):
        assert f'<p class="coverage">{feed.coverage}.</p>' in html
        assert feed.calendar_description == f"{feed.description}. {feed.coverage}."


@pytest.mark.parametrize("club", list(CLUBS.values()), ids=list(CLUBS))
def test_page_says_it_is_an_unofficial_fan_project(club):
    html = render_index([], NOW, club)
    assert '<h1>' in html and '<p class="subtitle">Resmî olmayan taraftar takvimi</p>' in html
    organisations = "TFF, UEFA, EuroLeague ve TBF" if club.euroleague_code else "TFF, UEFA ve TBF"
    assert (
        f"Bu site bağımsız bir taraftar projesidir; {club.name}, {organisations} ile resmî bir bağlantısı yoktur." in html
    )
    assert html.count("<img") == 1  # yalnızca bağış QR'ı: arma ya da logo yok


def test_script_opens_the_donation_section_when_its_anchor_is_linked():
    assert f"location.hash === '#{ANCHOR}'" in SCRIPT and "donate.open = true" in SCRIPT


# --- Kulüp rengi, karşıtlık ve paylaşım etiketleri --------------------------------------------

ROOT = Path(__file__).resolve().parents[1]
every_club = pytest.mark.parametrize("club", list(CLUBS.values()), ids=list(CLUBS))


def contrast(foreground: str, background: str) -> float:
    """WCAG 2.x karşıtlık oranı."""

    def luminance(colour: str) -> float:
        channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette(css: str, dark: bool) -> dict[str, str]:
    """Stildeki :root değişkenleri (koyu temada @media bloklarındaki değerler üstüne yazılır)."""
    values: dict[str, str] = {}
    for media, body in re.findall(r"(@media \(prefers-color-scheme:dark\)\{)?:root\{([^}]*)\}", css):
        if media and not dark:
            continue
        for name, colour in re.findall(r"--([a-z0-9-]+):#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})\b", body):
            values[name] = "#" + (colour if len(colour) == 6 else "".join(c * 2 for c in colour))
    return values


@every_club
@pytest.mark.parametrize("dark", [False, True], ids=["açık", "koyu"])
def test_text_and_buttons_have_at_least_4_5_to_1_contrast(club, dark):
    colours = palette(page_style(club), dark)
    assert contrast(colours["btn-fg"], colours["btn-bg"]) >= 4.5  # düğme metni
    for text in ("fg", "muted", "warn"):
        for background in ("bg", "card"):
            assert contrast(colours[text], colours[background]) >= 4.5, (text, background)


@every_club
def test_club_colour_is_used_for_buttons_top_border_and_theme_colour_only(club):
    html = render_index([], NOW, club)
    style = page_style(club)
    assert f'<meta name="theme-color" content="{club.theme.accent}">' in html
    assert f"--btn-bg:{club.theme.accent};--btn-fg:{club.theme.on_accent}" in style
    assert f"--btn-bg:{club.theme.dark_accent};--btn-fg:{club.theme.dark_on_accent}" in style
    assert "border-top:6px solid var(--btn-bg)" in CSS
    assert set(re.findall(r"var\(--(btn-bg|accent-2)\)", CSS)) == {"btn-bg", "accent-2"}
    assert f"<style>{style}</style>" in html


@pytest.mark.parametrize("value", ["#fff", "#ffffff", "red", "#FFFFFF;}body{x:1", "url(x)"])
def test_theme_colours_must_be_plain_uppercase_hex(value):
    with pytest.raises(ValueError, match="RRGGBB"):
        Theme(value, "#FFFFFF", "#FFFFFF", "#FFFFFF", "#000000")


@every_club
def test_page_has_canonical_share_tags_and_an_inline_favicon(club):
    html = render_index([], NOW, club)
    assert club.pages_url.startswith("https://") and club.pages_url.endswith(f"/{club.key}-calendar/")
    assert f'<link rel="canonical" href="{club.pages_url}">' in html
    assert f'<meta property="og:url" content="{club.pages_url}">' in html
    assert f'<meta property="og:image" content="{club.pages_url}{OG_IMAGE}">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html
    assert f'<meta property="og:description" content="{club.name} erkek futbol' in html
    assert f'<link rel="icon" href="{FAVICON}">' in html
    assert FAVICON.startswith("data:image/svg+xml,") and '"' not in FAVICON and "<" not in FAVICON


def test_share_image_is_committed_at_the_size_the_page_announces():
    data = (ROOT / "docs" / OG_IMAGE).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    assert struct.unpack(">II", data[16:24]) == (1200, 630)


def test_cards_come_right_after_the_intro_and_the_how_to_is_folded_below_them():
    html = render_index([], NOW, BESIKTAS)
    assert html.index('<section class="feed" id="all">') < html.index('<details class="howto" id="nasil">')
    assert html.index('<details class="howto" id="nasil">') < html.index("<h2>Sıradaki maçlar</h2>")
    assert "<summary>Nasıl abone olunur?</summary>" in html
    assert "if (platform === 'android') document.getElementById('nasil').open = true" in SCRIPT


def test_times_are_labelled_as_turkish_time():
    html = render_index([match(1, at(21, 20))], NOW, BESIKTAS)
    assert html.index('<p class="muted">Saatler Türkiye saatidir (TSİ).</p>') < html.index('<ul class="matches">')


def test_focus_is_visible_and_tap_targets_are_at_least_44px():
    assert "button:focus-visible,a:focus-visible{outline:3px solid currentColor;outline-offset:2px}" in CSS
    assert ".btn:focus-visible{outline-color:var(--fg)}" in CSS  # dışa taşan çizgi sayfa zemininde de görünsün
    assert "min-height:44px" in CSS.split(".btn{", 1)[1].split("}", 1)[0]
    assert ".alt a,.alt button,a.dl{display:inline-flex;align-items:center;min-height:44px}" in CSS
    html = render_index([], NOW, BESIKTAS)
    assert html.count('<a class="dl" href=') == 3  # .ics indir bağlantıları da bu kurala girer
    assert 'id="copy-address-status" role="status" aria-live="polite"' in html
