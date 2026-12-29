# Veri Kaynakları ve Bilimsel Harmonizasyon (v6.0)

Bu belge, **Spektroskopi & Analitik Karakterizasyon Platformu (v6.0)** içinde kullanılan tüm açık erişimli FTIR, XRD ve TGA/DSC referans kaynaklarını, lisanslarını, temizlenmiş kayıt sayılarını ve veri sızıntısını önleyen dışlama kurallarını listeler.

> **Bilimsel Dürüstlük Kuralı:** Kendi laboratuvar / TÜBİTAK 2209-A ölçümleri (`OWN_TUBITAK_2209A`: `data/raw/own/` UV-Vis ve `data/raw/own_ftir/` ATR-FTIR) eğitim setine ve açık referans kütüphanesine **kesinlikle dahil edilmemiştir**.

---

## 1. FTIR Referans Kütüphanesi (`4.935` Seçkin Spektrum · `9` Açık Kaynak)

Tüm açık FTIR spektrumları ortak orta-IR ızgarasına (**452–3800 cm⁻¹**, 4 cm⁻¹ adım, **838 özellik**) harmonize edilmiş, `%T → Absorbans` dönüşümü uygulanmış, `CO₂ (2280–2400 cm⁻¹) + ALS Baseline + SNV` ön işlemesinden geçirilmiş, yakın kopyalar (`cos > 0.995`) elenmiş ve her `group_id` için en fazla **25** temsilci spektrum tutulmuştur (`total_nan_count = 0`, `2.997` benzersiz grup).

| Kaynak Kodu | Veri Seti / Kaynak | Bağlantı / DOI | Lisans / Erişim | v6.0 Nihai Kayıt | Baskın Sınıf(lar) |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `OPEN_SPECY` | Open Specy / Primpke HIDA FTIR | https://zenodo.org/records/7772572 | Açık Erişim (CC-BY) | **1.202** | `Polymer_Plastic`, `Natural_Herbal_Paint` |
| `INFRA-ART` | INFRA-ART Spectral Library | https://infraart.inoe.ro/ | Açık Araştırma | **1.052** | `Inorganic`, `Natural_Herbal_Paint` |
| `SWGDRUG` | SWGDRUG IR Library (v3.1, JCAMP) | https://www.swgdrug.org/ir.htm | Kamu Malı / Açık | **829** | `Organic_Pharma` |
| `RRUFF` | RRUFF Project IR Minerals | https://rruff.info/ | Açık Akademik | **711** | `Inorganic` |
| `NIST_IR` | NIST Chemistry WebBook (Yalnızca Yoğun Faz) | https://webbook.nist.gov/chemistry/ | NIST SRD / Açık | **397** | `Organic_Pharma`, `Polymer_Plastic`, `Inorganic` |
| `MNHN` | MNHN Paris ATR-FTIR (`MIN` + `ORG`) | https://zenodo.org/records/10658337 | Açık Erişim (CC-BY) | **352** | `Inorganic`, `Natural_Herbal_Paint` |
| `FLOPP` | FLOPP & FLOPP-e Microplastics ATR-FTIR | https://acs.figshare.com/articles/dataset/17070059 | CC-BY 4.0 | **246** | `Polymer_Plastic`, `Natural_Herbal_Paint` |
| `FASTEX_KCL` | FasTEX-KCL Textile & Fiber ATR-FTIR | https://github.com/reeha-parkar/FasTEX-KCL | Açık Akademik (GitHub) | **127** | `Polymer_Plastic`, `Natural_Herbal_Paint` |
| `QIB_FOOD` | QIBChemometrics ATR-FTIR Food Library | https://github.com/QIBChemometrics | CC0-1.0 | **19** | `Natural_Herbal_Paint` |
| **Toplam** | **`open_harmonized_v5_wide.csv`** | — | — | **4.935** | **4 Üst Sınıf** |

### Üst Sınıf Dağılımı (`material_superclass`)
- `Inorganic`: **1.670**
- `Polymer_Plastic`: **1.261**
- `Organic_Pharma`: **1.194**
- `Natural_Herbal_Paint`: **810**

