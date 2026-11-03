# AIO Panel

TT RGB Plus yerine: Thermaltake Toughliquid **"AX"** LCD ekranı (USB `264A:2328`, 480×480) ve
anakart fan/pompa kontrolü için hafif bir program. Ayarlar yerel web panelinden yapılır:
<http://127.0.0.1:8787>

## Özellikler
- **Ekran:** GIF / WebP / APNG / PNG / JPG oynatma, oynatma listesi + slayt, parlaklık,
  yakınlaştırma/kaydırma, döndürme, ekranı kapatma
- **Bilgi katmanı:** istenen her sensör (CPU/GPU sıcaklığı, yük, fan/pompa RPM…), saat, serbest yazı;
  konum (önizlemeye tıklayarak), boyut, renk, yazı tipi, düzen; hazır şablonlar
- **Fanlar ve pompa:** kanal başına BIOS / sabit / sıcaklık eğrisi; histerezis, hızlanma/yavaşlama sınırı
- **Güvenlik:** kritik sıcaklıkta tüm yönetilen kanallar %100 • sensör okunamazsa %100 • pompa en az %50 •
  program kapanınca fanlar BIOS'a döner • işçi süreç çökerse gözcü fanları BIOS'a verip yeniden başlatır
- TT RGB Plus açıksa ekrana yazmaz (ikisi çakışmasın diye), panelde uyarı gösterir

## Kurulum
Gereken: Python 3.12+, `pip install --user pillow psutil pythonnet pystray`, .NET 8 çalışma zamanı,
PawnIO sürücüsü (FanControl ile birlikte geliyor; sıcaklık/fan erişimi için). `lib/` içindeki
LibreHardwareMonitorLib (MPL-2.0) ve bağımlılıkları FanControl kurulumundan kopyalandı.

Otomatik başlatma (yönetici PowerShell, bir kez):
```powershell
D:\Projects\aio-panel\install-autostart.ps1     # görev + TT'yi devre dışı bırak + Başlat menüsü kısayolu
D:\Projects\aio-panel\uninstall-autostart.ps1   # geri al (TT görevi yeniden etkin olur)
```

Elle: `pythonw main.py` (gözcü) · `python main.py --worker` (tek süreç, konsollu) ·
`python main.py --restore` (tüm fanları BIOS'a ver) · `pythonw main.py --open` (paneli aç)

Dosyalar: ayarlar `%APPDATA%\AIO-Panel\config.json`, medya `%APPDATA%\AIO-Panel\media`,
günlükler `%APPDATA%\AIO-Panel\logs` (`aio-panel.log`, `gozcu.log`).

## LCD protokolü (TT RGB Plus 3.0.7 trafiğinden çıkarıldı)
| Adım | Rapor | İçerik |
|---|---|---|
| Hazırlık | SetFeature | `03 1a` |
| Ekran bilgisi | GetFeature | `07 1a` → `07 00 … e0 01 e0 01 04 05` (480×480) |
| Parlaklık/mod | SetFeature | `03 0c BR 00 00 00 00 e0 01 e0 01 04 05` (BR 0–100) |
| Kare | Output 1024 B | `02 09 00 SON  UZ(2, LE)  SIRA(2, LE)` + en çok 1016 B JPEG |
| Yoklama | GetFeature | `0f` (TT ~2 sn'de bir soruyor) |

Yazılım sürümü GetFeature `0a` ile okunur (`1.0.5.4`). Kare hızı serbest; TT ~21 FPS gönderiyor.

## Test
`python -m pytest -q`
