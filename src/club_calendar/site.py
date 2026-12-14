"""Web sitesinin (GitHub Pages) ana sayfası: abonelik bağlantıları ve sıradaki maçlar."""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime
from html import escape
from urllib.parse import quote

from .club import Club
from .donate import ANCHOR, NETWORK_NAME, QR_FILENAME, USDT_ADDRESS
from .feeds import feeds_for
from .ics import SPORT_ICONS
from .models import MATCH_DURATION, SPORT_LABELS, TURKEY_TZ, Match
from .stats import RepoStats

UPCOMING_LIMIT = 10
MAINTAINER = "trkenankement"  # projeyi yürüten GitHub hesabı (üç depoda aynı)
MAINTAINER_URL = f"https://github.com/{MAINTAINER}"
STALE_AFTER_HOURS = 36  # son kontrol bundan eskiyse sayfa "güncel olmayabilir" uyarısı gösterir
WEEKDAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")

CSS = """
:root{--bg:#fff;--fg:#111;--muted:#666;--line:#e3e3e3;--card:#f7f7f7;--btn-bg:#111;--btn-fg:#fff;--warn:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#0e0e0e;--fg:#f2f2f2;--muted:#a0a0a0;--line:#2a2a2a;--card:#171717;--btn-bg:#f2f2f2;--btn-fg:#111;--warn:#ff8a80}}
body{margin:0;border-top:6px solid var(--btn-bg);box-shadow:inset 0 3px var(--accent-2);background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main,footer{max-width:760px;margin:0 auto;padding:32px 16px 0}
footer{padding-bottom:48px;margin-top:1.5rem;border-top:1px solid var(--line)}
details.donate,details.howto{margin-top:1rem}
details>summary{cursor:pointer;font-weight:600}
h1{font-size:1.8rem;margin:0}
.subtitle{margin:0 0 .8rem;color:var(--muted);font-weight:600}
h2{font-size:1.15rem;margin:2rem 0 .6rem}
h3{margin:0;font-size:1.05rem}
a{color:inherit}
.feed{border:1px solid var(--line);background:var(--card);border-radius:12px;padding:14px 16px;margin:10px 0}
.feed p{margin:.15rem 0 .7rem;color:var(--muted)}
.feed .coverage{margin-top:-.4rem;font-size:.9rem}
.btn{display:inline-flex;align-items:center;box-sizing:border-box;min-height:44px;padding:9px 14px;border-radius:10px;background:var(--btn-bg);color:var(--btn-fg);text-decoration:none;font-weight:600}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px}
.badge{display:inline-block;margin-left:.4rem;padding:0 .5rem;border:1px solid currentColor;border-radius:999px;font-size:.75rem;font-weight:600;vertical-align:middle}
.feed .alt{display:flex;flex-wrap:wrap;align-items:center;gap:0 .35rem;margin:.4rem 0 0;font-size:.9rem}
.alt a,.alt button,a.dl{display:inline-flex;align-items:center;min-height:44px}
details>summary{padding:10px 0}
.alt span{margin-right:.2rem}
button.link{border:0;padding:0;background:none;color:inherit;font:inherit;text-decoration:underline;cursor:pointer}
.status{display:block;min-height:1.2em;font-size:.9rem;font-weight:600}
[data-platform="android"] .for-apple,[data-platform="apple"] .for-google{display:none}
ul.how{margin:.2rem 0 .6rem;padding-left:1.2rem}
.how li{margin:.35rem 0}
button:focus-visible,a:focus-visible{outline:3px solid currentColor;outline-offset:2px}
summary:focus-visible{outline:3px solid currentColor;outline-offset:2px}
.btn:focus-visible{outline-color:var(--fg)}
code{display:block;margin-top:.7rem;padding:8px 10px;border-radius:8px;background:var(--bg);border:1px solid var(--line);font-size:.85rem;word-break:break-all}
ul.matches{list-style:none;margin:0;padding:0}
.matches li{padding:10px 0;border-bottom:1px solid var(--line)}
.when{font-weight:600}
.teams{font-size:1.05rem}
.meta,.muted{color:var(--muted);font-size:.9rem}
.warn{margin:1rem 0;padding:10px 12px;border:1px solid var(--warn);border-radius:10px;color:var(--warn);font-weight:600}
.donate-row{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.donate-row img{width:176px;height:176px;background:#fff;border-radius:8px}
.donate-row div{flex:1;min-width:220px}
button.btn{border:0;font:inherit;font-weight:600;cursor:pointer;margin-top:.7rem}
.feed .note{margin:1rem 0 0;font-size:.9rem}
"""

