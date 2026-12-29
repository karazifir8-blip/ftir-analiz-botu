# Spektroskopi & Analitik Karakterizasyon Platformu (v6.0)

[![Canlı Uygulama](https://img.shields.io/badge/Canl%C4%B1%20Site-ftir--analiz--app.web.app-0f766e)](https://ftir-analiz-app.web.app)
[![Python](https://img.shields.io/badge/Python-3.13-2563eb)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-059669)](https://fastapi.tiangolo.com/)
[![Modüller](https://img.shields.io/badge/Analitik%20Mod%C3%BCl-5%20%28FTIR%2C%20UV--Vis%2C%20XRD%2C%20TGA%2FDSC%2C%20HPLC%2FGC%29-4338ca)](https://ftir-analiz-app.web.app)
[![FTIR Referans](https://img.shields.io/badge/FTIR%20Referans-4.935%20Spektrum-7c3aed)](DATA_SOURCES.md)
[![XRD Faz](https://img.shields.io/badge/XRD%20Referans-1.500%20Faz-0284c7)](DATA_SOURCES.md)

Kimya, malzeme bilimi ve eczacılık laboratuvarları için geliştirilmiş; **kemometri**, **makine öğrenmesi**, **deterministik pik/kinetik analizi** ve **bağlamlı yapay zeka raporlamasını** tek bir ücretsiz web çalışma tezgahında birleştiren **v6.0** analitik karakterizasyon platformu.

🌐 **Canlı Platform:** https://ftir-analiz-app.web.app

---

## Öne Çıkan 5 Analitik Modül

| Modül | Temel Yetenekler | Çoklu Seri / İleri Araçlar |
| :--- | :--- | :--- |
| **FTIR Pro Çalışma Tezgahı** | Otomatik `%T ↔ Abs` dönüşümü, `CO₂ + ALS + SNV`, 4 üst sınıflı ML tahmini (`Inorganic`, `Polymer_Plastic`, `Organic_Pharma`, `Natural_Herbal_Paint`), 5 sınıflı saf inorganik alt model, `4.935` referansla çift endeks (`ALS+SNV` + `1. Türev`) hibrit arama, **Ayna Grafiği**, `2. Türev`, geniş `O–H/N–H` bandı taraması | `2–50` spektrum kıyas & çıkarma (`A − kB`), `4–50` numune **Toplu PCA**, **Gauss/Lorentz Dekonvolüsyon**, **Bant Oranı**, tarayıcı içi **Özel Kütüphanem** |
| **UV-Vis & Tauc Plot** | Otomatik `%T → Absorbans`, `λmax` pik tespiti, Doğrudan (`n=2`) & Dolaylı (`n=0.5`) **Tauc bant aralığı (`Eg`)** hesabı ve doğrusal teğet çizimi | `2–50` seri **Bozunma Kinetiği** (`C/C₀`, `% Giderim`, yalancı 1. derece `k`, `R²`, `t₁/₂`) ve **Beer–Lambert Kalibrasyonu** (`y = mx + b`, bilinmeyen derişim hesabı) |
| **Toz XRD Difraksiyon** | `Cu / Co / Mo Kα` seçimi, amorf arka plan tahmini, Bragg `d`-aralığı, Debye–Scherrer kristalit boyutu (`D`, nm), kristallik indeksi (%) ve **`1.500` kristal faz** içinde vektörize arama (`~72 ms`) | `2–50` difraktogram **Yığılmış (Stacked)** karşılaştırma + tıklanabilir referans çubuk diyagramı (**Stick Overlay**) |
| **TGA / DSC Termal Analiz** | Kelvin→`°C` ve `mg → %` otomatik dönüşüm, **DTG (`dm/dT`)** çift eksen, çok basamaklı kütle kaybı (`T_onset`, `T_max`, `T_endset`), fiziksel `[0–100%]` kayıp/kalıntı kırpma ve kayma notu, **`113` referans maddelik** ön ipucu eşleştirici | **Çok Çevrimli Otomatik Segment Ayırıcı** (`1. Isıtma`, `1. Soğutma`, `2. Isıtma`), `2–50` termogram **Termal Kararlılık Tablosu** (`T₅%`, `T₅₀%`, `T_max`, kalıntı) |
| **HPLC / GC Kromatografi** | ALS taban çizgisi, vadi sınırlandırılmış trapez pik alanı entegrasyonu (`% Alan`), yarı yükseklik genişliği (`W₀.₅`), teorik plaka sayısı (`N`) ve komşu ayırma gücü (`Rs`) | `2–50` enjeksiyon karşılaştırması ve ortak alıkonma penceresinde (`Rt ±0.2 dk`) pik alanı takibi |

Tüm modüllerde ortak **Grafik Stüdyosu** (seri yeniden adlandırma, akademik renk paleti, çizgi stili, Y-ofset, eksen/başlık düzenleme, `.json` oturum kaydı, **Yayın Modu 3x PNG & SVG**), **PDF / Yazdır** ve **CSV İndir** özellikleri bulunur.

---

## Sistem Mimarisi

```mermaid
flowchart LR
    U["Kullanıcı / Tarayıcı<br/>(HTML · CSS · Plotly.js)"] -->|"HTTPS / Multipart (maks. 5 MB)"| API["FastAPI Backend<br/>(Rate Limit · GZip · CORS)"]
    API --> PARSE["Evrensel Dosya Okuyucu<br/>(.spa · OPUS .0 · .xlsx · .dx · .txt · .csv)"]
    PARSE --> FTIR["FTIR ML & Kemometri<br/>(4.935 Referans · float16 · RF)"]
    PARSE --> CALC["Deterministik Motorlar<br/>(UV-Vis · XRD 1.500 Faz · TGA 113 · HPLC)"]
    FTIR --> AI["Bağlamlı Yapay Zeka Raporu<br/>& Sohbet (Yalnızca Sayısal Özet)"]
    CALC --> AI
    FTIR --> U
    CALC --> U
    AI --> U
```

---

## v5.8 → v6.0 Performans ve Doğrulama Özeti

Tüm çapraz doğrulama skorları grup sızıntısını önleyen **`StratifiedGroupKFold(n_splits=5)`** ile `group_id` bazında ölçülmüştür.

| Metrik | v5.8 | v6.0 | Değişim |
| :--- | :---: | :---: | :---: |
| **FTIR Referans Kütüphanesi** | 3.628 | **4.935** | **+1.307 (+%36,0)** |
| **Üst Sınıf CV — Balanced Accuracy** | 0,8412 | **0,8651 ± 0,0251** | **+0,0239** |
| **Üst Sınıf CV — Macro-F1** | 0,8521 | **0,8688 ± 0,0257** | **+0,0167** |
| **XRD Kristal Faz Kütüphanesi** | 450 | **1.500** (`479,8 KB`) | **+1.050 (+%233)** |
| **XRD Arama Gecikmesi (`quartz.xy`)** | — | **72,0 ms** (vektörize) | `< 80 ms` hedefi ✓ |
| **TGA / DSC Termal Referans Tablosu** | 71 | **113** (`54,2 KB`) | **+42 (+%59,2)** |
| **`models/` Toplam Disk Boyutu** | 16,86 MB | **22,91 MB** | En büyük dosya `13,99 MB` (`< 45 MB`) ✓ |
| **Çalışan Sunucu Belleği (RSS)** | 220,47 MB | **232,84 MB** | Render Free 512 MB altında (`< 300 MB`) ✓ |
| **Otomatik Çevrimdışı Birim Testleri** | 81 passed | **86 passed** | Çok çevrimli TGA, kırpma, retry, XRD ✓ |

Detaylı veri kaynakları, lisanslar, FLOPP MCT ölü bölge düzeltmesi ve dışlama kuralları için [DATA_SOURCES.md](DATA_SOURCES.md) dosyasına bakın.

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

## Bilimsel Dürüstlük ve Sorumluluk Reddi

- Kendi laboratuvar / TÜBİTAK 2209-A ölçümleri (`OWN_TUBITAK_2209A`) makine öğrenmesi eğitiminden ve açık referans kütüphanesinden **tamamen hariç tutulmuştur**.
- Yapay zeka raporlama katmanına binlerce ham nokta yerine yalnızca deterministik olarak hesaplanan kesin pik listeleri, kütüphane eşleşmeleri ve istatistiksel özetler gönderilir; emin olunmayan atamalar **"doğrulanmalı"** olarak işaretlenir.
- Bu platform eğitim, keşifsel analiz ve ön değerlendirme amaçlıdır; **farmakope (EP/USP) veya endüstriyel kalite kontrol onayı yerine geçmez**.