### Uygulanan Kritik Veri Kalitesi Düzeltmeleri ve Dışlamalar
- **FLOPP MCT Dedektör Ölü Bölge Düzeltmesi:** Thermo Nicolet iN10 dosyalarında `399–675 cm⁻¹` aralığındaki sıfır dolgulu (`0.0% T`) ölü pikseller Absorbans dönüşümünde yapay `+4.0` uçurum ürettiğinden loader aşamasında baştaki/sondaki `≤ 0.1% T` ölü bölgeler kırpıldı (`34 → 246` benzersiz polimer/yaşlanmış varyant geri kazanıldı).
- **Open Specy Akıllı Geri Kazanım:** `ATR`, `Transmission` ve doyuma ulaşmamış (`max < 5.98`) `Reflectance` FTIR taramaları (`Itteration ∈ {0, 1}`) dahil edilip `cos > 0.995` kopya temizliği ve grup başına 25 tavanıyla **469 → 1.202** seçkin ticari polimer, kauçuk, kaplama ve doğal lif spektrumu korundu.
- **NIST Yoğun-Faz Kısıtı:** Yalnızca `solid / liquid / neat / film / KBr / ATR / pellet / crystal / mull` etiketli ve orta-IR (`≤ 675 cm⁻¹` – `≥ 3750 cm⁻¹`) kapsayan kayıtlar alındı; **gaz/buhar fazı spektrumları kesinlikle elendi** (`1.480` aday tarandı, `397` doğrulanmış yoğun-faz kayıt eklendi).
- **Dışlanan Veri Grupları:**
  - `OWN_TUBITAK_2209A`: Sızıntıyı ve aşırı uyumu önlemek için eğitim/referans dışı.
  - `FTIR_PLASTICS` (Zenodo 10736650): Open Specy ve FLOPP içinde zaten temsil edilen 6 temel plastiğin tekrarı olduğundan v4/v5'te çıkarıldı.
  - `MNHN GEOL` (`Rock_Mixture`, 50 kayıt): Saf olmayan kayaç karışımları olduğundan çıkarıldı.
  - `Latvian Herbal Medicines` (Zenodo 16892975): `access_right=restricted` nedeniyle otomatik indirme atlandı.
  - Yakın kopya elemesi (`cos > 0.995`): `OPEN_SPECY` 1.031, `RRUFF` 103, `FLOPP` 75, `FASTEX_KCL` 41, `INFRA-ART` 33, `MNHN` 10, `SWGDRUG` 3, `QIB_FOOD` 1 kayıt elendi.

---

## 2. XRD Kristal Faz Referans Kütüphanesi (`1.500` Faz · `479.8 KB`)

`models/xrd_peaks_ref.json` dosyası, hafif vektörize Bragg `d`-aralığı + bağıl şiddet araması için kompakt biçimde paketlenmiştir:
- **Sentetik Laboratuvar & Çekirdek Standartlar (`95` faz):** Yaygın fotokatalizör, yarı iletken, oksit, sülfür, fosfat, karbonat, perovskit (`LaFeO₃`, `BiFeO₃`, `BaTiO₃`, `SrTiO₃`, `LaAlO₃`), spinel (`CoFe₂O₄`, `NiFe₂O₄`, `ZnFe₂O₄`, `MgAl₂O₄`, `CuFe₂O₄`), katot (`LiFePO₄`, `LiCoO₂`, `LiMn₂O₄`), zeolit (`ZSM-5`, `Zeolite Y`, `Zeolite A`), seramik (`β-SiC`, `α-Si₃N₄`, `AlN`, `h-BN`, `WC`, `TiN`, `TiC`), metal (`α-Fe`, `Al`, `Ni`, `Ag`, `Au`, `Pt`, `Pd`, `Cu`), tuz, polimer ve API standartları (ICDD / literatür d-aralıkları).
- **COD / AMCSD Açık Mineral Kataloğu (`1.405` faz):** Crystallography Open Database (CC0) tabanlı ortam koşulları toz kırınım verilerinden (`cod_minerals_xrd.json`, yüksek T/P rafinasyonları hariç) en az 4 pikli temsilci mineraller seçilerek toplam **1.500 kristal faza** tamamlandı.

---

## 3. TGA / DSC Termal Referans Tablosu (`113` Madde · `54.2 KB`)

`src/tga_reference.py` modülü, literatür termal geçiş ve bozunma pencerelerini (`T_g`, `T_m`, bozunma basamakları, beklenen kalıntı %) deterministik ön ipucu olarak sunar:
- Nem, yüzey çözücü ve klasik inorganik hidrat / okzalat / nitrat / asetat / karbonat / hidroksit / fosfat öncülleri (`CaC₂O₄·H₂O`, `CuSO₄·5H₂O`, `Fe(NO₃)₃·9H₂O`, `Zn(CH₃COO)₂·2H₂O`, `Li₂CO₃`, `BaCO₃`, `CaCO₃`, `H₃BO₃` vb.)
- Emtia ve mühendislik polimerleri (`PE`, `PP`, `PS`, `PVC`, `PET`, `PMMA`, `PA6`, `PA66`, `PC`, `PTFE`, `ABS`, `PU`, `PVDF`, `PEEK`, `PPS`, `PEI`, `PSU`, `POM`, `PBT`, `PEN`, `PI`, `EVA`, `SAN`)
- Elastomerler ve termoset reçineler (`NR`, `SBR`, `EPDM`, `NBR`, `CR`, `TPU`, `PDMS`, `Epoxy`, `MF`, `PF`, `UF`)
- Biyopolimerler, doğal lifler ve karbonlu dolgular (`Selüloz`, `Kitosan`, `Aljinat`, `Jelatin`, `Lignin`, `PHB`, `İpek`, `Yün`, `Karbon Siyahı`)
- Farmasötik etkin maddeler (API) ve yardımcı maddeler (`Parasetamol`, `İbuprofen`, `Aspirin`, `Naproksen`, `Diklofenak-Na`, `Teofilin`, `Metformin HCl`, `Laktoz`, `Mannitol`, `Sorbitol`, `MCC`, `HPMC`, `CMC-Na`, `PVP`, `PEG`, `Glisin`, `D-Glikoz`)

> **Not:** Termal referans eşleşmeleri ısıtma hızı, atmosfer (`N₂` / hava) ve numune saflığına göre değişir; kesin madde tanımlaması yerine keşifsel ön rehber olarak sunulur.