SCRIPT = """
const ua = navigator.userAgent;
const platform = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) ? 'apple'
  : /Android/.test(ua) ? 'android' : 'other';
document.documentElement.dataset.platform = platform;
if (platform === 'android') document.getElementById('nasil').open = true; // Android'de ek adımlar gerekir
for (const a of document.querySelectorAll('[data-feed]')) {
  const url = new URL(a.dataset.feed, location.href);
  a.href = 'webcal://' + url.host + url.pathname;
}
for (const a of document.querySelectorAll('[data-google]')) {
  const url = new URL(a.dataset.google, location.href);
  a.href = 'https://calendar.google.com/calendar/r?cid=webcal://' + url.host + url.pathname;
}
for (const a of document.querySelectorAll('[data-outlook]')) {
  const url = new URL(a.dataset.outlook, location.href);
  a.href = 'https://outlook.live.com/calendar/0/addfromweb?url=' + encodeURIComponent(url.href) +
    '&name=' + encodeURIComponent(a.dataset.name);
}
for (const c of document.querySelectorAll('[data-url]')) {
  c.textContent = new URL(c.dataset.url, location.href).href;
}
const checked = document.getElementById('checked');
fetch('last_check.txt', { cache: 'no-store' })
  .then(r => (r.ok ? r.text() : Promise.reject(new Error(r.status))))
  .then(text => {
    const when = new Date(text.trim()); // ISO 8601, saat farkı dosyada yazılı
    if (Number.isNaN(when.getTime())) { checked.textContent = text.trim(); return; }
    checked.textContent = when.toLocaleString('tr-TR', {
      timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
    }) + ' (TS\\u0130)';
    const hours = (Date.now() - when.getTime()) / 36e5;
    if (hours > __STALE_AFTER_HOURS__) {
      const warn = document.getElementById('stale');
      warn.textContent = '\\u26a0 Son kontrol ' + Math.floor(hours / 24) + ' g\\u00fcn \\u00f6nce yap\\u0131ld\\u0131; ' +
        'otomatik g\\u00fcncelleme \\u00e7al\\u0131\\u015fm\\u0131yor olabilir, takvim g\\u00fcncel olmayabilir.';
      warn.hidden = false;
    }
  })
  .catch(() => { checked.textContent = 'bilinmiyor'; });
const donate = document.getElementById('__ANCHOR__');
const openDonate = () => { if (location.hash === '#__ANCHOR__') donate.open = true; };
openDonate();
window.addEventListener('hashchange', openDonate);
// The result of a copy is announced in the aria-live element next to the button.
const copyText = (text, status, failure) => {
  status.textContent = '';
  return Promise.resolve()
    .then(() => navigator.clipboard.writeText(text))
    .then(() => { status.textContent = 'Kopyaland\\u0131'; }, () => { status.textContent = failure; });
};
for (const b of document.querySelectorAll('[data-copy]')) {
  b.addEventListener('click', () => copyText(new URL(b.dataset.copy, location.href).href,
    document.getElementById(b.dataset.status), 'Kopyalanamad\\u0131; ba\\u011flant\\u0131y\\u0131 a\\u015fa\\u011f\\u0131dan se\\u00e7ip kopyalay\\u0131n'));
}
const copyButton = document.getElementById('copy-address');
if (copyButton) {
  copyButton.addEventListener('click', () => copyText(document.getElementById('usdt-address').textContent.trim(),
    document.getElementById('copy-address-status'), 'Kopyalanamad\\u0131; adresi se\\u00e7ip kopyalay\\u0131n'));
}
if (location.hostname.endsWith('.github.io')) {
  const owner = location.hostname.split('.')[0];
  const repo = location.pathname.split('/').filter(Boolean)[0];
  if (repo) {
    const link = document.getElementById('repo');
    link.href = 'https://github.com/' + owner + '/' + repo;
    link.hidden = false;
  }
}
""".replace("__STALE_AFTER_HOURS__", str(STALE_AFTER_HOURS)).replace("__ANCHOR__", ANCHOR)


