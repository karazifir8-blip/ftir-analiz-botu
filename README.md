# FTIR & UV-Vis Chemometrics, Preprocessing, and Domain Shift Analysis
# Spektroskopi Verilerinden Kemometrik Analiz, Ön İşleme ve Domain Shift Değerlendirmesi

---

## English Overview

### Project Scope & Scientific Honesty
A reproducible, leakage-free chemometrics and machine learning portfolio project built around a TÜBİTAK 2209-A photocatalysis study (**Ce-doped ZnO / Ag₃PO₄ nanocomposites for UV-driven Methyl Violet degradation**) integrated with open-access mid-IR spectral libraries (**RRUFF IR** and **INFRA-ART**).

#### Strict Modality Segregation (`data/raw/own/`)
Inspection in `src/ingest.py` discovered two distinct analytical modalities in the student's measurements:
1. **UV-Vis Time Series (`n=10`, `KÖ`, `KS`, `5–180 dk UV`)**: Measured on a **JASCO V-770** (`190–800 nm`, `5 nm` step, Absorbance). Used exclusively for EDA, kinetic ~585 nm chromophore tracking, and ALS baseline validation (`src/eda.py`) — never mixed with FTIR matrices or used for ML training.
2. **Catalyst ATR-FTIR (`n=3`, `CeZnO (1)`, `Gümüş (2)`, `son ürün (1)`)**: Measured on a **JASCO FT/IR-4700typeA + ATR PRO ONE** (`399.2–4000.6 cm⁻¹`, `% Transmittance`). Strictly excluded from ML training (`n=3`), used only as an independent zero-shot verification probe after Stage 5/6 modeling.

### Open FTIR Harmonization & Modeling Pipeline (Stages 2–6)
1. **Loaders (`src/open_loaders.py`)**: Parses **830** RRUFF ASCII `.txt` spectra and **1,085** INFRA-ART JCAMP-DX `.dx` spectra (`%T`) + `metadata.csv` into the common long schema `(id, sample_id, label, technique, instrument, source, wavenumber, intensity)`.
2. **Harmonization (`src/harmonize.py`)**:
   - Converts INFRA-ART `%T → Absorbance` (`A = -log10(clip(T/100, 1e-4, 1.0))`).
   - Enforces shared mid-IR coverage **`452–3800 cm⁻¹` (`4 cm⁻¹` step, `838` features)** without edge extrapolation (excluding 16 truncated/NIR/non-absorbance RRUFF outliers), yielding **1,899 harmonized spectra** (`1,085 INFRA-ART` + `814 RRUFF`, `0 NaNs`).
   - Maps pure inorganic spectra into 5 shared chemical classes (`Silicate`, `Oxide_Hydroxide`, `Carbonate`, `Phosphate`, `Sulfate`) with normalized `group_id`s to prevent mineral/pigment replicate leakage.
3. **Stage 5 — Fair Leakage-Free Baselines (`src/train_eval.py`, 5-fold `StratifiedGroupKFold`, `seed=42`)**:
   - `RRUFF_Inorganic_5Class` (`n=666`, 381 groups): `RandomForest (als_snv)` achieves **Macro-F1 = 0.854 ± 0.061** (`Acc = 88.9%`), improving over `raw` (`0.806`).
   - `INFRA_ART_Inorganic_5Class` (`n=476`, 366 groups): `LogisticRegression (raw)` **Macro-F1 = 0.724 ± 0.120** (`PLSDA als_snv` `0.678`); high variance reflects minority `Phosphate` (`n=9`, 7 groups).
   - `INFRA_ART_Inorganic_vs_Organic` (`n=1,066`, 784 groups): `RandomForest (als_sg1_snv)` **Macro-F1 = 0.874 ± 0.023** (`Acc = 88.1%`).
   - `Pooled_Inorganic_5Class` (`n=1,142`, 747 groups): `RandomForest (als_snv)` **Macro-F1 = 0.819 ± 0.040** (`Acc = 88.0%`).
4. **Stage 6 — Cross-Domain Shift (`RRUFF ↔ INFRA-ART`)**:
   - **`RRUFF → INFRA-ART` (`666 → 476`)**: `ALS + SNV` boosts `PLSDA` from `0.577` (`raw`) to **`0.750`** (**+17.3 pp**) and `RandomForest` from `0.666` (`raw`) to **`0.758`** (`Acc = 87.6%`, `Bal. Acc = 72.8%`).
   - **`INFRA-ART → RRUFF` (`476 → 666`)**: `RandomForest (als_snv)` reaches **Macro-F1 = `0.705`** (`raw` `0.625`, **+8.0 pp**); asymmetric degradation stems from INFRA-ART's scarce `Phosphate` training set (`n=9` vs `262 Silicates`), causing 75% of RRUFF phosphates to misclassify into overlapping `Si–O` bands.
   - **Zero-Shot Check on Own Catalyst ATR-FTIR (`n=3`)**: `CeZnO (1)` is classified as **`Oxide_Hydroxide` (`89.0%`)**, while `Gümüş (2)` ($\text{Ag}_3\text{PO}_4$) is predicted as `Silicate` (`84.7%`) because heavy $\text{Ag}^+$ shifts the $\text{PO}_4^{3-}$ band down to `936 cm⁻¹` inside the mineral `Si–O` region.

