# Açık Kaynaklı FTIR Veri Setleri ve Loader Taslakları (`DATA_SOURCES.md`)

Bu doküman, projenin **Aşama 2–6 (Açık Veri Entegrasyonu, Harmonizasyon, Temel Modeller ve Domain Shift Değerlendirmesi)** için kullanılan ve önerilen açık kaynaklı FTIR veri setlerini, lisanslarını ve teknik entegrasyon ayrıntılarını belgelemektedir.

> **Önemli Kural (Modalite Ayrımı ve Bilimsel Dürüstlük):**
> Kullanıcının kendi `Tübitak FTR` ölçümleri **UV-Vis (`190–800 nm`)** olduğu için aşağıdaki açık **FTIR (`cm⁻¹`)** veri setleriyle kesinlikle karıştırılmaz; ayrı modül (`src/ingest.py`, `src/eda.py`) altında tutulur. Gerçek FTIR ölçümleri ileride `data/raw/own_ftir/` klasörüne eklendiğinde bu hatta bağlanabilir.

---

## 1. Projede Aktif Olarak Yüklenen Açık FTIR Veri Setleri (`data/raw/open/`)

| # | Veri Seti Adı | Kaynak / DOI | Lisans | Yerel Klasör & Gerçek Dosya Envanteri | Cihaz / Ölçüm Tekniği & Format |
|---|---|---|---|---|---|
| 1 | **RRUFF Project — Infrared (FTIR) Mineral Spectral Library** | RRUFF — [rruff.info/zipped_data_files/infrared/RAW.zip](https://rruff.info/zipped_data_files/infrared/RAW.zip) ([Portal](https://rruff.info/zipped_data_files/)) | **Akademik / Ticari Olmayan Araştırma** *(University of Arizona / Arizona Board of Regents; atıf: Lafuente et al., 2015)* | `data/raw/open/RAW/` (**830** `.txt` dosyası, **498** benzersiz mineral, `##IDEAL CHEMISTRY=` ve `##DESCRIPTION=` başlıkları) | Çeşitli mineraloji laboratuvarları (çoğunlukla KBr/toz iletim veya kristal IR; 10 kayıtta ATR belirtilmiş); **823** virgül, **5** tab, **2** boşluk ayırıcılı ASCII `.txt`; ağırlıklı absorbans benzeri ölçek, ancak 122 spektrumda aşağı yönlü/yansıma veya literatür `%T` istisnaları var |
| 2 | **INFRA-ART FTIR Spectral Data Collection – Reference Materials (v1.0)** | Zenodo — [10.5281/zenodo.21993883](https://doi.org/10.5281/zenodo.21993883) *(Cortea, 2026 — INOE 2000; ana kütüphane makalesi: DOI [10.1201/9781003386872-5](https://doi.org/10.1201/9781003386872-5))* | **Spektral veriler (`.dx`, `.asc`): CC BY-NC 4.0**<br>**Metadata (`metadata.csv`, `metadata_dictionary.csv`): CC0 1.0** | `data/raw/open/INFRA-ART_FTIR_Reference_Materials/INFRA-ART_FTIR_Reference_Materials/` (**1.085** ham `.dx` + **1.085** `.asc` + `metadata.csv`, `LICENSE.txt`, `README.md`) | **PerkinElmer SpectrumTwo + Pike GladiATR (Monolitik Elmas ATR)**; `4000–380 cm⁻¹`, `4 cm⁻¹` çözünürlük, `1 cm⁻¹` veri adımı (`3621` nokta), **128 tarama**, `% Transmittance` (`JCAMP-DX 4.24` AFFN) |

### Aktif Veri Setleri Hakkında Kritik Mühendislik Bulguları
1. **Ölçüm Fiziği Farkı (RRUFF ↔ INFRA-ART Domain Shift Kaynağı):**
   - `INFRA-ART` tamamı **Elmas ATR-FTIR** ile ölçülmüştür; evanescent dalga penetrasyon derinliği dalga boyuyla orantılı ($d_p \propto \lambda \propto 1/\tilde{\nu}$) olduğu için düşük dalga sayılarında ($< 1000\text{ cm}^{-1}$) pik şiddeti iletim (transmission) spektrumlarına göre görece güçlenir ve hafif pik kaymaları oluşur.
   - `RRUFF` ise çoğunlukla toz/kristal iletim veya dağınık yansıma spektrumlarından oluşur; yüksek kırılma indisli opak oksit/sülfür minerallerinde (`Hematite`, `Rutile`, `Pyrite` vb.) belirgin Mie saçılması ve eğimli taban çizgisi görülür.
2. **Ham Veri Kalite Kapıları (Aşama 3 Harmonizasyonunda Uygulanır):**
   - `RRUFF` içindeki 3 dosyada (`Cummingtonite__R260010`, `Georgeliuite__R250055`, `Suenoite__R250132`) çok satırlı başlık taşması vardır; parser bu satırları güvenli biçimde atlayıp uyarır.
   - `RRUFF` içindeki 16 dosya `452–3800 cm⁻¹` penceresinin tamamını kapsamaz (ör. `Povondraite` `2000–15000 cm⁻¹` NIR, `Suenoite` `3000–4000 cm⁻¹` OH bölgesi); uç ekstrapolasyon yapmamak için dışlanır.
   - `RRUFF` içindeki 8 dosya literatürden sayısallaştırılmış farklı dikey ölçekler (`y_max > 10.0`, ör. `~100 %T` veya `~1200` sayım) taşır; birim kirliliğini önlemek için harmonizasyon raporunda loglanarak hariç tutulur.
   - `INFRA-ART` ham `.dx` dosyalarındaki `% Transmittance` (`%T`, gözlemlenen aralık `2.71 – 105.77`) değerleri `A = -log10(clip(%T / 100, 1e-4, 1.0))` formülüyle **Absorbans** uzayına dönüştürülür (hazır `.asc` dosyalarındaki Spectrum 10 baz çizgisi düzeltmesi yerine kendi sızıntısız `src/preprocess.py` hattımız kullanılır).

---

## 2. Gelecek Aşamalarda Eklenebilecek Diğer Doğrulanmış Açık FTIR Veri Setleri

| # | Veri Seti Adı | Kaynak / DOI | Lisans | Hedef Klasör (`data/raw/open/...`) | Kullanım Amacı |
|---|---|---|---|---|---|
| 3 | **FTIR-Plastics (`C4` & `C8`)** | Zenodo — [10.5281/zenodo.10736650](https://doi.org/10.5281/zenodo.10736650) | **CC BY 4.0** | `data/raw/open/ftir_plastics/` | 6.000 plastik spektrumu (`4 cm⁻¹` vs `8 cm⁻¹` çözünürlük domain shift) |
| 4 | **Archaeological Sediments FTIR Library** | Zenodo — [10.5281/zenodo.14170891](https://doi.org/10.5281/zenodo.14170891) | **CC BY 4.0** | `data/raw/open/archaeological_sediments/` | Thermo Nicolet iS5 **Transmission (iD1)** vs **ATR (iD7)** mod karşılaştırması |
| 5 | **Open Specy Validation & High-Throughput FTIR** | Zenodo — [10.5281/zenodo.15686092](https://doi.org/10.5281/zenodo.15686092), [10.5281/zenodo.10126851](https://doi.org/10.5281/zenodo.10126851) | **CC BY 4.0** *(alt kütüphaneler değişebilir)* | `data/raw/open/open_specy/` | Çoklu cihaz / laboratuvar kıyaslaması |
| 6 | **FTIR Spectroscopy of Irradiated 3D-Printed Plastics** | Mendeley Data — [10.17632/jcccyh5zf9.1](https://doi.org/10.17632/jcccyh5zf9.1) | **CC BY 4.0** | `data/raw/open/irradiated_plastics_mendeley/` | Işınlama dozuna bağlı polimer bozunma spektrumları |

---

## 3. Uygulanan Ortak Şema ve Pipeline Modülleri

`RAW` (RRUFF) ve `INFRA-ART` veri setleri artık taslak olarak değil, doğrudan çalıştırılabilir modüller halinde uygulanmıştır:
- **Yükleyiciler ([src/open_loaders.py](src/open_loaders.py)):**
  - `load_rruff_dataset(...)` ve `load_infra_art_dataset(...)` ham dosyaları okuyup istenen ortak uzun şemaya dönüştürür:
    `(id, sample_id, label, technique, instrument, source, wavenumber, intensity)`
- **Harmonizasyon ([src/harmonize.py](src/harmonize.py)):**
  - Birim dönüşümü (`%T → Absorbans`), kapsama filtresi (`452–3800 cm⁻¹`), `4 cm⁻¹` ortak grid enterpolasyonu (`838` öznitelik), kimyasal sınıf eşleştirme (`Carbonate`, `Sulfate`, `Silicate`, `Phosphate`, `Oxide_Hydroxide`) ve sızıntısız grup kimlikleri (`group_id`) üretir.
- **Modelleme ve Domain Shift ([src/train_eval.py](src/train_eval.py)):**
  - `StratifiedGroupKFold` ile sızıntısız temel model kıyaslaması (`Dummy`, `PLS-DA`, `LogisticRegression`, `LinearSVC`, `RandomForest`) ve **RRUFF ↔ INFRA-ART** + **Leave-One-Source-Out (LOSO)** domain shift deneylerini çalıştırır.