def _csp_hash(inline_source: str) -> str:
    digest = hashlib.sha256(inline_source.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def page_style(club: Club) -> str:
    """Ortak stil ve kulübün vurgu rengi; renkler Theme'de #RRGGBB olarak doğrulanmıştır."""
    theme = club.theme
    return (
        CSS
        + f":root{{--btn-bg:{theme.accent};--btn-fg:{theme.on_accent};--accent-2:{theme.highlight}}}\n"
        + f"@media (prefers-color-scheme:dark){{:root{{--btn-bg:{theme.dark_accent};--btn-fg:{theme.dark_on_accent}}}}}\n"
    )


def content_security_policy(style: str) -> str:
    """Satır içi betik ve stil yalnızca kendi özet değerleriyle çalışır; dışarıdan hiçbir şey yüklenmez."""
    return "; ".join(
        [
            "default-src 'none'",
            f"script-src {_csp_hash(SCRIPT)}",
            f"style-src {_csp_hash(style)}",
            "img-src 'self' data:",  # data: yalnızca satır içi SVG simge (favicon) için
            "connect-src 'self'",
            "base-uri 'none'",
            "form-action 'none'",
        ]
    )


# Satır içi SVG emoji simgesi: ayrı dosya ya da dış kaynak gerektirmez.
FAVICON = "data:image/svg+xml," + quote(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>\U0001f4c5</text></svg>",
    safe="/:=' .",
)
OG_IMAGE = "og.png"  # 1200x630, yalnızca yazı ve kulüp rengi (tools/og_image.py üretir)


def _share_tags(club: Club) -> str:
    """Bağlantı önizlemesi ve canonical; kök adres bilinmiyorsa yalnızca göreli olmayan etiketler atlanır."""
    if not club.pages_url:
        return '<meta name="twitter:card" content="summary">\n'
    url = escape(club.pages_url)
    return (
        f'<link rel="canonical" href="{url}">\n'
        f'<meta property="og:url" content="{url}">\n'
        f'<meta property="og:image" content="{url}{OG_IMAGE}">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        f'<meta property="og:image:alt" content="{escape(club.name)} Maç Takvimi: resmî olmayan taraftar takvimi">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
    )


def upcoming(matches: list[Match], now: datetime) -> list[Match]:
    """Henüz bitmemiş maçları tarih sırasıyla döndürür."""
    today = now.astimezone(TURKEY_TZ).date()
    result = []
    for match in sorted(matches, key=lambda m: m.sort_key):
        over = match.start + MATCH_DURATION[match.sport] <= now if match.time_confirmed else match.day < today
        if not over:
            result.append(match)
    return result[:UPCOMING_LIMIT]


def format_when(match: Match) -> str:
    day = match.day
    text = f"{day.day} {MONTHS[day.month - 1]} {WEEKDAYS[day.weekday()]}"  # ör. "10 Aralık Perşembe"
    if match.time_confirmed:
        return f"{text} · {match.start.astimezone(TURKEY_TZ):%H:%M}"
    return f"{text} · gün ve saat kesinleşmedi"


def _match_item(match: Match) -> str:
    meta = " · ".join(p for p in (SPORT_LABELS[match.sport], match.competition, match.round_label, match.venue) if p)
    return (
        f'<li><div class="when">{escape(format_when(match))}</div>'
        f'<div class="teams"><span aria-hidden="true">{SPORT_ICONS[match.sport]}</span> '
        f'{escape(match.home)} - {escape(match.away)}</div>'
        f'<div class="meta">{escape(meta)}</div></li>'
    )


def _feed_card(feed) -> str:
    # Betik cihazı tanır: iPhone/iPad/Mac'te Apple, Android'de Google düğmesi öne çıkar; bilgisayarda ikisi de görünür.
    # Alttaki satır her cihazda tüm seçenekleri sunar. Betik çalışmazsa bağlantılar dosyanın kendisine gider.
    file, name = feed.filename, escape(feed.calendar_name)
    badge = ' <span class="badge">Önerilen</span>' if feed.recommended else ""
    new_tab = 'target="_blank" rel="noopener noreferrer"'
    return (
        f'<section class="feed" id="{feed.slug}"><h3>{escape(feed.label)}{badge}</h3><p>{escape(feed.description)}</p>'
        f'<p class="coverage">{escape(feed.coverage)}.</p>'
        '<div class="actions">'
        f'<a class="btn for-apple" data-feed="{file}" href="{file}">Apple Takvim\'e ekle</a>'
        f'<a class="btn for-google" data-google="{file}" href="{file}" {new_tab}>Google Takvim\'e ekle</a>'
        '</div>'
        '<p class="alt"><span>Başka bir takvim mi kullanıyorsunuz?</span> '
        f'<a data-google="{file}" href="{file}" {new_tab} aria-label="Google Takvim\'e ekle">Google</a> · '
        f'<a data-feed="{file}" href="{file}" aria-label="Apple Takvim\'e ekle">Apple</a> · '
        f'<a data-outlook="{file}" data-name="{name}" href="{file}" {new_tab} aria-label="Outlook\'a ekle">Outlook</a> · '
        f'<button type="button" class="link" data-copy="{file}" data-status="copied-{feed.slug}">Bağlantıyı kopyala</button> · '
        f'<a class="dl" href="{file}" download>.ics indir</a></p>'
        f'<span class="status" id="copied-{feed.slug}" role="status" aria-live="polite"></span>'
        f'<code data-url="{file}">{file}</code></section>'
    )


def _how_to_subscribe() -> str:
    return """<ul class="how muted">
<li class="for-apple"><strong>iPhone, iPad, Mac:</strong> "Apple Takvim'e ekle" düğmesi takvimi doğrudan Apple Takvim'e ekler.</li>
<li class="for-google"><strong>Android:</strong> Düğme Google Takvim'i tarayıcıda açar, "Ekle"ye dokunun. Sayfa açılmazsa tarayıcı menüsünden "Masaüstü sitesi"ni seçin. Maçlar telefonda görünmüyorsa Google Takvim uygulamasında Ayarlar &gt; takvim adı &gt; "Senkronize et"i açın. Google saat değişikliklerini birkaç saat gecikmeyle gösterebilir.</li>
<li><strong>Outlook:</strong> "Outlook" bağlantısı kişisel Outlook.com hesapları içindir. İş veya okul hesabında outlook.office.com/calendar/0/addfromweb?url=… adresini kullanın ya da kopyaladığınız bağlantıyı Outlook'ta "Takvim ekle" bölümünde web'den abone olma seçeneğine yapıştırın.</li>
<li><strong>Diğer takvimler:</strong> "Bağlantıyı kopyala" ile adresi alın ve takviminizin "URL ile takvim ekle" seçeneğine yapıştırın.</li>
<li><strong>Bildirim almak için:</strong> iPhone'da Ayarlar &gt; Takvim &gt; Varsayılan Uyarı Saatleri, Google Takvim'de takvim ayarlarından "Etkinlik bildirimleri"ni ayarlayın.</li>
<li><strong>.ics indir:</strong> maçları yalnızca bir kez ekler, sonradan güncellenmez.</li>
</ul>"""


def _donate_section() -> str:
    # Sayfanın en altında, kapalı bir bölümde durur; README'deki #bagis bağlantısı betikle bu bölümü açar.
    return f"""<details class="donate" id="{ANCHOR}">
<summary>Projeyi destekle</summary>
<p class="muted">Takvim ücretsizdir ve öyle kalacak. Beğendiyseniz isteğe bağlı olarak USDT (Tether) ile destek olabilirsiniz; herhangi bir borsa ya da cüzdandan gönderebilirsiniz.</p>
<section class="feed">
<div class="donate-row">
<img src="{QR_FILENAME}" alt="USDT (BSC) adresi için QR kod" width="176" height="176">
<div>
<p><strong>Coin:</strong> USDT (Tether)<br><strong>Ağ:</strong> {escape(NETWORK_NAME)}</p>
<code id="usdt-address">{USDT_ADDRESS}</code>
<button type="button" class="btn" id="copy-address">Adresi kopyala</button>
<span class="status" id="copy-address-status" role="status" aria-live="polite"></span>
</div>
</div>
<p class="note">⚠ Yalnızca USDT'yi ve yalnızca <strong>BSC (BEP-20)</strong> ağı üzerinden gönderin. Başka bir ağdan ya da başka bir coin ile gönderilen tutarlar geri alınamaz.</p>
</section>
</details>
"""


def _stars_text(stats: RepoStats | None) -> str:
    # Yalnızca altbilgide, yalnızca yıldız sayısı (takipçi sayısı gösterilmez).
    return "" if stats is None else f'<span id="stats"> · GitHub\'da <strong>{stats.stars}</strong> yıldız</span>'


def _organisations(club: Club) -> list[str]:
    """Verisi kullanılan kuruluşlar (EuroLeague yalnızca orada oynayan kulüplerde)."""
    return ["TFF", "UEFA", *(["EuroLeague"] if club.euroleague_code else []), "TBF"]


def _join(names: list[str]) -> str:
    return f"{', '.join(names[:-1])} ve {names[-1]}"


def _sources_text(club: Club) -> str:
    return _join([name + (" Basketball" if name == "EuroLeague" else "") for name in _organisations(club)])


def _unofficial_notice(club: Club) -> str:
    return (
        f"Bu site bağımsız bir taraftar projesidir; {_join([escape(club.name), *_organisations(club)])} "
        "ile resmî bir bağlantısı yoktur."
    )


def render_index(matches: list[Match], now: datetime, club: Club, stats: RepoStats | None = None) -> str:
    feeds = "\n".join(_feed_card(feed) for feed in feeds_for(club))
    coming = upcoming(matches, now)
    items = "\n".join(_match_item(m) for m in coming) or "<li>Yaklaşan maç bulunamadı.</li>"
    name = escape(club.name)
    title = f"{name} Maç Takvimi"
    summary = f"{name} erkek futbol ve basketbol maçları için her gün otomatik güncellenen takvim aboneliği."
    style = page_style(club)
    return f"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{content_security_policy(style)}">
<meta name="referrer" content="no-referrer">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="{club.theme.accent}">
<title>{title}</title>
<meta name="description" content="{summary}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{summary}">
<meta property="og:type" content="website">
<meta property="og:locale" content="tr_TR">
{_share_tags(club)}<link rel="icon" href="{FAVICON}">
<style>{style}</style>
</head>
<body>
<main>
<h1>{title}</h1>
<p class="subtitle">Resmî olmayan taraftar takvimi</p>
<p>Erkek A takım futbol ve basketbol maçları. Takvim her gün otomatik güncellenir; bir kez abone olmanız yeterli.</p>
<p id="stale" class="warn" role="alert" hidden></p>
<h2>Takvime abone ol</h2>
<p class="pick">Yalnızca birini seçin; "Tüm maçlar" futbol ve basketbolu birlikte içerir.</p>
{feeds}
<details class="howto" id="nasil">
<summary>Nasıl abone olunur?</summary>
{_how_to_subscribe()}
</details>
<h2>Sıradaki maçlar</h2>
<p class="muted">Saatler Türkiye saatidir (TSİ).</p>
<ul class="matches">
{items}
</ul>
<p class="muted">Günü ve saati henüz kesinleşmeyen maçlar takviminizde tahmini bir günde "tüm gün" olarak görünür; kesinleşince kendiliğinden güncellenir.</p>
</main>
<footer>
<p class="muted">Son kontrol: <span id="checked">yükleniyor…</span></p>
<p class="muted">Kaynaklar: {_sources_text(club)}. <a id="repo" rel="noopener noreferrer" hidden>Kaynak kod (GitHub)</a>{_stars_text(stats)}</p>
<p class="muted" id="unofficial">{_unofficial_notice(club)}</p>
<p class="muted" id="maintainer">Projeyi <a href="{MAINTAINER_URL}" rel="noopener noreferrer">{MAINTAINER}</a> gönüllü olarak yürütüyor.</p>
{_donate_section()}</footer>
<script>{SCRIPT}</script>
</body>
</html>
"""
