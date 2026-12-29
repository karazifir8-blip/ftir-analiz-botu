🇹🇷 **Türkçe** | 🇬🇧 [English](README.md)

# Spektroskopi & Analitik Karakterizasyon Platformu (v6.0)

[![Canlı Uygulama](https://img.shields.io/badge/Canl%C4%B1%20Site-ftir--analiz--app.web.app-0f766e)](https://ftir-analiz-app.web.app)
[![Python](https://img.shields.io/badge/Python-3.13-2563eb)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-059669)](https://fastapi.tiangolo.com/)
[![FTIR Referans](https://img.shields.io/badge/FTIR%20Referans-4.935%20Spektrum-7c3aed)](DATA_SOURCES.md)
[![XRD Faz](https://img.shields.io/badge/XRD%20Referans-1.500%20Faz-0284c7)](DATA_SOURCES.md)
[![TGA Referans](https://img.shields.io/badge/TGA%20Referans-113%20Madde-d97706)](DATA_SOURCES.md)
[![Test](https://img.shields.io/badge/Test-86%20Ge%C3%A7ti-16a34a)](tests/)
[![Lisans: MIT](https://img.shields.io/badge/License-MIT-slate)](LICENSE)

Kimya, malzeme bilimi ve eczacılık laboratuvarları için geliştirilmiş; **kemometri**, **makine öğrenmesi**, **deterministik pik/kinetik analizi** ve **bağlamlı yapay zeka raporlamasını** ücretsiz bulut bellek sınırları içinde (`232,84 MB` RSS) tek bir çalışma tezgahında birleştiren açık kaynaklı **v6.0** analitik karakterizasyon platformu.

🌐 **Canlı Platform:** https://ftir-analiz-app.web.app

---

## Ekran Görüntüleri

| FTIR Pro Çalışma Tezgahı (Aydınlık Mod) | Toz XRD Faz Tanıma (Karanlık Mod) |
| :---: | :---: |
| ![Yüklü spektrum grafiği, pik işaretleri ve ML sınıf tahmini gösteren FTIR Pro ekran görüntüsü](docs/screenshots/ftir_workbench.png) | ![Karanlık modda Bragg pikleri ve α-SiO₂ referans çubuk diyagramı içeren XRD difraktogramı](docs/screenshots/xrd_phase_dark.png) |

<p align="center">
  <img src="docs/screenshots/tga_multicycle.png" alt="Otomatik termal segment seçicili çok çevrimli TGA/DTG çift eksen grafiği" width="82%" />
  <br />
  <em>Otomatik ısıtma/soğutma segment seçicili ve fiziksel [0–100%] kırpmalı çok çevrimli TGA/DTG analizi.</em>
</p>

---

## Öne Çıkan 5 Analitik Modül

| Modül | Temel Yetenekler | Çoklu Seri / İleri Araçlar |
| :--- | :--- | :--- |
| **FTIR Pro Çalışma Tezgahı** | Otomatik `%T ↔ Abs` dönüşümü, `CO₂ + ALS + SNV`, 4 üst sınıflı ML tahmini (`Inorganic`, `Polymer_Plastic`, `Organic_Pharma`, `Natural_Herbal_Paint`), 5 sınıflı saf inorganik alt model, **`4.935`** referansla çift endeks (`ALS+SNV` + `1. Türev`) hibrit arama, **Ayna Grafiği**, `2. Türev`, geniş `O–H/N–H` bandı taraması | `2–50` spektrum kıyas & çıkarma (`A − kB`), `4–50` numune **Toplu PCA**, **Gauss/Lorentz Dekonvolüsyon**, **Bant Oranı**, tarayıcı içi **Özel Kütüphanem** |
| **UV-Vis & Tauc Plot** | Otomatik `%T → Absorbans`, `λmax` pik tespiti, Doğrudan (`n=2`) & Dolaylı (`n=0.5`) **Tauc bant aralığı (`Eg`)** hesabı ve doğrusal teğet çizimi | `2–50` seri **Bozunma Kinetiği** (`C/C₀`, `% Giderim`, yalancı 1. derece `k`, `R²`, `t₁/₂`) ve **Beer–Lambert Kalibrasyonu** (`y = mx + b`, bilinmeyen derişim hesabı) |
| **Toz XRD Difraksiyon** | `Cu / Co / Mo Kα` seçimi, amorf arka plan tahmini, Bragg `d`-aralığı, Debye–Scherrer kristalit boyutu (`D`, nm), kristallik indeksi (%) ve **`1.500` kristal faz** içinde vektörize **bire-bir faz araması** (`~72,0 ms`) | `2–50` difraktogram **Yığılmış (Stacked)** karşılaştırma + tıklanabilir referans çubuk diyagramı (**Stick Overlay**) |
| **TGA / DSC Termal Analiz** | Kelvin→`°C` ve `mg → %` otomatik dönüşüm, **DTG (`dm/dT`)** çift eksen, çok basamaklı kütle kaybı (`T_onset`, `T_max`, `T_endset`), fiziksel `[0–100%]` kayıp/kalıntı kırpma ve kayma notu, **`113` referans maddelik** ön ipucu eşleştirici | **Çok Çevrimli Otomatik Segment Ayırıcı** (`1. Isıtma`, `1. Soğutma`, `2. Isıtma`), `2–50` termogram **Termal Kararlılık Tablosu** (`T₅%`, `T₅₀%`, `T_max`, kalıntı) |
| **HPLC / GC Kromatografi** | ALS taban çizgisi, vadi sınırlandırılmış trapez pik alanı entegrasyonu (`% Alan`), yarı yükseklik genişliği (`W₀.₅`), teorik plaka sayısı (`N`) ve komşu ayırma gücü (`Rs`) | `2–50` enjeksiyon karşılaştırması ve ortak alıkonma penceresinde (`Rt ±0.2 dk`) pik alanı takibi |

Tüm modüllerde ortak **Grafik Stüdyosu** (seri yeniden adlandırma, akademik renk paleti, çizgi stili, Y-ofset, eksen/başlık düzenleme, `.json` oturum kaydı, **Yayın Modu 3x PNG & SVG**), **PDF / Yazdır** ve **CSV İndir** özellikleri bulunur.

---

## Sistem Mimarisi

```mermaid
flowchart TD
    U["Kullanıcı / Tarayıcı<br/>(HTML · CSS · Plotly.js)"]
    API["FastAPI Backend<br/>(Hız Sınırı · GZip · CORS · 5 MB Sınırı)"]
    PARSE["Evrensel Dosya Okuyucu<br/>(.spa · OPUS .0 · .xlsx · .dx · .txt · .csv)"]
    FTIR["FTIR ML & Kemometri<br/>(4.935 Referans · float16 · RF)"]
    CALC["Deterministik Motorlar<br/>(UV-Vis · XRD 1.500 Faz · TGA 113 · HPLC)"]
    AI["Bağlamlı Yapay Zeka Raporu<br/>& Sohbet (Yalnızca Sayısal Özet)"]

    U -->|"HTTPS / Multipart"| API
    API --> PARSE
    PARSE --> FTIR
    PARSE --> CALC
    FTIR --> AI
    CALC --> AI
    FTIR --> U
    CALC --> U
    AI --> U
```

---

## v5.8 → v6.0 Performans ve Doğrulama Özeti

Tüm çapraz doğrulama skorları grup sızıntısını önleyen **`StratifiedGroupKFold(n_splits=5)`** ile `group_id` bazında ölçülmüştür.

| Metrik | v5.8 | v6.0 | Değişim / Durum |
| :--- | :---: | :---: | :--- |
| **FTIR Referans Kütüphanesi** | 3.628 | **4.935** | **+1.307 (+%36,0)** · `0 NaN` · `2.997` grup |
| **Üst Sınıf CV — Balanced Accuracy** | 0,8412 | **0,8651 ± 0,0251** | **+0,0239** (`StratifiedGroupKFold`) |
| **Üst Sınıf CV — Macro-F1** | 0,8521 | **0,8688 ± 0,0257** | **+0,0167** |
| **XRD Kristal Faz Kütüphanesi** | 450 | **1.500** (`479,8 KB`) | **+1.050 (+%233)** · `~72,0 ms` arama |
| **TGA / DSC Termal Referans Tablosu** | 71 | **113** (`54,2 KB`) | **+42 (+%59,2)** |
| **`models/` Toplam Disk Boyutu** | 16,86 MB | **22,91 MB** | En büyük dosya `13,99 MB` (`< 45 MB`) ✓ |
| **Çalışan Sunucu Belleği (RSS)** | 220,47 MB | **232,84 MB** | Hedef `< 300 MB`, Render Free 512 MB ✓ |
| **Otomatik Çevrimdışı Birim Testleri** | 81 passed | **86 passed** (`38,50 sn`) | %100 çevrimdışı, 0 regresyon ✓ |

Detaylı veri kaynakları, lisanslar, FLOPP MCT ölü bölge düzeltmesi ve dışlama kuralları için [DATA_SOURCES.md](DATA_SOURCES.md) dosyasına bakın.

---

## Gerçek Cihaz Doğrulaması (35 Dış Açık Dosya)

86 çevrimdışı birim testine ek olarak platform, başlıca cihaz üreticilerinin formatlarını kapsayan **35 dış açık erişimli deneysel cihaz dosyasıyla** uçtan uca doğrulanmıştır:

- **FTIR:** Thermo Nicolet OMNIC ikili `.SPA` (`BaSO4_0.SPA`, `PSB3_0.SPA`, `SILICA_0.SPA`), Bruker OPUS ikili `.0` / `.0000` / `.0001` ve standart `.CSV` dosyaları.
- **UV-Vis:** NIST Chemistry WebBook JCAMP-DX (`.jdx`) spektrumları (aseton, benzen, toluen) ve ASCII dışa aktarımları.
- **Toz XRD:** Bruker D5000 `.xy` taramaları (`D5000_1..5.xy`) ve deneysel `quartz.xy` (`#1 α-SiO₂ Quartz`, `%93,8` uyum, `72,0 ms`).
- **TGA / DSC:** Çok çevrimli **Mettler Toledo STARe**, **PerkinElmer Pyris**, **TA Instruments Q500** (`m = 0 mg` başlangıç satırı temizliği dahil), çevrimli DSC/TGA (`AEM_210311_dsc.txt`, `pytga_pvc.txt`) ve kaldırma kuvveti kaymalı eğriler (`tga_clsox5_1.txt`).
- **HPLC / GC:** Açık `hplc-py` çakışan pikler, derişim serileri ve güçlü taban çizgisi kaymalı kromatogramlar.

---

## Desteklenen Cihaz ve Dosya Formatları

- **İkili Cihaz Dosyaları (Saf Python Okuyucu):** Thermo / Nicolet OMNIC (`.spa`), Bruker OPUS (`.0`, `.1`, `.2`, `.0000`, `.opus`)
- **Excel Çalışma Kitapları:** `.xlsx`, `.xls` (çoklu sekme seçici, tek sütun boşluklu metin ve Türkçe `10⁶` binlik ayırıcı kayması otomatik onarımı)
- **JCAMP-DX:** `.dx`, `.jdx`
- **Düz Metin / Cihaz Dışa Aktarımları:** `.txt`, `.csv`, `.tsv`, `.asc`, `.dpt`, `.xy`, `.xye`, `.dat` (JASCO `XYDATA`, Bruker `.dpt`, Mettler Toledo STARe, PerkinElmer Pyris, TA Instruments Q500, OriginLab; otomatik ayırıcı ve Türkçe `,` ondalık algılama)

---

## Yerel Kurulum ve Çalıştırma

```bash
# 1. Bağımlılıkları kur
pip install -r requirements.txt
pip install -r api/requirements-api.txt

# 2. İsteğe bağlı: Yapay zeka raporu için .env içine GEMINI_API_KEY ekle
# GEMINI_API_KEY=your_key_here

# 3. Backend'i başlat (http://127.0.0.1:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# 4. Web arayüzünü başlat (yeni terminalde)
python -m http.server 5500 --directory web

# 5. Çevrimdışı testleri çalıştır
pytest -q
```

---

## Açık Kaynak Yol Haritası

- [ ] **Galactic / Thermo `.spc`** ve **JASCO `.jws`** ikili dosyaları için saf Python okuyucuları
- [ ] Ayrı **Raman spektroskopisi** modülü (kozmik ışın temizliği, floresan taban düzeltmesi, ortak mineral/polimer arama)
- [ ] Topluluk katkılı **cihaz okuyucu ve açık kütüphane eklenti** mimarisi
- [ ] `< 45 MB` model bütçesini koruyarak yoğun-faz NIST IR ve farmasötik yardımcı madde kapsamının genişletilmesi

---

## Bilimsel Dürüstlük ve Sorumluluk Reddi

- Kendi laboratuvar / TÜBİTAK 2209-A ölçümleri (`OWN_TUBITAK_2209A`) makine öğrenmesi eğitiminden ve açık referans kütüphanesinden **tamamen hariç tutulmuştur**.
- Yapay zeka raporlama katmanına binlerce ham nokta yerine yalnızca deterministik olarak hesaplanan kesin pik listeleri, kütüphane eşleşmeleri ve istatistiksel özetler gönderilir; emin olunmayan atamalar **"doğrulanmalı"** olarak işaretlenir.
- Bu platform eğitim, keşifsel analiz ve ön değerlendirme amaçlıdır; **farmakope (EP/USP) veya endüstriyel kalite kontrol onayı yerine geçmez**.

---

## Lisans ve Katkı

- [MIT Lisansı](LICENSE) ile yayınlanmıştır (`Copyright (c) 2026 Fikri Emir Yaralı`).
- Katkılarınız için memnuniyetle bekliyoruz: lütfen pull request açmadan önce [CONTRIBUTING.md](CONTRIBUTING.md) dosyasını inceleyin.
- Veri seti atıfları, DOI bağlantıları ve dışlama kuralları [DATA_SOURCES.md](DATA_SOURCES.md) dosyasında belgelenmiştir.