### Quickstart
```bash
cd ftir-ml
pip install -r requirements.txt
python -m src.ingest
python -m src.eda
python -m src.harmonize
python -m src.train_eval
pytest -v
```

---

## Türkçe Proje Özeti

### Projenin Amacı ve Bilimsel Dürüstlük İlkesi
Bu proje, **TÜBİTAK 2209-A** kapsamında geliştirilen fotokataliz çalışmasından elde edilen kendi spektral ölçümlerini, açık kaynaklı **RRUFF IR** ve **INFRA-ART** FTIR kütüphaneleriyle birleştirerek **veri sızıntısından arınmış, tekrarlanabilir ve mülakatta savunulabilir** bir kemometri & makine öğrenmesi hattı sunar.

#### Sıkı Modalite Ayrımı (`data/raw/own/`)
`src/ingest.py` iki farklı cihaz/eksen türünü otomatik olarak ayırır ve kesinlikle aynı matriste karıştırmaz:
1. **Kendi UV-Vis Zaman Serisi (`n=10`: `KÖ`, `KS`, `5–180 dk UV`):** **JASCO V-770** (`190–800 nm`, `5 nm` adım, Absorbans). Yalnızca EDA, `585 nm` Methyl Violet bozunma takibi ve ALS baz çizgisi doğrulaması (`src/eda.py`) için kullanılır; ML eğitimine sokulmaz.
2. **Kendi Katalizör ATR-FTIR Spektrumları (`n=3`: `CeZnO (1)`, `Gümüş (2)`, `son ürün (1)`):** **JASCO FT/IR-4700typeA + ATR PRO ONE** (`399.2–4000.6 cm⁻¹`, `% Transmittance`). Örnek sayısı küçük olduğundan ML eğitimine kesinlikle katılmaz; yalnızca Aşama 5/6 sonrasında bağımsız zero-shot doğrulama için incelenir.

### Açık FTIR Harmonizasyon ve Modelleme Özeti (Aşama 2–6)
- **Yükleyiciler (`src/open_loaders.py`) ve Harmonizasyon (`src/harmonize.py`):** **830** RRUFF ve **1.085** INFRA-ART ham dosyası ortak uzun şemaya (`id, sample_id, label, technique, instrument, source, wavenumber, intensity`) çevrilmiş; INFRA-ART `%T → Absorbans` dönüştürülüp `452–3800 cm⁻¹` (`4 cm⁻¹` adım, `838` öznitelik) aralığında **1.899** temiz spektrum (`0` eksik değer) elde edilmiştir.
- **Aşama 5 (Sızıntısız Grup-CV Kıyaslaması):** `StratifiedGroupKFold` (`group_id`: mineral/malzeme temel adı) ile `RRUFF` 5-sınıflı inorganik görevde `RandomForest (als_snv)` **Macro-F1 = 0.854 ± 0.061**, `INFRA-ART` inorganik vs organik/boya görevinde `RandomForest (als_sg1_snv)` **Macro-F1 = 0.874 ± 0.023** elde etmiştir.
- **Aşama 6 (RRUFF ↔ INFRA-ART Domain Shift):** Elmas ATR (`INFRA-ART`) ile heterojen toz/iletim IR (`RRUFF`) arasındaki fiziksel domain shift altında `ALS + SNV` ön işlemesi `RRUFF → INFRA-ART` yönünde `PLSDA`'yı `0.577 → 0.750` (**+17.3 puan**) ve `RandomForest`'ı `0.666 → 0.758` (**+9.2 puan**) seviyesine çıkarmıştır. `INFRA-ART → RRUFF` yönünde (`0.705`) asıl darboğaz, INFRA-ART'ta `Phosphate` sınıfının yalnızca 9 örnekle temsil edilmesi ve $\text{PO}_4^{3-}$ bandının `Si–O` bölgesiyle örtüşmesidir.
- **Kendi 3 Katalizörün Zero-Shot Kontrolü:** `CeZnO (1)` **`Oxide_Hydroxide` (%89.0)** olarak doğru sınıflanırken, $\text{Ag}_3\text{PO}_4$ (`Gümüş (2)`) ağır $\text{Ag}^+$ katyonunun $\text{PO}_4^{3-}$ gerilme bandını `936 cm⁻¹`'e (silikat `Si–O` bölgesine) kaydırması nedeniyle `Silicate` (%84.7) olarak öngörülmüştür.

Ayrıntılı veri kaynakları, lisanslar ve teknik notlar için [DATA_SOURCES.md](DATA_SOURCES.md) dosyasına bakın.
