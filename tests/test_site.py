import re
from datetime import date, datetime, timedelta

import pytest
from helpers import BESIKTAS

from club_calendar.club import CLUBS
from club_calendar.donate import ANCHOR
from club_calendar.feeds import feeds_for
from club_calendar.models import BASKETBALL, FOOTBALL, TURKEY_TZ, Match
from club_calendar.site import CSS, SCRIPT, UPCOMING_LIMIT, format_when, render_index, upcoming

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
    assert format_when(match(1, at(20, 20))) == "Pazar 20.09.2026 · 20:00"
    assert format_when(match(2, date(2026, 10, 31))) == "Cumartesi 31.10.2026 · saat belli değil"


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
        'Saati henüz açıklanmayan maçlar takviminizde "tüm gün" olarak görünür; '
        "saat belli olunca kendiliğinden güncellenir." in html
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


@pytest.mark.parametrize("club", list(CLUBS.values()), ids=list(CLUBS))
def test_each_feed_card_states_its_coverage_derived_from_the_club_profile(club):
    html = render_index([], NOW, club)
    football, basketball = "Süper Lig, Türkiye Kupası, Süper Kupa ve UEFA kupaları", (
        "Süper Lig, kupalar ve EuroLeague/EuroCup" if club.euroleague_code else "Süper Lig ve kupalar; Avrupa maçları henüz yok"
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
