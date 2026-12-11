# Güvenlik Politikası

## Güvenlik açığı bildirme

Bir güvenlik sorunu fark ederseniz lütfen herkese açık bir issue **açmayın**. Bunun yerine GitHub'ın
özel bildirim özelliğini kullanın:
[Güvenlik açığı bildir](https://github.com/trkenankement/besiktas-calendar/security/advisories/new)
(depo sayfasında **Security → Report a vulnerability**).

Bildirimlere en kısa sürede yanıt verilmeye çalışılır.

## Kapsam

Bu proje herkese açık müsabaka verilerini okuyup statik dosyalar (ICS takvimleri ve bir HTML sayfası)
üretir. Kullanıcı hesabı, form, veritabanı ya da gizli anahtar içermez.

## Alınan önlemler

- **Girdi güvenliği:** Kaynak sitelerden gelen metinler ICS'e RFC 5545'e göre kaçışlanarak yazılır
  (denetim karakterleri silinir); yeni bir özellik ya da etkinlik enjekte edilemez. Web sayfasında tüm
  dinamik alanlar HTML kaçışından geçer ve sayfa, yalnızca kendi satır içi kodunun özet değerine izin
  veren sıkı bir içerik güvenlik politikasıyla (CSP) yayınlanır.
- **İş akışı (GitHub Actions):** Takvimleri güncelleyen iş akışı (`update-calendar.yml`) üç işe ayrılır.
  `build` işi yalnızca okuma yetkisiyle paketleri kurar, testleri ve üretici kodu çalıştırır, üretilen
  takvimleri denetler (geçerli ICS, benzersiz etkinlik kimlikleri, maç sayısında ani düşüş olmaması) ve
  sonucu bir yapıt olarak bırakır. Depoya yazma yetkisi yalnızca `publish` işindedir; bu iş hiçbir paket
  kurmaz ve proje kodu çalıştırmaz, yalnızca beklenen dosyaların değiştiğini ve sayfadaki bağış adresinin
  depodaki adresle aynı olduğunu denetleyip commit atar. `deploy` işi GitHub Pages'e yayınlar. Kullanılan tüm
  eylemler tam commit numarasına sabitlidir; depo belirteci (token) diskte bırakılmaz ve yalnızca güvenilir
  `gh`/`git` adımlarına verilir. İş akışı yalnızca `main` dalına gönderimde, zamanlanmış ve elle tetiklemede
  çalışır (`pull_request_target` yok).
- **Sürekli denetim (CI):** Pull request'lerde ve dal gönderimlerinde `ci.yml` yalnızca okuma yetkisiyle,
  belirteç ve gizli anahtar kullanmadan testleri, `ruff` denetimini ve `bandit` güvenlik taramasını çalıştırır.
  Yukarıdaki iş akışı kuralları `tests/test_security.py` ile her çalışmada denetlenir.
- **Bağımlılıklar:** Çalışma zamanında yalnızca `requests` ve `beautifulsoup4` kullanılır. Geliştirme ve
  denetim araçları dahil tüm Python paketleri `requirements-lock.txt` dosyasında tam sürüm ve sha256 özet
  değeriyle sabitlidir ve `--require-hashes` ile kurulur. Dependabot (`.github/dependabot.yml`) Python
  paketleri ve GitHub Actions için haftalık güncelleme önerir; her öneri pull request olarak CI'da test edilir.

Bu liste yalnızca depodaki dosyalarla yapılandırılan önlemleri kapsar; gizli anahtar taraması gibi GitHub
depo ayarları burada listelenmez.
