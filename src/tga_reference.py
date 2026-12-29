"""Lightweight deterministic TGA/DSC thermal reference database & event matcher.

Stores ~70 curated polymers, biopolymers, inorganic hydrates/carbonates/hydroxides,
and pharmaceutical/organic compounds with standard thermal event temperature windows
(< 50 KB total). Intended strictly for exploratory reference hints ("doğrulanmalı").
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ThermalReferenceEntry:
    """Single reference material with characteristic TGA/DSC thermal intervals."""

    code: str
    name_tr: str
    category: str
    tg_c: tuple[float, float] | None
    tm_c: tuple[float, float] | None
    events: tuple[tuple[float, float, str], ...]
    expected_residue_pct: tuple[float, float] | None = None
    notes_tr: str = ""


TGA_REFERENCE_TABLE: tuple[ThermalReferenceEntry, ...] = (
    # ------------------------------------------------------------------
    # 1. Surface Moisture & Inorganic Hydrates / Oxalates (Classic TGA)
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="SURFACE_MOISTURE",
        name_tr="Yüzey / Adsorbe Nem veya Düşük Kaynama Noktalı Çözücü",
        category="Nem / Çözücü",
        tg_c=None,
        tm_c=None,
        events=((35.0, 125.0, "Fiziksel adsorbe su veya uçucu çözücü desorpsiyonu"),),
        expected_residue_pct=None,
        notes_tr="Genellikle %1–10 kütle kaybı; 150 °C öncesi tamamlanır.",
    ),
    ThermalReferenceEntry(
        code="CASO4_2H2O",
        name_tr="Kalsiyum Sülfat Dihidrat (Jips, CaSO₄·2H₂O)",
        category="İnorganik Hidrat",
        tg_c=None,
        tm_c=None,
        events=(
            (95.0, 165.0, "Basamak 1: CaSO₄·0.5H₂O hemihidrata kısmi dehidrasyon (-1.5 H₂O)"),
            (160.0, 230.0, "Basamak 2: Anhidrat CaSO₄ oluşumu (-0.5 H₂O, toplam ~%20.9 kayıp)"),
        ),
        expected_residue_pct=(77.0, 81.0),
        notes_tr="İki ardışık dehidrasyon endotermi 120–210 °C aralığında tipiktir.",
    ),
    ThermalReferenceEntry(
        code="CUSO4_5H2O",
        name_tr="Bakır(II) Sülfat Pentahidrat (CuSO₄·5H₂O)",
        category="İnorganik Hidrat",
        tg_c=None,
        tm_c=None,
        events=(
            (60.0, 118.0, "Basamak 1–2: 2–4 mol kristal suyunun çıkışı"),
            (115.0, 165.0, "Basamak 2: Monohidrata geçiş"),
            (205.0, 275.0, "Basamak 3: Son 1 mol koordine suyun kaybı"),
            (640.0, 810.0, "Sülfat bozunması → CuO + SO₃/SO₂ çıkışı"),
        ),
        expected_residue_pct=(30.0, 65.0),
        notes_tr="800 °C altına dek ~%36 su kaybı, 700 °C üstünde sülfat ayrışması görülür.",
    ),
    ThermalReferenceEntry(
        code="CAC2O4_H2O",
        name_tr="Kalsiyum Okzalat Monohidrat (CaC₂O₄·H₂O)",
        category="İnorganik Okzalat (TGA Standardı)",
        tg_c=None,
        tm_c=None,
        events=(
            (125.0, 225.0, "Basamak 1: Kristal suyu kaybı (-H₂O, ~%12.3)"),
            (415.0, 535.0, "Basamak 2: Karbon monoksit çıkışı → CaCO₃ oluşumu (-CO, ~%19.2)"),
            (625.0, 790.0, "Basamak 3: Dekarboksilasyon → CaO oluşumu (-CO₂, ~%30.1)"),
        ),
        expected_residue_pct=(36.0, 41.0),
        notes_tr="3 net basamaklı klasik TGA kalibrasyon referans bileşiğidir.",
    ),
    ThermalReferenceEntry(
        code="MGSO4_7H2O",
        name_tr="Magnezyum Sülfat Heptahidrat (MgSO₄·7H₂O)",
        category="İnorganik Hidrat",
        tg_c=None,
        tm_c=None,
        events=(
            (55.0, 145.0, "Çoklu kristal su basamakları (-6 H₂O)"),
            (165.0, 310.0, "Son koordine H₂O çıkışı (-1 H₂O, toplam ~%51.2)"),
        ),
        expected_residue_pct=(46.0, 52.0),
    ),
    ThermalReferenceEntry(
        code="FESO4_7H2O",
        name_tr="Demir(II) Sülfat Heptahidrat (FeSO₄·7H₂O)",
        category="İnorganik Hidrat",
        tg_c=None,
        tm_c=None,
        events=(
            (55.0, 165.0, "Dehidrasyon basamakları (~%45.3 H₂O kaybı)"),
            (520.0, 710.0, "Sülfat bozunması → Fe₂O₃ + SOₓ"),
        ),
        expected_residue_pct=(27.0, 33.0),
    ),
    ThermalReferenceEntry(
        code="ZN_AC2_2H2O",
        name_tr="Çinko Asetat Dihidrat (Zn(CH₃COO)₂·2H₂O)",
        category="İnorganik / Öncül Tuz",
        tg_c=None,
        tm_c=(235.0, 250.0),
        events=(
            (65.0, 140.0, "Kristal su çıkışı (-2 H₂O, ~%16.4)"),
            (220.0, 360.0, "Asetat bozunması / kısmi süblimasyon → ZnO oluşumu"),
        ),
        expected_residue_pct=(28.0, 40.0),
    ),
    ThermalReferenceEntry(
        code="ZN_NO3_6H2O",
        name_tr="Çinko Nitrat Hekzahidrat (Zn(NO₃)₂·6H₂O)",
        category="İnorganik / Öncül Tuz",
        tg_c=None,
        tm_c=(35.0, 40.0),
        events=(
            (75.0, 195.0, "Eriyik halde dehidrasyon ve kısmi hidroliz"),
            (210.0, 360.0, "Nitrat bozunması → ZnO + NOₓ çıkışı"),
        ),
        expected_residue_pct=(25.0, 31.0),
    ),
    ThermalReferenceEntry(
        code="BACL2_2H2O",
        name_tr="Baryum Klorür Dihidrat (BaCl₂·2H₂O)",
        category="İnorganik Hidrat",
        tg_c=None,
        tm_c=(955.0, 965.0),
        events=(
            (70.0, 130.0, "Basamak 1: -1 H₂O (~%7.4)"),
            (130.0, 190.0, "Basamak 2: Anhidrat BaCl₂ (-1 H₂O, toplam ~%14.7)"),
        ),
        expected_residue_pct=(83.0, 87.0),
    ),

    # ------------------------------------------------------------------
    # 2. Inorganic Carbonates, Hydroxides, Oxides & Salts
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="CACO3",
        name_tr="Kalsiyum Karbonat (Kalsit / Aragonit, CaCO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=None,
        events=((645.0, 860.0, "CaCO₃ → CaO + CO₂↑ dekarboksilasyonu (~%44.0 kütle kaybı)"),),
        expected_residue_pct=(54.0, 58.0),
        notes_tr="650–850 °C arasında keskin tek basamak kayıp ve ~%56 CaO kalıntısı tipiktir.",
    ),
    ThermalReferenceEntry(
        code="MGCO3",
        name_tr="Magnezyum Karbonat (Manyezit, MgCO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=None,
        events=((370.0, 570.0, "MgCO₃ → MgO + CO₂↑ bozunması (~%52.2 kayıp)"),),
        expected_residue_pct=(45.0, 50.0),
    ),
    ThermalReferenceEntry(
        code="NAHCO3",
        name_tr="Sodyum Bikarbonat (NaHCO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=None,
        events=((110.0, 210.0, "2 NaHCO₃ → Na₂CO₃ + H₂O↑ + CO₂↑ (~%36.9 kayıp)"),),
        expected_residue_pct=(61.0, 65.0),
    ),
    ThermalReferenceEntry(
        code="MG_OH_2",
        name_tr="Magnezyum Hidroksit (Brusit, Mg(OH)₂)",
        category="İnorganik Hidroksit / Alev Geciktirici",
        tg_c=None,
        tm_c=None,
        events=((320.0, 445.0, "Mg(OH)₂ → MgO + H₂O↑ dehidroksilasyonu (~%30.9 kayıp)"),),
        expected_residue_pct=(67.0, 71.0),
    ),
    ThermalReferenceEntry(
        code="AL_OH_3",
        name_tr="Alüminyum Hidroksit (Gibsit, Al(OH)₃)",
        category="İnorganik Hidroksit / Alev Geciktirici",
        tg_c=None,
        tm_c=None,
        events=((215.0, 355.0, "2 Al(OH)₃ → Al₂O₃ + 3 H₂O↑ dehidroksilasyonu (~%34.6 kayıp)"),),
        expected_residue_pct=(63.0, 68.0),
    ),
    ThermalReferenceEntry(
        code="CA_OH_2",
        name_tr="Kalsiyum Hidroksit (Portlandit, Ca(OH)₂)",
        category="İnorganik Hidroksit",
        tg_c=None,
        tm_c=None,
        events=((380.0, 515.0, "Ca(OH)₂ → CaO + H₂O↑ dehidroksilasyonu (~%24.3 kayıp)"),),
        expected_residue_pct=(73.0, 78.0),
    ),
    ThermalReferenceEntry(
        code="FEOOH",
        name_tr="Demir Oksihidroksit (Goetit, α-FeOOH)",
        category="İnorganik Hidroksit",
        tg_c=None,
        tm_c=None,
        events=((230.0, 370.0, "2 FeOOH → α-Fe₂O₃ + H₂O↑ (~%10.1 kayıp)"),),
        expected_residue_pct=(88.0, 92.0),
    ),
    ThermalReferenceEntry(
        code="NH4_2SO4",
        name_tr="Amonyum Sülfat ((NH₄)₂SO₄)",
        category="İnorganik Amonyum Tuzu",
        tg_c=None,
        tm_c=None,
        events=(
            (230.0, 345.0, "NH₄HSO₄ ara ürünü üzerinden NH₃↑ çıkışı"),
            (350.0, 445.0, "Tam uçuculaşma / termal bozunma"),
        ),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="NH4CL",
        name_tr="Amonyum Klorür (NH₄Cl)",
        category="İnorganik Amonyum Tuzu",
        tg_c=None,
        tm_c=None,
        events=((210.0, 355.0, "Süblimasyon ve NH₃ + HCl ayrışması (~%100 kayıp)"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="KAOLINITE",
        name_tr="Kaolinit Kili (Al₂Si₂O₅(OH)₄)",
        category="Silikat / Kil Minerali",
        tg_c=None,
        tm_c=None,
        events=((450.0, 630.0, "Yapısal OH gruplarının metakaoline dehidroksilasyonu (~%13.9 kayıp)"),),
        expected_residue_pct=(84.0, 88.0),
    ),
    ThermalReferenceEntry(
        code="THERMALLY_STABLE_OXIDE",
        name_tr="Yüksek Kararlılıklı Metal Oksit / Seramik (ZnO, TiO₂, SiO₂, Al₂O₃, Fe₂O₃)",
        category="Termal Kararlı İnorganik",
        tg_c=None,
        tm_c=None,
        events=((40.0, 150.0, "Yalnızca düşük oranlı (%0.5–5) yüzey nemi/hidroksil desorpsiyonu"),),
        expected_residue_pct=(92.0, 100.0),
        notes_tr="800 °C'de >%92 kalıntı saf metal oksit veya nanokompozit çekirdeğiyle uyumludur.",
    ),
    ThermalReferenceEntry(
        code="MOF_ZIF8",
        name_tr="ZIF-8 / Zeolitik İmidazolat Kafes Yapısı",
        category="MOF / Hibrit Katalizör",
        tg_c=None,
        tm_c=None,
        events=(
            (60.0, 200.0, "Gözenek içi misafir çözücü/nem çıkışı"),
            (450.0, 660.0, "2-Metilimidazolat bağlayıcı bozunması → ZnO/N-C kalıntı"),
        ),
        expected_residue_pct=(34.0, 46.0),
    ),

    # ------------------------------------------------------------------
    # 3. Synthetic Commodity & Engineering Polymers (TGA + DSC)
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="LDPE",
        name_tr="Düşük Yoğunluklu Polietilen (LDPE)",
        category="Poliolefin Polimer",
        tg_c=(-130.0, -100.0),
        tm_c=(105.0, 118.0),
        events=((390.0, 505.0, "Tek basamak hidrokarbon zincir bölünmesi (%98–100 kayıp)"),),
        expected_residue_pct=(0.0, 2.5),
    ),
    ThermalReferenceEntry(
        code="HDPE",
        name_tr="Yüksek Yoğunluklu Polietilen (HDPE)",
        category="Poliolefin Polimer",
        tg_c=(-125.0, -95.0),
        tm_c=(128.0, 138.0),
        events=((415.0, 515.0, "Tek basamak yüksek sıcaklık zincir pirolizi"),),
        expected_residue_pct=(0.0, 2.5),
    ),
    ThermalReferenceEntry(
        code="PP",
        name_tr="Polipropilen (PP)",
        category="Poliolefin Polimer",
        tg_c=(-20.0, 5.0),
        tm_c=(160.0, 171.0),
        events=((375.0, 485.0, "Tek basamak termal/termo-oksidatif bozunma"),),
        expected_residue_pct=(0.0, 2.5),
    ),
    ThermalReferenceEntry(
        code="PS",
        name_tr="Polistiren (PS)",
        category="Stirenik Polimer",
        tg_c=(92.0, 108.0),
        tm_c=None,
        events=((360.0, 455.0, "Stiren monomer ve oligomerlerine depolimerizasyon"),),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="PVC",
        name_tr="Polivinil Klorür (PVC)",
        category="Halojenli Polimer",
        tg_c=(78.0, 88.0),
        tm_c=None,
        events=(
            (245.0, 355.0, "Basamak 1: Dehidroklorinasyon (-HCl, ~%56–62 kayıp)"),
            (415.0, 530.0, "Basamak 2: Konjuge polien omurga parçalanması"),
        ),
        expected_residue_pct=(8.0, 22.0),
        notes_tr="250–350 °C arası ~%58 keskin basamak PVC için ayırt edicidir.",
    ),
    ThermalReferenceEntry(
        code="PET",
        name_tr="Polietilen Tereftalat (PET)",
        category="Polyester",
        tg_c=(69.0, 82.0),
        tm_c=(245.0, 265.0),
        events=((385.0, 495.0, "Ester bağı rastgele bölünmesi (karbonlaşma kalıntılı)"),),
        expected_residue_pct=(8.0, 19.0),
    ),
    ThermalReferenceEntry(
        code="PMMA",
        name_tr="Polimetil Metakrilat (PMMA)",
        category="Akrilik Polimer",
        tg_c=(98.0, 112.0),
        tm_c=None,
        events=((280.0, 425.0, "Metil metakrilat monomerine neredeyse tam depolimerizasyon"),),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="PA6",
        name_tr="Poliamid 6 (Naylon 6, PA6)",
        category="Poliamid",
        tg_c=(45.0, 62.0),
        tm_c=(215.0, 228.0),
        events=(
            (55.0, 130.0, "Hafif nem kaybı (%1–4)"),
            (380.0, 490.0, "Amit bağı bölünmesi ve kaprolaktam çıkışı"),
        ),
        expected_residue_pct=(0.0, 4.0),
    ),
    ThermalReferenceEntry(
        code="PA66",
        name_tr="Poliamid 6,6 (Naylon 66, PA66)",
        category="Poliamid",
        tg_c=(48.0, 65.0),
        tm_c=(255.0, 268.0),
        events=((385.0, 495.0, "Poliamid zincir bozunması"),),
        expected_residue_pct=(0.5, 5.0),
    ),
    ThermalReferenceEntry(
        code="PC",
        name_tr="Polikarbonat (Bisfenol-A PC)",
        category="Mühendislik Polimeri",
        tg_c=(142.0, 155.0),
        tm_c=None,
        events=((450.0, 575.0, "Yüksek kararlılık ve aromatik kömürleşme (~%20–28 char)"),),
        expected_residue_pct=(18.0, 30.0),
    ),
    ThermalReferenceEntry(
        code="PTFE",
        name_tr="Politetrafloroetilen (PTFE / Teflon)",
        category="Floropolimer",
        tg_c=None,
        tm_c=(322.0, 338.0),
        events=((500.0, 625.0, "Çok yüksek sıcaklıkta TFE monomerine depolimerizasyon"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="ABS",
        name_tr="Akrilonitril Bütadien Stiren (ABS)",
        category="Stirenik Kopolimer",
        tg_c=(95.0, 110.0),
        tm_c=None,
        events=((365.0, 480.0, "Stiren/bütadien/akrilonitril fazlarının ardışık bozunması"),),
        expected_residue_pct=(1.0, 6.0),
    ),
    ThermalReferenceEntry(
        code="PU",
        name_tr="Poliüretan (PU)",
        category="Üretan / Elastomer",
        tg_c=(-50.0, 10.0),
        tm_c=None,
        events=(
            (240.0, 345.0, "Basamak 1: Üretan (sert segment) bağı ayrışması"),
            (350.0, 460.0, "Basamak 2: Poliol (yumuşak segment) bozunması"),
        ),
        expected_residue_pct=(1.0, 10.0),
    ),
    ThermalReferenceEntry(
        code="EPOXY",
        name_tr="Epoksi Reçine (Kürlenmiş Termoset)",
        category="Termoset Reçine",
        tg_c=(65.0, 165.0),
        tm_c=None,
        events=((310.0, 470.0, "Çapraz bağlı ağ yapının pirolizi (karbon kalıntılı)"),),
        expected_residue_pct=(10.0, 25.0),
    ),
    ThermalReferenceEntry(
        code="PDMS",
        name_tr="Polidimetilsiloksan / Silikon Elastomer",
        category="Silikon Polimer",
        tg_c=(-128.0, -118.0),
        tm_c=(-45.0, -35.0),
        events=((380.0, 610.0, "Siklik siloksan çıkışı; hava atmosferinde yüksek SiO₂ kalıntısı"),),
        expected_residue_pct=(25.0, 60.0),
    ),
    ThermalReferenceEntry(
        code="PVDF",
        name_tr="Poliviniliden Florür (PVDF)",
        category="Floropolimer",
        tg_c=(-42.0, -32.0),
        tm_c=(162.0, 178.0),
        events=((415.0, 520.0, "Dehidroflorinasyon (-HF) ve karbonlaşma"),),
        expected_residue_pct=(22.0, 38.0),
    ),
    ThermalReferenceEntry(
        code="PVA",
        name_tr="Polivinil Alkol (PVA)",
        category="Suda Çözünür Polimer / Biyomedikal",
        tg_c=(70.0, 88.0),
        tm_c=(190.0, 232.0),
        events=(
            (50.0, 130.0, "Adsorbe su kaybı (%2–7)"),
            (250.0, 375.0, "Ana bozunma: Yan -OH dehidrasyonu ve polien oluşumu"),
            (385.0, 490.0, "Karbon omurga oksidasyonu/parçalanması"),
        ),
        expected_residue_pct=(2.0, 10.0),
    ),
    ThermalReferenceEntry(
        code="PVP",
        name_tr="Polivinilpirolidon (PVP K30/K90)",
        category="Farmasötik Taşıyıcı Polimer",
        tg_c=(150.0, 180.0),
        tm_c=None,
        events=(
            (50.0, 130.0, "Higroskopik nem çıkışı (%4–12)"),
            (370.0, 475.0, "Pirolidon halkası ve ana zincir bozunması"),
        ),
        expected_residue_pct=(1.0, 7.0),
    ),
    ThermalReferenceEntry(
        code="PEG",
        name_tr="Polietilen Glikol (PEG 4000/6000/10000)",
        category="Farmasötik Polimer / Yüzey Aktif",
        tg_c=None,
        tm_c=(54.0, 67.0),
        events=((330.0, 445.0, "Polieter zincir bozunması (düşük kalıntı)"),),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="PLA",
        name_tr="Polilaktik Asit (PLA)",
        category="Biyobozunur Polyester",
        tg_c=(55.0, 65.0),
        tm_c=(150.0, 178.0),
        events=((305.0, 395.0, "Laktit/ester zincir bölünmesi (~%98–100 kayıp)"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="PCL",
        name_tr="Polikaprolakton (PCL)",
        category="Biyobozunur Polyester",
        tg_c=(-65.0, -55.0),
        tm_c=(56.0, 65.0),
        events=((355.0, 445.0, "Tek basamak termal bozunma"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="PAN",
        name_tr="Poliakrilonitril (PAN)",
        category="Akrilik / Karbon Fiber Öncülü",
        tg_c=(85.0, 105.0),
        tm_c=None,
        events=(
            (260.0, 340.0, "Nitril (-C≡N) halkalaşması (DSC'de keskin ekzoterm + küçük kütle kaybı)"),
            (350.0, 520.0, "Karbonizasyon / yan gaz çıkışı"),
        ),
        expected_residue_pct=(40.0, 58.0),
    ),

    # ------------------------------------------------------------------
    # 4. Biopolymers, Polysaccharides & Elastomers
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="CELLULOSE",
        name_tr="Selüloz / Mikrokristalin Selüloz (MCC)",
        category="Polisakkarit / Farmasötik Eksipiyan",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 120.0, "Bağlı nem desorpsiyonu (%3–7)"),
            (295.0, 385.0, "Glikozidik bağ bozunması / levoglukozan çıkışı (%70–85)"),
        ),
        expected_residue_pct=(5.0, 18.0),
    ),
    ThermalReferenceEntry(
        code="HEMICELLULOSE",
        name_tr="Hemiselüloz / Ksilitan Benzeri Biyokütle Bileşeni",
        category="Biyokütle / Polisakkarit",
        tg_c=None,
        tm_c=None,
        events=((215.0, 315.0, "Dallı polisakkarit zincirlerinin erken pirolizi"),),
        expected_residue_pct=(15.0, 28.0),
    ),
    ThermalReferenceEntry(
        code="STARCH",
        name_tr="Nişasta (Amiloz / Amilopektin)",
        category="Polisakkarit / Eksipiyan",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 130.0, "Higroskopik nem çıkışı (%8–13)"),
            (270.0, 355.0, "Termal depolimerizasyon (~%65–75)"),
        ),
        expected_residue_pct=(10.0, 22.0),
    ),
    ThermalReferenceEntry(
        code="CHITOSAN",
        name_tr="Kitosan (Chitosan)",
        category="Biyopolimer",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 130.0, "Su molekülleri desorpsiyonu (%6–12)"),
            (265.0, 345.0, "Amin/asetamit halkalarının bozunması (~%45–55)"),
        ),
        expected_residue_pct=(22.0, 36.0),
    ),
    ThermalReferenceEntry(
        code="ALGINATE",
        name_tr="Sodyum Aljinat",
        category="Biyopolimer / Hidrojeller",
        tg_c=None,
        tm_c=None,
        events=(
            (50.0, 135.0, "Nem çıkışı (%10–15)"),
            (215.0, 305.0, "Polisakkarit omurga parçalanması"),
            (600.0, 780.0, "Oluşan Na₂CO₃ kalıntı dönüşümü"),
        ),
        expected_residue_pct=(25.0, 42.0),
    ),
    ThermalReferenceEntry(
        code="GELATIN",
        name_tr="Jelatin / Kollajen Protein Matrisi",
        category="Protein Biyopolimer",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 130.0, "Bağlı su kaybı (%8–12)"),
            (260.0, 390.0, "Peptit bağı denatürasyon ve bozunması"),
        ),
        expected_residue_pct=(15.0, 25.0),
    ),
    ThermalReferenceEntry(
        code="LIGNIN",
        name_tr="Lignin (Aromatik Biyokütle Polimeri)",
        category="Biyokütle / Aromatik Polimer",
        tg_c=(130.0, 175.0),
        tm_c=None,
        events=((220.0, 560.0, "Geniş sıcaklık aralığında yavaş karbonlaşma (%35–48 char)"),),
        expected_residue_pct=(30.0, 48.0),
    ),
    ThermalReferenceEntry(
        code="NATURAL_RUBBER",
        name_tr="Doğal Kauçuk (Poliizopren, NR)",
        category="Elastomer",
        tg_c=(-75.0, -65.0),
        tm_c=None,
        events=((340.0, 435.0, "İzopren oligomerlerine zincir kırılması"),),
        expected_residue_pct=(0.0, 5.0),
    ),
    ThermalReferenceEntry(
        code="SBR",
        name_tr="Stiren-Bütadien Kauçuğu (SBR)",
        category="Elastomer",
        tg_c=(-58.0, -45.0),
        tm_c=None,
        events=((390.0, 495.0, "Vulkanize/ham kauçuk matris bozunması"),),
        expected_residue_pct=(0.0, 8.0),
    ),
    ThermalReferenceEntry(
        code="EPDM",
        name_tr="EPDM Kauçuğu",
        category="Elastomer",
        tg_c=(-60.0, -48.0),
        tm_c=None,
        events=((410.0, 505.0, "Hidrokarbon kauçuk bozunması"),),
        expected_residue_pct=(0.0, 6.0),
    ),
    ThermalReferenceEntry(
        code="NBR",
        name_tr="Akrilonitril-Bütadien Kauçuğu (NBR)",
        category="Elastomer",
        tg_c=(-40.0, -15.0),
        tm_c=None,
        events=((395.0, 495.0, "Nitril elastomer zincir parçalanması"),),
        expected_residue_pct=(4.0, 14.0),
    ),

    # ------------------------------------------------------------------
    # 5. Pharmaceuticals, Excipients & Small Organic Solids (DSC + TGA)
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="PARACETAMOL",
        name_tr="Parasetamol (Asetaminofen)",
        category="Farmasötik Etkin Madde (API)",
        tg_c=(20.0, 26.0),
        tm_c=(167.0, 173.0),
        events=((225.0, 355.0, "Tek basamak organik bozunma/buharlaşma"),),
        expected_residue_pct=(0.0, 4.0),
    ),
    ThermalReferenceEntry(
        code="IBUPROFEN",
        name_tr="İbuprofen",
        category="Farmasötik Etkin Madde (API)",
        tg_c=None,
        tm_c=(74.0, 79.0),
        events=((180.0, 285.0, "Düşük sıcaklıkta buharlaşma ve bozunma"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="ASPIRIN",
        name_tr="Asetilsalisilik Asit (Aspirin)",
        category="Farmasötik Etkin Madde (API)",
        tg_c=None,
        tm_c=(134.0, 141.0),
        events=(
            (140.0, 220.0, "Basamak 1: Deasetilasyon (-CH₃COOH, ~%33)"),
            (225.0, 360.0, "Basamak 2: Salisilik asit kondensasyonu/buharlaşması"),
        ),
        expected_residue_pct=(0.0, 5.0),
    ),
    ThermalReferenceEntry(
        code="CAFFEINE",
        name_tr="Kafein (Anhidrit)",
        category="Farmasötik Etkin Madde (API)",
        tg_c=None,
        tm_c=(233.0, 240.0),
        events=((195.0, 285.0, "Keskin süblimasyon / buharlaşma (%98–100 kayıp)"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="METFORMIN_HCL",
        name_tr="Metformin Hidroklorür",
        category="Farmasötik Etkin Madde (API)",
        tg_c=None,
        tm_c=(221.0, 227.0),
        events=(
            (225.0, 315.0, "Erimeyle eşzamanlı deaminasyon / HCl kaybı"),
            (320.0, 500.0, "Biguanid halkalarının ileri parçalanması"),
        ),
        expected_residue_pct=(2.0, 15.0),
    ),
    ThermalReferenceEntry(
        code="SALICYLIC_ACID",
        name_tr="Salisilik Asit",
        category="Organik Asit / API Öncülü",
        tg_c=None,
        tm_c=(157.0, 161.0),
        events=((165.0, 255.0, "Süblimasyon ve dekarboksilasyon"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="LACTOSE_MONOHYDRATE",
        name_tr="α-Laktoz Monohidrat",
        category="Farmasötik Eksipiyan",
        tg_c=None,
        tm_c=(210.0, 219.0),
        events=(
            (125.0, 162.0, "Basamak 1: Kristal su çıkışı (-1 H₂O, ~%5.0; keskin DSC endotermi ~145 °C)"),
            (220.0, 325.0, "Basamak 2: Erime sonrası karamelizasyon/bozunma"),
        ),
        expected_residue_pct=(12.0, 22.0),
        notes_tr="140–150 °C dehidrasyon endotermi + ~214 °C erime çifti klasik laktoz monohidrat imzasıdır.",
    ),
    ThermalReferenceEntry(
        code="MANNITOL",
        name_tr="D-Mannitol",
        category="Farmasötik Eksipiyan / Poliol",
        tg_c=None,
        tm_c=(164.0, 170.0),
        events=((255.0, 365.0, "Poliol buharlaşma / bozunması"),),
        expected_residue_pct=(0.0, 4.0),
    ),
    ThermalReferenceEntry(
        code="SUCROSE",
        name_tr="Sükroz (Sakkaroz)",
        category="Şeker / Karbonhidrat",
        tg_c=None,
        tm_c=(183.0, 192.0),
        events=((195.0, 295.0, "Erimeyle örtüşen karamelizasyon ve dehidrasyon"),),
        expected_residue_pct=(15.0, 28.0),
    ),
    ThermalReferenceEntry(
        code="CITRIC_ACID_MONO",
        name_tr="Sitrik Asit (Monohidrat / Anhidrat)",
        category="Organik Asit / Eksipiyan",
        tg_c=None,
        tm_c=(151.0, 156.0),
        events=(
            (55.0, 115.0, "Monohidrat su kaybı (~%8.6)"),
            (175.0, 265.0, "İtakonik/akonitik anhidrite dekompozisyon"),
        ),
        expected_residue_pct=(0.0, 4.0),
    ),
    ThermalReferenceEntry(
        code="ASCORBIC_ACID",
        name_tr="L-Askorbik Asit (C Vitamini)",
        category="Organik Asit / Vitamin",
        tg_c=None,
        tm_c=(188.0, 194.0),
        events=((192.0, 275.0, "Erime noktasında başlayan hızlı bozunma"),),
        expected_residue_pct=(12.0, 26.0),
    ),
    ThermalReferenceEntry(
        code="STEARIC_ACID",
        name_tr="Stearik Asit",
        category="Yağ Asidi / Kaydırıcı",
        tg_c=None,
        tm_c=(67.0, 72.0),
        events=((215.0, 325.0, "Buharlaşma / termal bozunma"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="MG_STEARATE",
        name_tr="Magnezyum Stearat",
        category="Farmasötik Kaydırıcı Eksipiyan",
        tg_c=None,
        tm_c=(105.0, 128.0),
        events=(
            (75.0, 130.0, "Hidrat suyu çıkışı (~%3–5)"),
            (300.0, 455.0, "Stearat zincirlerinin bozunması → MgO kalıntı"),
        ),
        expected_residue_pct=(7.0, 13.0),
    ),
    ThermalReferenceEntry(
        code="UREA",
        name_tr="Üre (CO(NH₂)₂)",
        category="Organik Azotlu Bileşik",
        tg_c=None,
        tm_c=(131.0, 136.0),
        events=(
            (150.0, 235.0, "Biyüret / siyanürik asit oluşumu (-NH₃)"),
            (250.0, 390.0, "Tam bozunma"),
        ),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="METHYL_VIOLET_DYE",
        name_tr="Kristal Viyole / Metil Viyole Boyar Maddesi",
        category="Organik Boyar Madde",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 130.0, "Adsorbe nem çıkışı"),
            (220.0, 380.0, "Triarilmetan boya kromofor parçalanması"),
            (420.0, 620.0, "Aromatik karbon kalıntısı oksidasyonu"),
        ),
        expected_residue_pct=(0.0, 12.0),
    ),
    ThermalReferenceEntry(
        code="HPMC",
        name_tr="Hidroksipropil Metilselüloz (HPMC)",
        category="Farmasötik Matris Polimeri",
        tg_c=(160.0, 190.0),
        tm_c=None,
        events=(
            (45.0, 120.0, "Hafif nem kaybı (%2–6)"),
            (290.0, 390.0, "Selüloz eter zincir pirolizi"),
        ),
        expected_residue_pct=(5.0, 15.0),
    ),
    ThermalReferenceEntry(
        code="CARBON_BLACK_CHAR",
        name_tr="Karbon Siyahı / Grafen / Biyokömür (Hava Atmosferinde)",
        category="Karbonlu Dolgu",
        tg_c=None,
        tm_c=None,
        events=((540.0, 740.0, "Hava/oksijen altında elementel karbon yanması (N₂ altında kararlı)"),),
        expected_residue_pct=None,
        notes_tr="İnert N₂ altında bozunmazken hava atmosferinde 550–700 °C'de ekzotermik yanma verir.",
    ),
    # ------------------------------------------------------------------
    # 6. v6.0 Expansion: Engineering Polymers, Resins, Salts & Pharma
    # ------------------------------------------------------------------
    ThermalReferenceEntry(
        code="PEEK",
        name_tr="Polieter Eter Keton (PEEK)",
        category="Mühendislik Polimeri",
        tg_c=(138.0, 150.0),
        tm_c=(335.0, 350.0),
        events=((545.0, 625.0, "Aromatik zincir ayrışması (~%45–55 karbon kalıntı N₂ altında)"),),
        expected_residue_pct=(40.0, 56.0),
        notes_tr="Yüksek sıcaklığa dayanıklı yarı kristal mühendislik termoplastiği.",
    ),
    ThermalReferenceEntry(
        code="PPS",
        name_tr="Polifenilen Sülfür (PPS)",
        category="Mühendislik Polimeri",
        tg_c=(85.0, 95.0),
        tm_c=(278.0, 290.0),
        events=((490.0, 595.0, "Aromatik-sülfür bağı pirolizi (yüksek char)"),),
        expected_residue_pct=(36.0, 52.0),
    ),
    ThermalReferenceEntry(
        code="PEI",
        name_tr="Polieterimid (PEI / Ultem)",
        category="Mühendislik Polimeri",
        tg_c=(210.0, 222.0),
        tm_c=None,
        events=((510.0, 600.0, "İmid ve eter köprüleri bozunması"),),
        expected_residue_pct=(42.0, 58.0),
    ),
    ThermalReferenceEntry(
        code="PSU",
        name_tr="Polisülfon (PSU)",
        category="Mühendislik Polimeri",
        tg_c=(180.0, 192.0),
        tm_c=None,
        events=((485.0, 570.0, "Sülfon grubu kaybı (SO₂) ve aromatik parçalanma"),),
        expected_residue_pct=(28.0, 42.0),
    ),
    ThermalReferenceEntry(
        code="POM",
        name_tr="Polioksimetilen (POM / Asetal)",
        category="Mühendislik Polimeri",
        tg_c=(-75.0, -55.0),
        tm_c=(163.0, 178.0),
        events=((280.0, 385.0, "Formaldehit açığa çıkararak tek basamaklı depolimerizasyon"),),
        expected_residue_pct=(0.0, 3.0),
    ),
    ThermalReferenceEntry(
        code="PBT",
        name_tr="Polibütilen Tereftalat (PBT)",
        category="Mühendislik Polimeri",
        tg_c=(40.0, 58.0),
        tm_c=(220.0, 232.0),
        events=((370.0, 445.0, "Ester bağı kopması ve bütadien/CO₂ çıkışı"),),
        expected_residue_pct=(2.0, 12.0),
    ),
    ThermalReferenceEntry(
        code="PEN",
        name_tr="Polietilen Naftalat (PEN)",
        category="Mühendislik Polimeri",
        tg_c=(115.0, 126.0),
        tm_c=(262.0, 274.0),
        events=((410.0, 495.0, "Naftalat ester ayrışması"),),
        expected_residue_pct=(10.0, 22.0),
    ),
    ThermalReferenceEntry(
        code="PPO_PPE",
        name_tr="Polifenilen Oksit (PPO / PPE)",
        category="Mühendislik Polimeri",
        tg_c=(205.0, 218.0),
        tm_c=None,
        events=((435.0, 515.0, "Eter köprüsü yeniden düzenlenmesi ve piroliz"),),
        expected_residue_pct=(22.0, 36.0),
    ),
    ThermalReferenceEntry(
        code="PI_KAPTON",
        name_tr="Poliimid (PI / Kapton Tipi)",
        category="Mühendislik Polimeri",
        tg_c=(355.0, 405.0),
        tm_c=None,
        events=((540.0, 660.0, "İmid halkası karbonizasyonu"),),
        expected_residue_pct=(48.0, 64.0),
    ),
    ThermalReferenceEntry(
        code="EVA",
        name_tr="Etilen Vinil Asetat (EVA Kopolimeri)",
        category="Kopolimer / Elastomer",
        tg_c=(-30.0, -5.0),
        tm_c=(60.0, 102.0),
        events=(
            (315.0, 390.0, "Basamak 1: Vinil asetattan asetik asit eliminasyonu"),
            (425.0, 505.0, "Basamak 2: Hidrokarbon ana zincir parçalanması"),
        ),
        expected_residue_pct=(0.0, 4.0),
    ),
    ThermalReferenceEntry(
        code="SAN",
        name_tr="Stiren Akrilonitril Kopolimeri (SAN)",
        category="Kopolimer / Mühendislik",
        tg_c=(102.0, 114.0),
        tm_c=None,
        events=((365.0, 455.0, "Stiren/akrilonitril ana zincir bozunması"),),
        expected_residue_pct=(0.0, 8.0),
    ),
    ThermalReferenceEntry(
        code="CR_NEOPRENE",
        name_tr="Polikloropren (Neopren Kauçuk)",
        category="Elastomer",
        tg_c=(-48.0, -35.0),
        tm_c=None,
        events=(
            (285.0, 385.0, "Basamak 1: Dehidroklorürasyon (-HCl)"),
            (420.0, 520.0, "Basamak 2: Klorlu kauçuk ana zincir parçalanması"),
        ),
        expected_residue_pct=(12.0, 30.0),
    ),
    ThermalReferenceEntry(
        code="TPU",
        name_tr="Termoplastik Poliüretan (TPU)",
        category="Elastomer",
        tg_c=(-45.0, -15.0),
        tm_c=(155.0, 215.0),
        events=(
            (280.0, 365.0, "Basamak 1: Sert üretan segmenti ayrışması"),
            (375.0, 470.0, "Basamak 2: Yumuşak poliol/ester segment bozunması"),
        ),
        expected_residue_pct=(0.0, 8.0),
    ),
    ThermalReferenceEntry(
        code="MELAMINE_FORM",
        name_tr="Melamin-Formaldehit Reçinesi (MF)",
        category="Termoset Reçine",
        tg_c=None,
        tm_c=None,
        events=(
            (60.0, 140.0, "Adsorbe nem ve artık formaldehit çıkışı"),
            (330.0, 460.0, "Çapraz bağlı triazin ağı ayrışması"),
        ),
        expected_residue_pct=(24.0, 45.0),
    ),
    ThermalReferenceEntry(
        code="PHENOLIC_RESIN",
        name_tr="Fenolik Reçine (Bakalit / Novolak)",
        category="Termoset Reçine",
        tg_c=(110.0, 165.0),
        tm_c=None,
        events=(
            (180.0, 280.0, "Artık kürleşme / nem ve düşük kütleli uçucular"),
            (400.0, 620.0, "Metilen köprülerinin karbonizasyonu"),
        ),
        expected_residue_pct=(45.0, 68.0),
    ),
    ThermalReferenceEntry(
        code="UREA_FORM",
        name_tr="Üre-Formaldehit Reçinesi (UF)",
        category="Termoset Reçine",
        tg_c=None,
        tm_c=None,
        events=(
            (55.0, 130.0, "Nem çıkışı"),
            (235.0, 345.0, "Ana üre-metilen zinciri ayrışması"),
        ),
        expected_residue_pct=(12.0, 28.0),
    ),
    ThermalReferenceEntry(
        code="PHB",
        name_tr="Polihidroksibütirat (PHB Biyopolimer)",
        category="Biyopolimer",
        tg_c=(-2.0, 12.0),
        tm_c=(168.0, 182.0),
        events=((255.0, 325.0, "Keskin tek basamaklı β-eliminasyon bozunması"),),
        expected_residue_pct=(0.0, 2.0),
    ),
    ThermalReferenceEntry(
        code="SILK_FIBROIN",
        name_tr="İpek Fibroin / Doğal Protein Lifi",
        category="Doğal Biyopolimer",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 120.0, "Bağlı nem kaybı"),
            (275.0, 365.0, "Peptit bağları termal denatürasyonu ve parçalanması"),
        ),
        expected_residue_pct=(24.0, 38.0),
    ),
    ThermalReferenceEntry(
        code="WOOL_KERATIN",
        name_tr="Yün / Keratin Lifi",
        category="Doğal Biyopolimer",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 125.0, "Higroskopik nem desorpsiyonu"),
            (225.0, 360.0, "Disülfür ve α-heliks keratin bozunması"),
        ),
        expected_residue_pct=(18.0, 32.0),
    ),
    ThermalReferenceEntry(
        code="LICO3",
        name_tr="Lityum Karbonat (Li₂CO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=(718.0, 728.0),
        events=((720.0, 920.0, "Erime sonrası kademeli CO₂ salımı → Li₂O"),),
        expected_residue_pct=(40.0, 75.0),
    ),
    ThermalReferenceEntry(
        code="BACO3",
        name_tr="Baryum Karbonat (BaCO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=None,
        events=(
            (800.0, 825.0, "Ortorombik → hekzagonal faz geçiş endotermi"),
            (920.0, 1250.0, "Yüksek sıcaklık dekarboksilasyonu → BaO + CO₂"),
        ),
        expected_residue_pct=(76.0, 100.0),
    ),
    ThermalReferenceEntry(
        code="NA2CO3",
        name_tr="Sodyum Karbonat (Susuz Na₂CO₃)",
        category="İnorganik Karbonat",
        tg_c=None,
        tm_c=(848.0, 858.0),
        events=((845.0, 865.0, "Erime endotermi (851 °C); 850 °C altı çok kararlı"),),
        expected_residue_pct=(94.0, 100.0),
    ),
    ThermalReferenceEntry(
        code="CU_AC2_H2O",
        name_tr="Bakır(II) Asetat Monohidrat (Cu(CH₃COO)₂·H₂O)",
        category="İnorganik Asetat / Öncül",
        tg_c=None,
        tm_c=None,
        events=(
            (85.0, 155.0, "Basamak 1: Kristal suyu çıkışı (-H₂O)"),
            (235.0, 330.0, "Basamak 2: Asetat bozunması → Cu₂O/CuO/Cu"),
        ),
        expected_residue_pct=(31.0, 42.0),
    ),
    ThermalReferenceEntry(
        code="FE_NO3_9H2O",
        name_tr="Demir(III) Nitrat Nonahidrat (Fe(NO₃)₃·9H₂O)",
        category="İnorganik Nitrat / Öncül",
        tg_c=None,
        tm_c=(45.0, 52.0),
        events=(
            (50.0, 165.0, "Hidrat erimesi, dehidrasyon ve kısmi NOx çıkışı"),
            (170.0, 360.0, "Nitrat ayrışması → α-Fe₂O₃ oluşumu"),
        ),
        expected_residue_pct=(18.0, 23.0),
    ),
    ThermalReferenceEntry(
        code="AL_NO3_9H2O",
        name_tr="Alüminyum Nitrat Nonahidrat (Al(NO₃)₃·9H₂O)",
        category="İnorganik Nitrat / Öncül",
        tg_c=None,
        tm_c=(70.0, 78.0),
        events=(
            (65.0, 185.0, "Erime ve kristal suyu/HNO₃ çıkışı"),
            (200.0, 450.0, "Nitrat bozunması → amorf/γ-Al₂O₃"),
        ),
        expected_residue_pct=(12.0, 17.0),
    ),
    ThermalReferenceEntry(
        code="NI_AC2_4H2O",
        name_tr="Nikel(II) Asetat Tetrahidrat (Ni(CH₃COO)₂·4H₂O)",
        category="İnorganik Asetat / Öncül",
        tg_c=None,
        tm_c=None,
        events=(
            (75.0, 145.0, "Basamak 1: Kristal suyu kaybı (-4 H₂O)"),
            (295.0, 395.0, "Basamak 2: Asetat bozunması → NiO/Ni"),
        ),
        expected_residue_pct=(24.0, 32.0),
    ),
    ThermalReferenceEntry(
        code="CO_NO3_6H2O",
        name_tr="Kobalt(II) Nitrat Hekzahidrat (Co(NO₃)₂·6H₂O)",
        category="İnorganik Nitrat / Öncül",
        tg_c=None,
        tm_c=(52.0, 60.0),
        events=(
            (55.0, 175.0, "Dehidrasyon basamakları"),
            (185.0, 320.0, "Nitrat bozunması → Co₃O₄ spinel"),
        ),
        expected_residue_pct=(25.0, 31.0),
    ),
    ThermalReferenceEntry(
        code="AGNO3",
        name_tr="Gümüş Nitrat (AgNO₃)",
        category="İnorganik Nitrat",
        tg_c=None,
        tm_c=(208.0, 216.0),
        events=(
            (158.0, 168.0, "Katı-katı ortorombik-trigonal geçiş endotermi"),
            (370.0, 495.0, "Termal ayrışma → metalik Ag + NO₂ + O₂"),
        ),
        expected_residue_pct=(61.0, 66.0),
    ),
    ThermalReferenceEntry(
        code="KNO3",
        name_tr="Potasyum Nitrat (KNO₃)",
        category="İnorganik Nitrat",
        tg_c=None,
        tm_c=(330.0, 338.0),
        events=(
            (126.0, 134.0, "Ortorombik → trigonal faz geçişi"),
            (550.0, 740.0, "KNO₂ + O₂ ayrışması"),
        ),
        expected_residue_pct=(45.0, 75.0),
    ),
    ThermalReferenceEntry(
        code="B2O3_BORIC_ACID",
        name_tr="Borik Asit (H₃BO₃)",
        category="İnorganik Asit / Oksit Öncülü",
        tg_c=None,
        tm_c=None,
        events=(
            (95.0, 160.0, "Basamak 1: Metaborik asit HBO₂ oluşumu (-H₂O)"),
            (160.0, 320.0, "Basamak 2: Bor oksit B₂O₃ oluşumu (-0.5 H₂O, toplam ~%43.7)"),
        ),
        expected_residue_pct=(54.0, 59.0),
    ),
    ThermalReferenceEntry(
        code="NA2HPO4_2H2O",
        name_tr="Disodyum Hidrojen Fosfat Dihidrat",
        category="İnorganik Fosfat / Hidrat",
        tg_c=None,
        tm_c=None,
        events=(
            (70.0, 135.0, "Kristal suyu çıkışı (-2 H₂O)"),
            (250.0, 360.0, "Kondenzasyon → Na₄P₂O₇ (pirofosfat)"),
        ),
        expected_residue_pct=(72.0, 78.0),
    ),
    ThermalReferenceEntry(
        code="KH2PO4",
        name_tr="Potasyum Dihidrojen Fosfat (KH₂PO₄)",
        category="İnorganik Fosfat",
        tg_c=None,
        tm_c=(250.0, 260.0),
        events=((215.0, 330.0, "Polifosfata dehidrasyon (KPO₃ + H₂O)"),),
        expected_residue_pct=(85.0, 89.0),
    ),
    ThermalReferenceEntry(
        code="SORBITOL",
        name_tr="Sorbitol (Farmasötik Yardımcı Madde)",
        category="Farmasötik Yardımcı Madde",
        tg_c=(-5.0, 5.0),
        tm_c=(92.0, 102.0),
        events=((270.0, 385.0, "Dehidrasyon ve şeker alkolü pirolizi"),),
        expected_residue_pct=(0.0, 6.0),
    ),
    ThermalReferenceEntry(
        code="MCC_PHARMA",
        name_tr="Mikrokristalin Selüloz (MCC / Avicel)",
        category="Farmasötik Yardımcı Madde",
        tg_c=None,
        tm_c=None,
        events=(
            (40.0, 115.0, "Adsorbe nem desorpsiyonu (%2–5)"),
            (305.0, 380.0, "Glikozidik bağ ayrışması ve levoglukozan çıkışı"),
        ),
        expected_residue_pct=(6.0, 18.0),
    ),
    ThermalReferenceEntry(
        code="NAPROXEN",
        name_tr="Naproksen (NSAI İlaç Etkin Maddesi)",
        category="Farmasötik (API)",
        tg_c=None,
        tm_c=(152.0, 159.0),
        events=((265.0, 355.0, "Dekarboksilasyon ve buharlaşma/bozunma"),),
        expected_residue_pct=(0.0, 5.0),
    ),
    ThermalReferenceEntry(
        code="DICLOFENAC_NA",
        name_tr="Diklofenak Sodyum (API)",
        category="Farmasötik (API)",
        tg_c=None,
        tm_c=(278.0, 290.0),
        events=((280.0, 360.0, "Erimeyle eşzamanlı dekarboksilasyon ve bozunma"),),
        expected_residue_pct=(16.0, 28.0),
    ),
    ThermalReferenceEntry(
        code="THEOPHYLLINE",
        name_tr="Teofilin (Susuz / API)",
        category="Farmasötik (API)",
        tg_c=None,
        tm_c=(268.0, 276.0),
        events=((285.0, 365.0, "Süblimleşme ve ksantin halkası ayrışması"),),
        expected_residue_pct=(0.0, 5.0),
    ),
    ThermalReferenceEntry(
        code="GLYCINE",
        name_tr="Glisin (Amino Asit Standardı)",
        category="Biyomolekül / Amino Asit",
        tg_c=None,
        tm_c=(232.0, 245.0),
        events=((240.0, 325.0, "Erime-bozunma (CO₂, NH₃ ve H₂O çıkışı)"),),
        expected_residue_pct=(8.0, 22.0),
    ),
    ThermalReferenceEntry(
        code="GLUCOSE",
        name_tr="D-Glikoz (Dekstroz)",
        category="Karbonhidrat",
        tg_c=(25.0, 42.0),
        tm_c=(144.0, 154.0),
        events=((195.0, 355.0, "Karamelizasyon, dehidrasyon ve karbonizasyon"),),
        expected_residue_pct=(12.0, 26.0),
    ),
    ThermalReferenceEntry(
        code="XANTHAN_GUM",
        name_tr="Ksantan Sakızı (Biyopolimer Kıvamlaştırıcı)",
        category="Doğal Biyopolimer / Eksipiyan",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 125.0, "Bağlı nem kaybı (%8–14)"),
            (250.0, 345.0, "Polisakkarit zincir bozunması"),
        ),
        expected_residue_pct=(24.0, 38.0),
    ),
    ThermalReferenceEntry(
        code="CARBOXYMETHYL_CELLULOSE",
        name_tr="Sodyum Karboksimetil Selüloz (CMC-Na)",
        category="Farmasötik Yardımcı Madde",
        tg_c=None,
        tm_c=None,
        events=(
            (45.0, 125.0, "Adsorbe su kaybı (%5–12)"),
            (265.0, 340.0, "Karboksimetil dekarboksilasyonu ve zincir kırılması"),
        ),
        expected_residue_pct=(28.0, 44.0),
    ),
    ThermalReferenceEntry(
        code="OLEIC_ACID",
        name_tr="Oleik Asit / Bitkisel Yağ Trigliserti",
        category="Organik Lipit / Yağ",
        tg_c=None,
        tm_c=(10.0, 18.0),
        events=((240.0, 440.0, "Buharlaşma ve doymamış yağ zinciri krakingi"),),
        expected_residue_pct=(0.0, 4.0),
    ),
)


def _interval_overlap_score(a_lo: float, a_hi: float, b_lo: float, b_hi: float) -> float:
    """Normalized 0..1 IoU-like overlap between two temperature intervals."""
    lo = max(a_lo, b_lo)
    hi = min(a_hi, b_hi)
    if hi <= lo:
        return 0.0
    inter = hi - lo
    union = max(a_hi, b_hi) - min(a_lo, b_lo)
    return float(inter / max(union, 1.0))


def match_thermal_hints(
    mode: str,
    steps: list[dict[str, Any]] | None = None,
    peaks: list[dict[str, Any]] | None = None,
    total_loss_pct: float | None = None,
    residue_pct: float | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Deterministically match TGA mass-loss steps or DSC peaks against standard references.

    Always intended strictly as exploratory guidance ("olası referans aralığı — doğrulanmalı").
    """
    mode_key = (mode or "tga").strip().lower()
    step_list = steps or []
    peak_list = peaks or []

    step_hints: list[dict[str, Any]] = []
    candidate_scores: dict[str, dict[str, Any]] = {}

    if mode_key == "tga":
        for step in step_list:
            t_on = float(step.get("t_onset_c", step.get("t_max_dtg_c", 0.0)))
            t_end = float(step.get("t_endset_c", step.get("t_max_dtg_c", t_on)))
            t_max = float(step.get("t_max_dtg_c", 0.5 * (t_on + t_end)))
            loss = float(step.get("mass_loss_pct", 0.0))

            matched_events: list[dict[str, Any]] = []
            for ref in TGA_REFERENCE_TABLE:
                for ev_lo, ev_hi, ev_desc in ref.events:
                    contains_peak = (ev_lo - 15.0) <= t_max <= (ev_hi + 15.0)
                    ov = _interval_overlap_score(min(t_on, t_end), max(t_on, t_end), ev_lo, ev_hi)
                    if not contains_peak and ov < 0.2:
                        continue
                    score = 0.6 * (1.0 if ev_lo <= t_max <= ev_hi else 0.65) + 0.4 * ov
                    matched_events.append(
                        {
                            "code": ref.code,
                            "material": ref.name_tr,
                            "category": ref.category,
                            "ref_range_c": [round(ev_lo, 1), round(ev_hi, 1)],
                            "event": ev_desc,
                            "score": round(float(score), 3),
                        }
                    )

                    bucket = candidate_scores.setdefault(
                        ref.code,
                        {
                            "code": ref.code,
                            "material": ref.name_tr,
                            "category": ref.category,
                            "matched_events": 0,
                            "total_ref_events": max(len(ref.events), 1),
                            "score_sum": 0.0,
                            "expected_residue_pct": list(ref.expected_residue_pct) if ref.expected_residue_pct else None,
                            "highlights": [],
                            "notes_tr": ref.notes_tr,
                        },
                    )
                    bucket["matched_events"] += 1
                    bucket["score_sum"] += score
                    bucket["highlights"].append(f"Basamak {step.get('step_no', '?')} (~{t_max:.0f} °C): {ev_desc}")

            matched_events.sort(key=lambda item: item["score"], reverse=True)
            step_hints.append(
                {
                    "step_no": int(step.get("step_no", len(step_hints) + 1)),
                    "t_max_dtg_c": round(t_max, 1),
                    "window_c": [round(min(t_on, t_end), 1), round(max(t_on, t_end), 1)],
                    "mass_loss_pct": round(loss, 2),
                    "possible_events": matched_events[:3],
                }
            )

        # Bonus consistency check against expected final residue for TGA
        if residue_pct is not None:
            res_f = float(residue_pct)
            for ref in TGA_REFERENCE_TABLE:
                if ref.expected_residue_pct is None:
                    continue
                r_lo, r_hi = ref.expected_residue_pct
                if (r_lo - 4.0) <= res_f <= (r_hi + 4.0):
                    # High-stability inorganic oxide detection even with 0 major steps
                    if ref.code == "THERMALLY_STABLE_OXIDE" and res_f >= 90.0:
                        bucket = candidate_scores.setdefault(
                            ref.code,
                            {
                                "code": ref.code,
                                "material": ref.name_tr,
                                "category": ref.category,
                                "matched_events": 1,
                                "total_ref_events": 1,
                                "score_sum": 0.92,
                                "expected_residue_pct": [r_lo, r_hi],
                                "highlights": [f"Yüksek kalıntı (%{res_f:.1f}) termal kararlı oksit/seramik ile uyumlu"],
                                "notes_tr": ref.notes_tr,
                            },
                        )
                    elif ref.code in candidate_scores:
                        candidate_scores[ref.code]["score_sum"] += 0.35
                        candidate_scores[ref.code]["highlights"].append(
                            f"Kalıntı oranı (%{res_f:.1f}) beklenen %{r_lo:.0f}–{r_hi:.0f} aralığıyla uyumlu"
                        )

    else:
        # DSC peaks: match against Tm, Tg, or decomposition event windows
        for idx, pk in enumerate(peak_list, start=1):
            t_pk = float(pk.get("t_peak_c", 0.0))
            matched_events = []
            for ref in TGA_REFERENCE_TABLE:
                checks: list[tuple[str, float, float, str]] = []
                if ref.tm_c is not None:
                    checks.append(("Erime (Tₘ)", ref.tm_c[0], ref.tm_c[1], f"{ref.name_tr} erime endotermi (Tₘ)"))
                if ref.tg_c is not None:
                    checks.append(("Camsı Geçiş (T_g)", ref.tg_c[0], ref.tg_c[1], f"{ref.name_tr} camsı geçiş bölgesi (T_g)"))
                for ev_lo, ev_hi, ev_desc in ref.events:
                    checks.append(("Termal Olay", ev_lo, ev_hi, ev_desc))

                for tag, lo, hi, desc in checks:
                    pad = 8.0 if tag.startswith("Erime") else 14.0
                    if (lo - pad) <= t_pk <= (hi + pad):
                        mid = 0.5 * (lo + hi)
                        half = max(0.5 * (hi - lo), 5.0)
                        score = max(0.25, 1.0 - abs(t_pk - mid) / (half + pad + 10.0))
                        if tag.startswith("Erime"):
                            score = min(1.0, score + 0.15)
                        matched_events.append(
                            {
                                "code": ref.code,
                                "material": ref.name_tr,
                                "category": ref.category,
                                "transition_type": tag,
                                "ref_range_c": [round(lo, 1), round(hi, 1)],
                                "event": desc,
                                "score": round(float(score), 3),
                            }
                        )
                        bucket = candidate_scores.setdefault(
                            ref.code,
                            {
                                "code": ref.code,
                                "material": ref.name_tr,
                                "category": ref.category,
                                "matched_events": 0,
                                "total_ref_events": max(len(ref.events) + (1 if ref.tm_c else 0), 1),
                                "score_sum": 0.0,
                                "expected_residue_pct": list(ref.expected_residue_pct) if ref.expected_residue_pct else None,
                                "highlights": [],
                                "notes_tr": ref.notes_tr,
                            },
                        )
                        bucket["matched_events"] += 1
                        bucket["score_sum"] += score
                        bucket["highlights"].append(f"DSC Pik {idx} ({t_pk:.1f} °C): {desc}")

            matched_events.sort(key=lambda item: item["score"], reverse=True)
            step_hints.append(
                {
                    "peak_no": idx,
                    "t_peak_c": round(t_pk, 1),
                    "direction": str(pk.get("direction", "")),
                    "possible_events": matched_events[:3],
                }
            )

    ranked: list[dict[str, Any]] = []
    for item in candidate_scores.values():
        coverage = min(1.0, item["matched_events"] / max(item["total_ref_events"], 1))
        combined = item["score_sum"] * (0.65 + 0.35 * coverage)
        # Deduplicate highlights preserving order
        seen_hl: set[str] = set()
        clean_hl: list[str] = []
        for hl in item["highlights"]:
            if hl not in seen_hl:
                seen_hl.add(hl)
                clean_hl.append(hl)
        ranked.append(
            {
                "code": item["code"],
                "material": item["material"],
                "category": item["category"],
                "match_score": round(float(combined), 3),
                "matched_events": int(item["matched_events"]),
                "total_ref_events": int(item["total_ref_events"]),
                "expected_residue_pct": item["expected_residue_pct"],
                "highlights": clean_hl[:3],
                "notes_tr": item["notes_tr"],
            }
        )

    ranked.sort(key=lambda r: (r["match_score"], r["matched_events"]), reverse=True)

    return {
        "n_reference_materials": len(TGA_REFERENCE_TABLE),
        "disclaimer": (
            "Listelenen maddeler literatür termal geçiş aralıklarına dayalı ön ipuçlarıdır "
            "(atmosfer, ısıtma hızı ve saflığa göre değişir; kesin tanımlama değildir, doğrulanmalıdır)."
        ),
        "event_hints": step_hints,
        "candidate_materials": ranked[: max(1, int(top_k))],
    }
