# Beşiktaş Maç Takvimi

[![Update calendars](https://github.com/trkenankement/besiktas-calendar/actions/workflows/update-calendar.yml/badge.svg)](https://github.com/trkenankement/besiktas-calendar/actions/workflows/update-calendar.yml)
[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-blue.svg)](LICENSE)
[![GitHub izleyici](https://img.shields.io/github/watchers/trkenankement/besiktas-calendar?label=GitHub%20izleyici&style=flat)](https://github.com/trkenankement/besiktas-calendar)
[![Yıldız](https://img.shields.io/github/stars/trkenankement/besiktas-calendar?label=y%C4%B1ld%C4%B1z&style=flat)](https://github.com/trkenankement/besiktas-calendar)

Beşiktaş **erkek A takım futbol ve basketbol** maçlarını her gün otomatik güncellenen takvim
aboneliklerine (ICS) dönüştürür. Bir kez abone olursunuz; yeni maçlar, saat değişiklikleri ve
sonuçlar takviminize kendiliğinden yansır.

> Bağımsız bir projedir; Beşiktaş'ın, TFF'nin, UEFA'nın, EuroLeague'in ya da TBF'nin resmî bir ürünü değildir
> ve onlarla bir bağlantısı yoktur. Veriler bu kuruluşların herkese açık sayfalarından okunur.

## Abone ol

Web sayfası: **<https://trkenankement.github.io/besiktas-calendar/>**

- **Tüm maçlar** <a href="https://trkenankement.github.io/besiktas-calendar/#all"><img src="https://img.shields.io/static/v1?label=&message=Takvime%20abone%20ol&color=2ea44f" alt="Takvime abone ol" height="28"></a> <a href="https://trkenankement.github.io/besiktas-calendar/besiktas-all.ics"><img src="https://img.shields.io/static/v1?label=&message=.ics%20indir&color=555555" alt=".ics indir" height="28"></a>
- **Futbol** <a href="https://trkenankement.github.io/besiktas-calendar/#football"><img src="https://img.shields.io/static/v1?label=&message=Takvime%20abone%20ol&color=2ea44f" alt="Takvime abone ol" height="28"></a> <a href="https://trkenankement.github.io/besiktas-calendar/besiktas-football.ics"><img src="https://img.shields.io/static/v1?label=&message=.ics%20indir&color=555555" alt=".ics indir" height="28"></a>
- **Basketbol** <a href="https://trkenankement.github.io/besiktas-calendar/#basketball"><img src="https://img.shields.io/static/v1?label=&message=Takvime%20abone%20ol&color=2ea44f" alt="Takvime abone ol" height="28"></a> <a href="https://trkenankement.github.io/besiktas-calendar/besiktas-basketball.ics"><img src="https://img.shields.io/static/v1?label=&message=.ics%20indir&color=555555" alt=".ics indir" height="28"></a>

Düğmeler siteye götürür; oradaki düğme cihazınıza göre Apple Takvim'e ya da Google Takvim'e ekler.

Masaüstünde doğrudan abone olmak için şu adresi takvim uygulamanıza ekleyin (Google Takvim: **Diğer takvimler →
\+ → URL'den**; Outlook: **Takvim ekle → Web'den abone ol**; Apple Takvim: **Dosya → Yeni Takvim Aboneliği**): `webcal://trkenankement.github.io/besiktas-calendar/besiktas-all.ics`
(yalnızca futbol için `besiktas-football.ics`, yalnızca basketbol için `besiktas-basketball.ics`).

**Abone sayısı neden yok?** Takvim abonelikleri anonimdir: Google, Apple ve Outlook takvimi kendi
sunucularından çeker ve GitHub Pages erişim kaydı vermez; bu yüzden gerçek abone sayısı ölçülemez. Yukarıdaki
rozetler GitHub'da projeyi **izleyen** (watch) ve **yıldızlayan** kişi sayısını, web sayfası yalnızca yıldız sayısını gösterir; günlük
iş akışıyla kendiliğinden güncellenir. (Tahmini abone sayısı için takvim adresinin önüne sayaçlı bir ara
katman koymak gerekir; bu, adresi değiştirdiği ve bir dış hizmet gerektirdiği için şimdilik yapılmadı.)

## Kapsam ve bilinen sınırlar

- **Süper Lig:** TFF fikstürü okunamazsa resmi yayıncı beIN SPORTS kullanılır. Yedek güncelleme,
  aynı sezonun yayımlanmış fikstürüyle hafta ve takım eşleşmelerini doğrular ve etkinlik kimliklerini korur.
  Salı–pazar, son 7 gün ve önümüzdeki 21 gün içindeki maçların haftaları sorgulanır. Diğer haftalar yayımdaki
  takvimden alınır. Pazartesi bütün sezon yeniden taranır. Kupa ve UEFA akışları günlük kontrol edilir.
- **Basketbol kupaları** (Cumhurbaşkanlığı, Türkiye ve Federasyon Kupası) TBF'den güncel sezonun turnuvası
  oluşturulur oluşturulmaz otomatik eklenir; henüz oluşturulmamış olanlar atlanır.
- **Basketbol (TBF):** TBF sitesi Aralık 2026'dan beri GitHub sunucularından gelen istekleri bot denetimiyle
  reddedebiliyor. TBF okunamazsa basketbol maçları son yayınlanan haliyle korunur, diğer akışlar güncellenmeye
  devam eder ve çalışma özetinde uyarı görünür. TBF yanıt verip bilinen maçların çoğunu döndürmezse yayın yine durur.
- **Ziraat Türkiye Kupası** (futbol): TFF sayfası yalnızca güncel turu gösterir; kupa maçları bu sayfada ilan
  edildikçe eklenir.
- **Süper Kupa** (futbol): TFF'nin arşiv tablosunda maç göründüğünde eklenir. Tabloda saat olmadığı için tüm gün
  etkinliği olarak yayınlanır.
- Yalnızca erkek A takımlar; altyapı ve kadın takımları yok.

### Takım adları

Tanınan kulüpler, hem ev sahibi hem deplasman tarafında aynı sponsorsuz Türkçe adla
(Beşiktaş, Fenerbahçe, Galatasaray) gösterilir. Doğrulanmış sponsor ve sağlayıcı
karşılıkları `club.py` içindeki ortak sözlükte tutulur; bilinmeyen takım adlarının
sponsorları otomatik silinmez. EuroLeague takım kodları ad metninden önce değerlendirilir.
Bu gösterim politikası maç kimliklerini, tarihleri veya mevcut abonelik adreslerini değiştirmez.

## Güvenlik

Ayrıntılar [SECURITY.md](SECURITY.md) dosyasında. Kısaca: kaynak verisi ICS'e kaçışlanarak yazılır; web
sayfası sıkı bir içerik güvenlik politikasıyla (CSP) yayınlanır; iş akışı en az yetkiyle çalışır, kullanılan
Actions tam commit numarasına sabitlidir ve depo belirteci yalnızca güvenilir `gh`/`git` adımlarına verilir
(paket kurulumu, testler ve üretici kod onu hiç görmez). Python paketleri sürüm ve özet değeriyle sabitlenir;
depoya yazma yetkisi yalnızca hiçbir paket kurmayan yayın işindedir. Bu kurallar
`tests/test_security.py` ile her çalışmada denetlenir. Bir açık bulursanız lütfen herkese açık issue yerine
[özel bildirim](https://github.com/trkenankement/besiktas-calendar/security/advisories/new) gönderin.

## Projeyi destekle

Takvim ücretsizdir ve öyle kalacak. Beğendiyseniz isteğe bağlı olarak **USDT (Tether)** ile destek
olabilirsiniz; herhangi bir borsa ya da cüzdandan gönderebilirsiniz.

| | |
| --- | --- |
| Coin | USDT (Tether) |
| Ağ | **BNB Smart Chain (BSC / BEP-20)** |
| Adres | `0x315f79cb95f784c18387c3009798d1a617dac8b2` |

<img src="docs/usdt-bsc.svg" alt="USDT (BSC) adresi için QR kod" width="180">

> ⚠ Yalnızca USDT'yi ve yalnızca **BSC (BEP-20)** ağı üzerinden gönderin. Başka bir ağdan ya da başka bir
> coin ile gönderilen tutarlar geri alınamaz.

## Lisans

[MIT](LICENSE)
