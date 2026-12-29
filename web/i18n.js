// Çift Dilli Arayüz Motoru (TR / EN) — window.LabI18n
(function (global) {
  "use strict";

  const STORAGE_KEY = "lab_lang";
  const listeners = new Set();

  const CLASS_LABELS_TR = {
    Polymer_Plastic: "Polimer / Plastik",
    Organic_Pharma: "Organik / Farmasötik",
    Natural_Herbal_Paint: "Doğal / Bitkisel / Boya",
    Natural_Herbal: "Doğal / Bitkisel",
    Organic_or_Paint: "Organik / Boya / Bağlayıcı",
    Inorganic: "İnorganik",
    Oxide_Hydroxide: "Oksit / Hidroksit",
    Silicate: "Silikat",
    Carbonate: "Karbonat",
    Sulfate: "Sülfat",
    Phosphate: "Fosfat",
    Other_Inorganic: "Diğer İnorganik",
    Rock_Mixture: "Kayaç / Doğal Karışım",
  };

  const CLASS_LABELS_EN = {
    Polymer_Plastic: "Polymer / Plastic",
    Organic_Pharma: "Organic / Pharmaceutical",
    Natural_Herbal_Paint: "Natural / Bio / Pigment",
    Natural_Herbal: "Natural / Herbal",
    Organic_or_Paint: "Organic / Pigment / Binder",
    Inorganic: "Inorganic",
    Oxide_Hydroxide: "Oxide / Hydroxide",
    Silicate: "Silicate",
    Carbonate: "Carbonate",
    Sulfate: "Sulfate",
    Phosphate: "Phosphate",
    Other_Inorganic: "Other Inorganic",
    Rock_Mixture: "Rock / Natural Mixture",
  };

  const IR_REGIONS_TR = [
    { x0: 3150, x1: 3650, label: "O–H / N–H", fill: "rgba(14, 165, 233, 0.11)" },
    { x0: 2800, x1: 3050, label: "C–H", fill: "rgba(16, 185, 129, 0.11)" },
    { x0: 1650, x1: 1780, label: "C=O", fill: "rgba(245, 158, 11, 0.13)" },
    { x0: 1450, x1: 1620, label: "Aromatik / C=C", fill: "rgba(139, 92, 246, 0.11)" },
    { x0: 400, x1: 1450, label: "Parmak İzi", fill: "rgba(100, 116, 139, 0.08)" },
  ];

  const IR_REGIONS_EN = [
    { x0: 3150, x1: 3650, label: "O–H / N–H", fill: "rgba(14, 165, 233, 0.11)" },
    { x0: 2800, x1: 3050, label: "Aliphatic C–H", fill: "rgba(16, 185, 129, 0.11)" },
    { x0: 1650, x1: 1780, label: "Carbonyl C=O", fill: "rgba(245, 158, 11, 0.13)" },
    { x0: 1450, x1: 1620, label: "Aromatic / C=C", fill: "rgba(139, 92, 246, 0.11)" },
    { x0: 400, x1: 1450, label: "Fingerprint", fill: "rgba(100, 116, 139, 0.08)" },
  ];

  const QUICK_PROMPTS_TR = {
    ftir: [
      "Bu sonucu deney raporumun 'Tartışma' kısmına nasıl yazarım?",
      "Sınıf tahmini ile referans kütüphane eşleşmesi neden böyle çıktı?",
      "Numunemde safsızlık, nem veya tepkimeye girmemiş madde izi var mı?",
      "Bu sonucu doğrulamak için hangi tamamlayıcı analizi yapmalıyım?",
    ],
    uvvis: [
      "Bulunan Tauc optik bant aralığı (Eg) ne anlama geliyor?",
      "λmax soğurma pikini hangi elektronik geçişler (π→π*, n→π*, yük transferi) oluşturuyor olabilir?",
      "Bu UV-Vis & Tauc sonucunu raporumun Tartışma kısmına nasıl yazarım?",
      "Bant aralığını doğrulamak için hangi tamamlayıcı analizleri yapmalıyım?",
    ],
    xrd: [
      "Hesaplanan Bragg d-aralıkları ve kristalit boyutu (D) neye işaret ediyor?",
      "Bu numune kristal yapıda mı yoksa amorf katkı içeriyor mu?",
      "Bu XRD sonucunu tez veya makale tartışmasına nasıl yazarım?",
      "Faz saflığını doğrulamak için hangi tamamlayıcı analizi önerirsin?",
    ],
    tga: [
      "Gözlenen kütle kaybı basamakları (DTG pikleri) kimyasal olarak neye karşılık geliyor olabilir?",
      "Son kalıntı yüzdesi (% kül) malzemenin termal kararlılığı hakkında ne söylüyor?",
      "Bu termal analiz bulgularını deney raporumun Tartışma kısmına nasıl yazarım?",
      "Termal bozunma ürünlerini doğrulamak için hangi ek analizi yapmalıyım?",
    ],
    chromatography: [
      "Ana pik yüzdesi (%) ve ayırma gücü (Rs) yöntem performansı açısından ne ifade ediyor?",
      "Küçük pikler olası safsızlık veya bozunma ürünü olabilir mi?",
      "Bu kromatografi sonucunu raporumun Tartışma kısmına nasıl yazarım?",
      "Bu piklerin kimliğini kesinleştirmek için hangi ek tekniği kullanmalıyım?",
    ],
  };

  const QUICK_PROMPTS_EN = {
    ftir: [
      "How should I write this result in my lab report Discussion section?",
      "Why do the predicted chemical family and top reference match agree or differ?",
      "Are there signs of moisture, impurities, or unreacted starting material?",
      "Which complementary technique should I run to confirm this structure?",
    ],
    uvvis: [
      "What does the estimated Tauc optical bandgap (Eg) indicate?",
      "Which electronic transitions (π→π*, n→π*, charge transfer) could cause λmax?",
      "How should I summarize this UV-Vis & Tauc result in my Discussion?",
      "Which orthogonal analysis can validate this optical bandgap?",
    ],
    xrd: [
      "What do the Bragg d-spacings and crystallite size (D) indicate?",
      "Is this material strongly crystalline or partially amorphous?",
      "How should I write these XRD findings in a thesis or manuscript?",
      "Which complementary technique would best confirm phase purity?",
    ],
    tga: [
      "What chemical events could correspond to the observed DTG mass-loss steps?",
      "What does the final residue (%) imply about thermal stability?",
      "How should I present these TGA/DSC findings in my Discussion section?",
      "Which follow-up analysis can confirm the evolved decomposition products?",
    ],
    chromatography: [
      "What do the dominant peak area (%) and resolution (Rs) say about separation quality?",
      "Could the minor peaks indicate impurities or degradation products?",
      "How should I summarize this chromatogram in my Discussion section?",
      "Which detector or technique should I use to confirm peak identities?",
    ],
  };

  // Comprehensive Turkish -> English exact dictionary covering static UI, dynamic labels, Plot Studio & alerts
  const TR_TO_EN = {
    // Header & Navigation
    "Spektroskopi & Analitik Karakterizasyon Platformu": "Spectroscopy & Analytical Characterization Platform",
    "Spektroskopi & Kemometri Laboratuvarı": "Spectroscopy & Chemometrics Lab",
    "Spektroskopi & Analitik Karakterizasyon Çalışma Tezgahı": "Spectroscopy & Analytical Characterization Workbench",
    "FTIR (Dekonvolüsyon, Bant Oranı, Toplu PCA, .spa & OPUS), UV-Vis & Tauc, XRD Faz Tanıma, TGA/DSC ve HPLC/GC analizleri":
      "FTIR (Deconvolution, Band Ratios, Batch PCA, .spa & OPUS), UV-Vis & Tauc, XRD Phase ID, TGA/DSC, and HPLC/GC analysis",
    "Özel Kütüphanem": "My Library",
    "Tarayıcı içi özel FTIR referans kütüphanem": "Browser-local custom FTIR reference library",
    "Karanlık veya aydınlık temayı değiştir": "Toggle dark or light theme",
    "Karanlık / Aydınlık Tema": "Dark / Light Theme",
    "Analiz Motoru Hazırlanıyor...": "Preparing analysis engine...",
    "Analiz Modülleri": "Analysis Modules",
    "Hata Bildir / Format İste": "Report Bug / Request Format",
    "Örnek Veri Dene": "Try Sample Data",
    "Örnek Seri Dene": "Try Sample Series",

    // Sub-tabs
    "Tekli Analiz": "Single Analysis",
    "Çoklu Kıyas & Çıkarma (A − kB)": "Multi-Compare & Subtraction (A − kB)",
    "Toplu PCA (4–50 Numune)": "Batch PCA (4–50 Samples)",
    "Tekli UV-Vis & Tauc": "Single UV-Vis & Tauc",
    "Çoklu Seri & Kinetik / Kalibrasyon (2–50 Dosya)": "Multi-Series Kinetics / Calibration (2–50 Files)",
    "Tekli XRD & Faz Tanıma": "Single XRD & Phase ID",
    "Çoklu XRD Karşılaştırma (2–50 Dosya)": "Multi-XRD Comparison (2–50 Files)",
    "Tekli TGA / DSC": "Single TGA / DSC",
    "Çoklu Termal Karşılaştırma (2–50 Dosya)": "Multi-Thermal Comparison (2–50 Files)",
    "Tekli Kromatogram": "Single Chromatogram",
    "Çoklu Kromatogram & Pik Takibi (2–50 Dosya)": "Multi-Chromatogram & Peak Tracking (2–50 Files)",

    // Upload Cards & Drop Zones
    "1. Tekli FTIR Spektrumu Yükle": "1. Upload Single FTIR Spectrum",
    "Cihaz çıktınızı sürükleyip bırakın veya bilgisayarınızdan seçin.": "Drag and drop your instrument export or choose a file from your computer.",
    "Dosyanızı buraya sürükleyip bırakın veya bilgisayarınızdan seçin (1 Dosya)": "Drag and drop a file here or click to browse (1 File)",
    "Thermo .spa, Bruker OPUS .0, çok sayfalı Excel, JASCO, PerkinElmer ve JCAMP-DX desteklenir.":
      "Supports Thermo .spa, Bruker OPUS .0, multi-sheet Excel, JASCO, PerkinElmer, and JCAMP-DX.",
    "Dosyayı Değiştir": "Change File",
    "Dosya Seç": "Choose File",
    "Kaldır": "Remove",
    "Seçili dosyayı kaldır": "Remove selected file",
    "Tümünü Temizle": "Clear All",
    "+ Dosya Ekle": "+ Add Files",
    "Hazır": "Ready",
    "Excel Sayfası:": "Excel Sheet:",
    "Termal Segment Seçin:": "Thermal Segment:",
    "Spektrumu Analiz Et": "Analyze Spectrum",
    "Karşılaştırmayı Analiz Et": "Analyze Comparison",
    "Toplu PCA Çalıştır": "Run Batch PCA",
    "UV-Vis & Tauc Analiz Et": "Analyze UV-Vis & Tauc",
    "Çoklu UV-Vis Serisini Analiz Et": "Analyze UV-Vis Series",
    "XRD Difraktogramını Analiz Et": "Analyze XRD Pattern",
    "Çoklu XRD Serisini Karşılaştır": "Compare XRD Series",
    "Termal Veriyi Analiz Et": "Analyze Thermal Data",
    "Çoklu Termal Seriyi Kıyasla": "Compare Thermal Series",
    "Kromatogramı Analiz Et": "Analyze Chromatogram",
    "Çoklu Kromatogramları Analiz Et": "Analyze Chromatogram Series",

    // FTIR Compare & Batch Uploads
    "1. Çoklu FTIR Karşılaştırma & Spektral Çıkarma (2–50 Dosya)": "1. Multi-FTIR Comparison & Subtraction (2–50 Files)",
    "Bileşen A, B, C ve kompozit/karışım numunelerinizi birlikte yükleyin; ortak aralıkta fark spektrumu (A − kB) ve pik kaymaları hesaplanır.":
      "Upload component and composite/blend spectra together to compute overlays, difference spectra (A − kB), and peak shifts.",
    "2 ila 50 FTIR dosyasını buraya sürükleyin veya seçin (üzerine eklenir)": "Drop or select 2 to 50 FTIR files (appends to queue)",
    "İkili benzerlik matrisi, A − kB çıkarma ve doğal sıralı karşılaştırma (maks. 30 MB toplam).":
      "Pairwise cosine matrix, A − kB subtraction, and natural-order overlay (max 30 MB total).",
    "1. Toplu FTIR PCA Kümeleme (4–50 Numune)": "1. Batch FTIR PCA Clustering (4–50 Samples)",
    "Çoklu üretim partileri veya formülasyonları tek tıkla 2B PC1/PC2 kümeleme ve yükleme grafiğinde inceleyin.":
      "Explore multiple production batches or formulations in a 2D PC1/PC2 score and loading plot.",
    "4 ila 50 FTIR spektrumunu buraya sürükleyin veya seçin (üzerine eklenir)": "Drop or select 4 to 50 FTIR spectra (appends to queue)",
    "PC1–PC2 skorları, % açıklanan varyans ve ayırıcı dalga sayıları (maks. 30 MB toplam).":
      "PC1–PC2 scores, explained variance (%), and discriminant wavenumbers (max 30 MB total).",

    // Other module uploads
    "1. Tekli UV-Vis Spektrumu Yükle (150–1200 nm)": "1. Upload Single UV-Vis Spectrum (150–1200 nm)",
    "λmax soğurma pikleri ve otomatik Tauc Plot optik bant aralığı (Eg) hesaplaması.":
      "λmax absorption peaks and automatic Tauc plot optical bandgap (Eg) estimation.",
    "UV-Vis dosyanızı buraya sürükleyin veya seçin (1 Dosya)": "Drop or select your UV-Vis file (1 File)",
    "%T veya Absorbans otomatik algılanır; çoklu dosya bırakırsanız Kinetik / Kalibrasyon sekmesine aktarılır.":
      "Auto-detects %T or Absorbance; dropping 2+ files switches to Kinetics / Calibration.",
    "1. Tekli Toz XRD Difraktogramı Yükle (2°–150°)": "1. Upload Single Powder XRD Pattern (2°–150°)",
    "Arka plan düzeltmesi, Bragg d-aralığı, Debye–Scherrer kristalit boyutu (nm) ve kristal faz tanıma.":
      "Background subtraction, Bragg d-spacing, Debye–Scherrer crystallite size (nm), and crystal phase search.",
    "XRD verinizi (2θ vs Şiddet) buraya sürükleyin veya seçin (1 Dosya)": "Drop or select your XRD file (2θ vs Intensity, 1 File)",
    "Cu / Co / Mo Kα desteği; 2+ dosya bırakırsanız otomatik Çoklu XRD Karşılaştırmaya aktarılır.":
      "Supports Cu / Co / Mo Kα; dropping 2+ files switches to Multi-XRD Comparison.",
    "1. Tekli Termal Analiz (TGA / DSC) Verisi Yükle": "1. Upload Single Thermal Analysis File (TGA / DSC)",
    "TGA kütle kaybı basamakları, otomatik DTG türev eğrisi, termal geçiş referans ipuçları veya DSC faz geçişleri.":
      "TGA mass-loss steps, automatic DTG derivative curve, thermal reference hints, or DSC transitions.",
    "TGA veya DSC dosyanızı buraya sürükleyin veya seçin (1 Dosya)": "Drop or select your TGA or DSC file (1 File)",
    "Kelvin veya mg birimleri otomatik °C ve % Kütleye çevrilir; 2+ dosyada Çoklu Termal Karşılaştırmaya aktarılır.":
      "Auto-converts Kelvin or mg to °C and wt%; dropping 2+ files switches to Multi-Thermal Comparison.",
    "1. Tekli HPLC / GC Kromatogramı Yükle": "1. Upload Single HPLC / GC Chromatogram",
    "Otomatik taban çizgisi, trapez pik alanı entegrasyonu (% Alan), teorik plaka (N) ve ayırma gücü (Rs).":
      "Automatic baseline, trapezoidal peak area integration (% Area), theoretical plates (N), and resolution (Rs).",
    "Kromatogram verinizi (Rt vs Sinyal) buraya sürükleyin veya seçin (1 Dosya)": "Drop or select your chromatogram (Rt vs Signal, 1 File)",
    "Çoklu dosya (2–50 enjeksiyon) bırakırsanız otomatik Çoklu Kromatogram & Pik Takibine aktarılır.":
      "Dropping 2+ injections automatically switches to Multi-Chromatogram Peak Tracking.",

    // Form labels & options
    "Numune Açıklaması / Hedef Yapı Notu (Opsiyonel)": "Sample Note / Target Structure (Optional)",
    "Numune / Sentez / Formülasyon Notu (Opsiyonel)": "Sample / Synthesis / Formulation Note (Optional)",
    "Numune / Yarı İletken / Boya Notu (Opsiyonel)": "Sample / Semiconductor / Dye Note (Optional)",
    "Numune / Kalsinasyon / Faz Notu (Opsiyonel)": "Sample / Calcination / Phase Note (Optional)",
    "Numune / Polimer / Termal Koşul Notu (Opsiyonel)": "Sample / Polymer / Atmosphere Note (Optional)",
    "Numune / Kolon / Mobil Faz Notu (Opsiyonel)": "Sample / Column / Mobile Phase Note (Optional)",
    "Örn: Metal oksit, polimer veya organik bileşik": "e.g., Metal oxide, polymer film, or organic compound",
    "Örn: TiO₂ nanopartikül veya metilen mavisi fotokatalitik seri": "e.g., ZnO nanoparticles or dye degradation series",
    "Örn: Sentezlenen metal oksit tozu, 500 °C kalsine": "e.g., Synthesized oxide powder, calcined at 500 °C",
    "Örn: N₂ atmosferi 10 °C/dk hızla kalsinasyon / API erime testi...": "e.g., N₂ atmosphere 10 °C/min / API melting test...",
    "Örn: C18 kolon, metanol/su mobil faz, 254 nm": "e.g., C18 column, methanol/water mobile phase, 254 nm",
    "Yorum Seviyesi": "Report Audience Level",
    "Kimya / Lisans Öğrencisi": "Chemistry / Undergraduate",
    "Eczacılık / Formülasyon": "Pharmacy / Formulation",
    "Akademik / Makale-Tez": "Academic / Paper-Thesis",
    "Pik Hassasiyeti": "Peak Sensitivity",
    "Düşük (Yalnızca Baskın Pikler)": "Low (Major Peaks Only)",
    "Dengeli (Varsayılan)": "Balanced (Default)",
    "Yüksek (Zayıf Omuzlar Dahil)": "High (Include Weak Shoulders)",
    "Yapay Zeka Raporu Oluştur": "Generate AI Report",
    "Ön İşleme & Arama Ayarları (Opsiyonel)": "Preprocessing & Search Settings (Optional)",
    "Taban Düzeltme Yöntemi": "Baseline Method",
    "ALS (Asimetrik En Küçük Kareler)": "ALS (Asymmetric Least Squares)",
    "Rubberband (Alt Zarf)": "Rubberband (Lower Envelope)",
    "ALS Düzgünlük (λ)": "ALS Smoothness (λ)",
    "Sıkı (10⁴)": "Tight (10⁴)",
    "Dengeli (10⁵)": "Balanced (10⁵)",
    "Yumuşak (10⁶)": "Smooth (10⁶)",
    "Kütüphane Eşleştirme Modu": "Library Matching Mode",
    "Hibrit (ALS+SNV & 1. Türev)": "Hybrid (ALS+SNV & 1st Deriv)",
    "1. Türev Odaklı": "1st Derivative Focused",
    "ALS + SNV (Klasik)": "ALS + SNV (Classic)",
    "Alt Sınır Kırp (cm⁻¹)": "Trim Min (cm⁻¹)",
    "Üst Sınır Kırp (cm⁻¹)": "Trim Max (cm⁻¹)",
    "Elmas ATR Bölgesini Düzleştir (1900–2300)": "Flatten Diamond ATR Region (1900–2300)",
    "Tauc Geçiş Tipi": "Tauc Transition Type",
    "Doğrudan Geçiş (n=2)": "Direct Transition (n=2)",
    "Dolaylı Geçiş (n=0.5)": "Indirect Transition (n=0.5)",
    "Analiz Türü": "Analysis Type",
    "Bozunma Kinetiği — C/C₀ & ln(C₀/C)": "Degradation Kinetics — C/C₀ & ln(C₀/C)",
    "Beer–Lambert Kalibrasyonu": "Beer–Lambert Calibration",
    "Sadece Üst Üste Kıyas": "Overlay Compare Only",
    "Hedef λmax (nm, Opsiyonel)": "Target λmax (nm, Optional)",
    "Oto (Baskın Pik)": "Auto (Major Peak)",
    "Taban Düzeltme (Kinetik)": "Baseline Correction (Kinetics)",
    "Yok (Ham Absorbans)": "None (Raw Absorbance)",
    "ALS Düzeltilmiş": "ALS Corrected",
    "X-Işını Anodu": "X-Ray Anode",
    "Scherrer K Faktörü": "Scherrer K Factor",
    "Termal Yöntem": "Thermal Method",
    "TGA + DTG (Kütle Kaybı)": "TGA + DTG (Mass Loss)",
    "DSC (Isı Akışı / Faz Geçişi)": "DSC (Heat Flow / Transition)",

    // Stepper & Progress
    "Spektrum okunuyor": "Parsing spectrum",
    "Pikler ve referanslar taranıyor": "Scanning peaks & references",
    "Yapay zeka raporu hazırlanıyor": "Generating AI report",
    "Spektrumlar okunuyor": "Parsing spectra",
    "Kosinüs benzerliği ve Δν̃ hesaplanıyor": "Computing similarity & Δν̃",
    "Karşılaştırma raporu hazırlanıyor": "Preparing comparison report",
    "UV-Vis verisi okunuyor": "Parsing UV-Vis data",
    "Tauc / Kinetik hesaplanıyor": "Computing Tauc / kinetics",
    "Difraktogram okunuyor": "Parsing diffractogram",
    "Bragg pikleri & fazlar taranıyor": "Scanning Bragg peaks & phases",
    "Termal eğri okunuyor": "Parsing thermal curve",
    "DTG basamakları / pikler bulunuyor": "Finding DTG steps & peaks",
    "Kromatogram okunuyor": "Parsing chromatogram",
    "Pik alanları ve Rs hesaplanıyor": "Integrating peak areas & Rs",

    // KPI Cards
    "TAHMİNİ KİMYASAL AİLE": "PREDICTED CHEMICAL FAMILY",
    "REFERANS GÜVEN SKORU": "REFERENCE CONFIDENCE",
    "TESPİT EDİLEN PİK": "DETECTED PEAKS",
    "SİNYAL KALİTESİ (SNR)": "SIGNAL QUALITY (SNR)",
    "NEM / CO₂ KONTROLÜ": "MOISTURE / CO₂ CHECK",
    "OPTİK BANT ARALIĞI (Eg)": "OPTICAL BANDGAP (Eg)",
    "BASKIN PİK (λmax) / HEDEF": "MAJOR PEAK (λmax) / TARGET",
    "PİK / MAKS. GİDERİM": "PEAKS / MAX REMOVAL",
    "TAUC UYUMU / HIZ SABİTİ (k)": "TAUC FIT / RATE CONSTANT (k)",
    "ORT. KRİSTALİT BOYUTU (D)": "MEAN CRYSTALLITE SIZE (D)",
    "KRİSTALLİK İNDEKSİ": "CRYSTALLINITY INDEX",
    "EN GÜÇLÜ PİK (2θ)": "STRONGEST PEAK (2θ)",
    "RADYASYON KAYNAĞI": "RADIATION SOURCE",
    "TOPLAM KAYIP / OLAY": "TOTAL LOSS / EVENTS",
    "KALINTI / BASKIN SICAKLIK": "RESIDUE / DOMINANT TEMP",
    "MAKS. DTG / ARALIK": "MAX DTG / RANGE",
    "BASAMAK / EKSEN": "STEPS / AXIS",
    "ANA PİK (Rt)": "MAJOR PEAK (Rt)",
    "PİK / PENCERE": "PEAKS / WINDOWS",
    "ORT. TEORİK PLAKA (N)": "MEAN THEORETICAL PLATES (N)",
    "MİN. AYIRMA GÜCÜ (Rs)": "MIN. RESOLUTION (Rs)",

    // Plot Controls & Sections
    "ALS Düzeltilmiş": "ALS Corrected",
    "Ham Absorbans": "Raw Absorbance",
    "Ham %T": "Raw %T",
    "ALS + SNV (Izgara)": "ALS + SNV (Grid)",
    "2. Türev": "2nd Deriv",
    "PDF / Yazdır": "PDF / Print",
    "Tam Spektrum": "Full Spectrum",
    "Fonksiyonel (4000–1500)": "Functional (4000–1500)",
    "Parmak İzi (1500–400)": "Fingerprint (1500–400)",
    "IR Bölgeleri": "IR Regions",
    "Taban Çizgisi": "Baseline",
    "Baş Aşağı (Y Ters)": "Invert Y Axis",
    "Manuel Pik Ekle": "Manual Peak Pin",
    "Manuel Pinleri Temizle": "Clear Pins",
    "Izgara": "Grid",
    "Yayın Modu": "Publication Mode",
    "PNG (3x)": "PNG (3x)",
    "SVG": "SVG",
    "İşlenmiş X–Y CSV": "Processed X–Y CSV",
    "Kütüphaneme Kaydet": "Save to My Library",
    "CSV İndir": "Export CSV",
    "Karşılaştırma CSV": "Comparison CSV",
    "2. İnteraktif UV-Vis & Tauc Grafiği": "2. Interactive UV-Vis & Tauc Plot",
    "2. İnteraktif XRD Difraktogramı": "2. Interactive XRD Diffractogram",
    "2. İnteraktif TGA / DTG veya DSC Grafiği": "2. Interactive TGA / DTG or DSC Plot",
    "2. İnteraktif Kromatogram": "2. Interactive Chromatogram",
    "Absorbans": "Absorbance",
    "Geçirgenlik (%T)": "Transmittance (%T)",
    "Tauc Grafiği": "Tauc Plot",
    "Arka Plan Düzeltilmiş": "Background Corrected",
    "Ham + Arka Plan": "Raw + Background",
    "3. En Yakın Referans Eşleşmeleri": "3. Closest Reference Matches",
    "4. Kesin Pik Tablosu": "4. Detected Peak Table",
    "5. Yapay Zeka Raporu": "5. AI Interpretation Report",
    "3. Yapay Zeka Raporu": "3. AI Interpretation Report",
    "4. Yapay Zeka Raporu": "4. AI Interpretation Report",
    "3. UV-Vis Soğurma Pikleri": "3. UV-Vis Absorption Peaks",
    "3. XRD Bragg Pikleri & Scherrer Hesabı": "3. XRD Bragg Peaks & Scherrer Size",
    "3b. Aday Kristal Faz Eşleşmeleri (Bragg d-Aralığı)": "3b. Candidate Crystal Phase Matches (Bragg d-Spacing)",
    "3. Termal Bozunma Basamakları / Pikler": "3. Thermal Decomposition Steps / Peaks",
    "3b. Olası Termal Geçiş / Madde İpuçları": "3b. Tentative Thermal Transition / Material Hints",
    "3. Kromatografik Pik Entegrasyonu": "3. Chromatographic Peak Integration",
    "Raporu Kopyala": "Copy Report",
    "Tez Özetini Kopyala": "Copy Summary",
    "Sohbeti Temizle": "Clear Chat",
    "Gönder": "Send",
    "Sonuçlar Üzerinden Yapay Zeka ile Sohbet Et": "Ask AI About These Results",
    "Kapat": "Close",
    "Çubuk Diyagramını Göster": "Show Stick Overlay",
    "Çubukları Gizle": "Hide Stick Overlay",
    "Ayna Grafiği": "Mirror Plot",
    "Üst Üste": "Overlay",
    "Yığılmış (Stacked)": "Stacked",

    // Plot Studio
    "+ Seri Ekle": "+ Add Series",
    "Oturumu Kaydet (.json)": "Save Session (.json)",
    "Oturum Yükle (.json)": "Load Session (.json)",
    "Seri Düzenleyici & OriginLab Grafik Stüdyosu": "Series Manager & OriginLab Plot Studio",
    "1-Tık Palet:": "1-Click Palette:",
    "Zaman Gradyanı": "Time Gradient",
    "Makale Siyah-Gri": "Paper Grayscale",
    "Yüksek Kontrast": "High Contrast",
    "Eksen & Görünüm Özelleştirici": "Axis & Style Customizer",
    "Grafik Ana Başlığı": "Plot Title",
    "X Ekseni Başlığı": "X-Axis Title",
    "Y Ekseni Başlığı": "Y-Axis Title",
    "Yazı Boyutu (pt)": "Font Size (pt)",
    "Lejant Konumu": "Legend Position",
    "Grafik Dışı (Üst)": "Outside Top",
    "Sağ Üst İç": "Inside Top-Right",
    "Gizli": "Hidden",
    "X Sınırı (Min – Max)": "X Range (Min – Max)",
    "Y Sınırı (Min – Max)": "Y Range (Min – Max)",
    "X Ekseni Ters": "Reverse X Axis",
    "Y Ekseni Ters (Baş Aşağı)": "Invert Y Axis",
    "Stili Sıfırla": "Reset Style",
    "Seri / Lejant Adı": "Series / Legend Name",
    "Renk": "Color",
    "Çizgi Stili": "Line Style",
    "Kalınlık": "Width",
    "Sıra / Görünürlük": "Order / Visibility",

    // Table Headers
    "Dalga Sayısı (cm⁻¹)": "Wavenumber (cm⁻¹)",
    "Şiddet": "Intensity",
    "Bağıl Güç": "Rel. Strength",
    "Olası IR Bölgesi": "Tentative IR Region",
    "Seviye": "Strength",
    "Kimyasal Sınıf": "Chemical Class",
    "Benzerlik": "Similarity",
    "Kaynak": "Source",
    "Dalga Boyu (nm)": "Wavelength (nm)",
    "Spektral Bölge": "Spectral Region",
    "Faz Adı": "Phase Name",
    "Kategori": "Category",
    "Kristal Sistemi": "Crystal System",
    "Uyum Skoru": "Match Score",
    "Eşleşen Pik": "Matched Peaks",
    "İşlem": "Action",
    "Basamak": "Step",
    "Başlangıç (°C)": "Onset (°C)",
    "Maks. DTG (°C)": "Max DTG (°C)",
    "Bitiş (°C)": "Endset (°C)",
    "Kütle Kaybı": "Mass Loss",
    "Kalan Kütle": "Remaining",
    "Pik Sıcaklığı (°C)": "Peak Temp (°C)",
    "Termal Olay Yönü": "Event Direction",
    "Toplam Kayıp (%)": "Total Loss (%)",
    "Kalıntı (%)": "Residue (%)",
    "Dosya": "File",
    "Alıkonma (dk)": "Retention (min)",
    "Aralık (dk)": "Range (min)",
    "Yükseklik": "Height",
    "Alan (%)": "Area (%)",
    "Teorik Plaka (N)": "Plates (N)",

    // Footer & Custom Library
    "Bu platform eğitim, keşifsel analiz ve ön değerlendirme amaçlıdır; farmakope (EP/USP) veya endüstriyel kalite kontrol onayı yerine geçmez.":
      "For education, exploratory analysis, and preliminary screening only; does not replace pharmacopeial (EP/USP) or industrial QC release testing.",
    "Özel Laboratuvar Kütüphanem": "My Custom Lab Library",
    "Kayıtlı FTIR spektrumlarınız yalnızca bu tarayıcıda yerel olarak saklanır; ekip arkadaşlarınızla kütüphane dosyası olarak paylaşabilirsiniz.":
      "Saved FTIR spectra are stored locally in your browser only and can be exported/shared as JSON.",
    "Aktif Analizi Kütüphaneme Kaydet": "Save Active Analysis to Library",
    "Tarayıcı Kütüphanesine Kaydet": "Save to Browser Library",
    "Kütüphaneyi Dışa Aktar": "Export Library",
    "Kütüphane İçe Aktar": "Import Library",
    "Kayıt Adı": "Record Name",
    "Not (Opsiyonel)": "Note (Optional)",
    "Kinetik / Kalibrasyon": "Kinetics / Calibration",
    "Termal Kararlılık Karşılaştırma Tablosu": "Thermal Stability Comparison Table",
    "Çoklu XRD Karşılaştırma Tablosu": "Multi-XRD Comparison Table",
    "Tablo & Fiti Güncelle": "Update Table & Fit",
    "Kinetik Grafiği": "Kinetics Plot",
    "Bozunma (C/C₀)": "Degradation (C/C₀)",
    "1. Derece Fit": "1st-Order Fit",
    "Beer–Lambert": "Beer–Lambert",
    "Yukarıdaki hazır sorulardan birini seçin veya aktif analiz sonucu hakkında sorunuzu yazın.":
      "Pick a quick question above or ask anything about the active analysis result.",
    "Analitik Asistan": "Analytical Assistant",
    "Kopyala": "Copy",

    // v6.1 Polish: Exact Title-Case KPIs, Sections, Plot Axes, Table Headers & Tooltips
    "Tahmini Kimyasal Aile": "Predicted Chemical Family",
    "Referans Güven Skoru": "Reference Confidence",
    "Tespit Edilen Pik": "Detected Peaks",
    "Tespit Edilen Pikler": "Detected Peaks",
    "Sinyal Kalitesi (SNR)": "Signal Quality (SNR)",
    "Nem / CO₂ Kontrolü": "Moisture / CO₂ Check",
    "Belirgin O–H veya CO₂ girişimi yok": "No significant O–H or CO₂ interference",
    "Analiz için hazır": "Ready for analysis",
    "ALS Düzeltilmiş Absorbans": "ALS-Corrected Absorbance",
    "Ham Geçirgenlik (%T)": "Raw Transmittance (%T)",
    "ALS + SNV (Normalize)": "ALS + SNV (Normalized)",
    "2. Türev (d²A / dν̃²)": "2nd Derivative (d²A / dν̃²)",
    "2θ (Derece)": "2θ (deg)",
    "Şiddet (a.u.)": "Intensity (a.u.)",
    "Foton Enerjisi hν (eV)": "Photon Energy hν (eV)",
    "(αhν)² (Doğrudan Geçiş)": "(αhν)² (Direct Transition)",
    "(αhν)¹/² (Dolaylı Geçiş)": "(αhν)¹/² (Indirect Transition)",
    "Kalan Kütle (%)": "Remaining Mass (%)",
    "Isı Akışı (mW veya a.u.)": "Heat Flow (mW or a.u.)",
    "Alıkonma Süresi Rt (dk)": "Retention Time Rt (min)",
    "Dedektör Sinyali (mAU / a.u.)": "Detector Signal (mAU / a.u.)",
    "İleri Spektroskopi Araçları": "Advanced Spectroscopy Tools",
    "3. Yapay Zeka Sınıf Tahmini": "3. AI Class Prediction",
    "4. Referans Eşleşme Güveni": "4. Reference Match Confidence",
    "5. En Yakın 3 Referans Kütüphanesi Eşleşmesi": "5. Top 3 Reference Library Matches",
    "6. Tespit Edilen Kesin Pikler & Geniş Bantlar": "6. Detected Peaks & Broad Bands",
    "7. Yapay Zeka Raporu": "7. AI Interpretation Report",
    "Referans Adı": "Reference Name",
    "Ölçüm Tekniği": "Measurement Technique",
    "Kimyasal Bilgi": "Chemical Info",
    "Grafikte Kıyasla": "Mirror Compare",
    "ALS Şiddet": "ALS Intensity",
    "Ham Şiddet": "Raw Intensity",
    "Düz": "Solid",
    "Kesikli": "Dashed",
    "Noktalı": "Dotted",
    "Gizle": "Hide",
    "Sil": "Delete",
    "Göster": "Show",
    "Oto": "Auto",
    "Örn: Numune Karşılaştırma Grafiği": "e.g., Sample Comparison Plot",
    "Örn: Sentez Ürün #4": "e.g., Synthesis Product #4",
    "Örn: Kurutulmuş film, ATR kristal...": "e.g., Dried film, ATR crystal...",
    "Numune / Faz Notu (Opsiyonel)": "Sample / Phase Note (Optional)",
    "X-Işını Anodu (λ)": "X-Ray Anode (λ)",
    "Scherrer Sabiti (K)": "Scherrer Constant (K)",
    "Düşük": "Low",
    "Dengeli": "Balanced",
    "Yüksek": "High",
    "Ort. Kristalit Boyutu (D)": "Mean Crystallite Size (D)",
    "Kristallik İndeksi": "Crystallinity Index",
    "En Güçlü Pik (2θ)": "Strongest Peak (2θ)",
    "Radyasyon Kaynağı": "Radiation Source",
    "3. Bragg Pikleri & Kristalit Boyutları": "3. Bragg Peaks & Crystallite Sizes",
    "Düz. Şiddet": "Corr. Intensity",
    "Bağıl %": "Rel. %",
    "Kristalit D (nm)": "Crystallite D (nm)",
    "4. Aday Kristal Fazlar (Search-Match)": "4. Candidate Crystal Phases (Search-Match)",
    "Faz": "Phase",
    "Sistem": "System",
    "Skor": "Score",
    "Eşleşme": "Matches",
    "Grafik": "Plot",
    "Silikat": "Silicate",
    "Oksit": "Oxide",
    "Karbonat": "Carbonate",
    "Sülfat": "Sulfate",
    "Fosfat / Arsenat": "Phosphate / Arsenate",
    "Sülfür": "Sulfide",
    "Halojenür": "Halide",
    "Metal / Element": "Metal / Element",
    "Hidroksit / Hidrat": "Hydroxide / Hydrate",
    "Karbon / Nitrür / MOF": "Carbon / Nitride / MOF",
    "Polimer": "Polymer",
    "Numune / Boya / Yarı İletken Notu (Opsiyonel)": "Sample / Dye / Semiconductor Note (Optional)",
    "Doğrudan Geçiş (n = 2)": "Direct Transition (n = 2)",
    "Dolaylı Geçiş (n = 0.5)": "Indirect Transition (n = 0.5)",
    "Optik Bant Aralığı (Eg)": "Optical Bandgap (Eg)",
    "Baskın Soğurma (λmax)": "Dominant Absorption (λmax)",
    "Dolaylı Eg": "Indirect Eg",
    "Doğrudan Eg": "Direct Eg",
    "Doğrusal Tauc Uyum": "Linear Tauc Fit",
    "% Geçirgenlik": "% Transmittance",
    "3. Soğurma Pikleri (λmax)": "3. Absorption Peaks (λmax)",
    "5. Yapay Zeka Raporu": "5. AI Interpretation Report",
    "4. Yapay Zeka Raporu": "4. AI Interpretation Report",
    "Çok Güçlü": "Very Strong",
    "Güçlü": "Strong",
    "Orta": "Medium",
    "Zayıf": "Weak",
    "Geniş": "Broad",
    "Kapalı": "Off",
    "FTIR Analiz Modu": "FTIR Analysis Mode",
    "FTIR spektrum dosyası yükle": "Upload FTIR spectrum file",
    "Bu analiz sonucuyla ilgili sorunuzu yazın...": "Ask a question about this analysis result...",
    "Aromatik / C=C gerilmesi": "Aromatic / C=C stretch",
    "Karbonil C=O gerilmesi": "Carbonyl C=O stretch",
    "Ester / C–O / C–N gerilmesi": "Ester / C–O / C–N stretch",
    "Parmak izi bölgesi": "Fingerprint region",
    "Alifatik C–H gerilmesi": "Aliphatic C–H stretch",
    "O–H / N–H gerilmesi": "O–H / N–H stretch",
    "C–O gerilmesi": "C–O stretch",
    "Aromatik C–H eğilmesi": "Aromatic C–H bending",
    "C=C / C=O / Aromatik": "C=C / C=O / Aromatic",
    "C–H eğilmesi": "C–H bending",
    "C–O / C–N / P–O / Si–O": "C–O / C–N / P–O / Si–O",
    "Metal–Oksijen / Kafes titreşimi": "Metal–Oxygen / Lattice vibration",
  };

  function detectInitialLang() {
    try {
      const params = new URLSearchParams(global.location.search || "");
      const urlLang = (params.get("lang") || "").trim().toLowerCase();
      if (urlLang === "en" || urlLang === "tr") {
        global.localStorage?.setItem(STORAGE_KEY, urlLang);
        return urlLang;
      }
    } catch {
      // ignore
    }
    try {
      const stored = (global.localStorage?.getItem(STORAGE_KEY) || "").trim().toLowerCase();
      if (stored === "en" || stored === "tr") return stored;
    } catch {
      // ignore
    }
    const navLang = (global.navigator?.language || global.navigator?.userLanguage || "en").toLowerCase();
    return navLang.startsWith("tr") ? "tr" : "en";
  }

  let currentLang = detectInitialLang();

  // Store original Turkish strings weakly so switching back EN -> TR is 100% lossless
  const origTextMap = new WeakMap();
  const origAttrMap = new WeakMap();
  const TRANSLATED_ATTRS = ["placeholder", "title", "aria-label"];

  function translateString(trStr) {
    if (currentLang === "tr") return trStr;
    const raw = String(trStr ?? "");
    const leading = raw.match(/^\s*/)?.[0] || "";
    const trailing = raw.match(/\s*$/)?.[0] || "";
    const core = raw.trim();
    if (!core) return raw;

    if (Object.prototype.hasOwnProperty.call(TR_TO_EN, core)) {
      return leading + TR_TO_EN[core] + trailing;
    }
    // Common prefix/suffix dynamic patterns
    let out = core;
    out = out.replace(/^Desteklenen:\s*/i, "Supported: ");
    out = out.replace(/^Bağlam:\s*/i, "Context: ");
    out = out.replace(/^Kapalı\s*·\s*/i, "Off · ");
    out = out.replace(/^Seriler\s*\((\d+)\)$/, "Series ($1)");
    out = out.replace(/\((\d+)\s*pik\)/i, "($1 peaks)");
    out = out.replace(/^Algılanan Y:\s*/i, "Detected Y: ");
    out = out.replace(/→\s*Absorbansa çevrildi/, "→ converted to Absorbance");
    out = out.replace(/^Maks\.\s*Abs:/, "Max Abs:");
    out = out.replace(/^Dolaylı Eg:/, "Indirect Eg:");
    out = out.replace(/^Doğrudan Eg:/, "Direct Eg:");
    out = out.replace(/^Doğrusal Teğet/, "Linear Tangent");
    out = out.replace(/^Çok Güçlü$/, "Very Strong");
    out = out.replace(/^Güçlü$/, "Strong");
    out = out.replace(/^Orta$/, "Medium");
    out = out.replace(/^Zayıf$/, "Weak");
    out = out.replace(/^Geniş$/, "Broad");
    out = out.replace(/^(\d+(?:\.\d+)?)\s*Faz Taranır$/, "$1 Phases Searched");
    out = out.replace(/^(\d+(?:\.\d+)?)\s*Referans Madde Taranır$/, "$1 Reference Materials");
    out = out.replace(/^Referans Eşleşmesi:\s*/i, "Reference Match: ");
    out = out.replace(/^2\. İnteraktif FTIR Spektrumu\s*/, "2. Interactive FTIR Spectrum ");
    out = out.replace(/^(\d+)\s*Pik$/, "$1 Peaks");
    out = out.replace(/^(\d+)\s*Basamak$/, "$1 Steps");
    out = out.replace(/^(\d+)\s*Olay$/, "$1 Events");
    out = out.replace(/^(\d+)\s*Seri Seçildi \(Doğal Sıra\)$/, "$1 Series Selected (Natural Order)");
    out = out.replace(/^(\d+)\s*Seri$/, "$1 Series");
    out = out.replace(/^(\d+)\s*Pencere$/, "$1 Windows");
    out = out.replace(/^Ana Pik:\s*/, "Major Peak: ");
    out = out.replace(/^Yüksek Benzerlik • Kütüphane İçi$/, "High Similarity • In-Library");
    out = out.replace(/^Orta Benzerlik • İhtiyatlı Yorum$/, "Moderate Similarity • Review");
    out = out.replace(/^Düşük Benzerlik • Kütüphane Dışı$/, "Low Similarity • Out-of-Library");
    out = out.replace(/^Yüksek Kalite$/, "High Quality");
    out = out.replace(/^Orta Kalite$/, "Moderate Quality");
    out = out.replace(/^Düşük Kalite \/ Gürültülü$/, "Low Quality / Noisy");
    out = out.replace(/^Nem \/ O–H Bandı$/, "Moisture / O–H Band");
    out = out.replace(/^Temiz Spektrum$/, "Clean Spectrum");
    out = out.replace(/^Geniş bant ~/, "Broad band ~");
    out = out.replace(/model olasılığı$/, "model probability");
    out = out.replace(/Toplam Kütle Kaybı$/, "Total Mass Loss");
    out = out.replace(/Son Kalıntı \/ Kül$/, "Final Residue / Char");
    out = out.replace(/DTG Hızı:/, "DTG Rate:");
    out = out.replace(/mg → % Normalize Edildi/, "mg → wt% Normalized");
    out = out.replace(/Tahmini Kristallik İndeksi/, "Estimated Crystallinity Index");
    out = out.replace(/(\d+)\s*Bragg Piki/, "$1 Bragg Peaks");
    out = out.replace(/Ort\. Teorik Plaka \(N\)/, "Mean Theoretical Plates (N)");
    out = out.replace(/Min\. Komşu Ayırma Gücü/, "Min. Adjacent Resolution");
    out = out.replace(/Ana Pik Alanı:/, "Major Peak Area:");
    out = out.replace(/Toplam Alan:/, "Total Area:");
    out = out.replace(/Tek Pik$/, "Single Peak");
    out = out.replace(/^AI Raporu Aktif$/, "AI Report Active");
    out = out.replace(/^AI Pasif$/, "AI Inactive");
    out = out.replace(/^AI Hatası$/, "AI Error");
    out = out.replace(/^Zaman Aşımı$/, "Timeout");
    out = out.replace(/^4 Bölümlü Değerlendirme$/, "4-Section Report");
    out = out.replace(/^5 Bölümlü Bütüncül Yorum$/, "5-Section Holistic Report");
    out = out.replace(/Referans Tablosu$/, "Reference Table");
    out = out.replace(/\(Doğrudan Geçiş\)$/, "(Direct Transition)");
    out = out.replace(/\(Dolaylı Geçiş\)$/, "(Indirect Transition)");
    out = out.replace(/\(doğal sıra\)/, "(natural order)");
    out = out.replace(/Ortak aralık:/, "Shared range:");
    out = out.replace(/Maks\. Bozunma \/ Giderim/, "Max Removal / Degradation");
    out = out.replace(/Kinetik Fit/, "Kinetic Fit");
    out = out.replace(/Seriler Ort\. Kristalit D/, "Mean Crystallite D Across Series");
    out = out.replace(/Ort\. Kristallik İndeksi/, "Mean Crystallinity Index");
    out = out.replace(/Çoklu Faz Analizi/, "Multi-Phase Analysis");
    out = out.replace(/Çoklu Kıyas/, "Multi-Compare");
    out = out.replace(/İlk Numune T₅%/, "First Sample T₅%");
    out = out.replace(/Son Numune Kalıntı/, "Last Sample Residue");
    out = out.replace(/Çoklu Enjeksiyon/, "Multi-Injection");
    out = out.replace(/İzlenen Ortak Pik/, "Tracked Common Peaks");
    out = out.replace(/İlk Seri Ana Pik/, "First Series Major Peak");
    out = out.replace(/İlk Seri Plaka \(N\)/, "First Series Plates (N)");
    out = out.replace(/KB toplam • Çoklu seri analizi hazır/, "KB total • Ready for batch analysis");
    out = out.replace(/KB • Tekli analiz hazır/, "KB • Ready for single analysis");
    out = out.replace(/KB • Çoklu analiz için en az 2 dosya seçin/, "KB • Select at least 2 files for batch");
    out = out.replace(/^Sentez \/ Dosya:/, "File:");
    out = out.replace(/• Sekme:/, "• Sheet:");
    out = out.replace(/• Mod:/, "• Mode:");
    out = out.replace(/• Anod:/, "• Anode:");
    out = out.replace(/• Segment:/, "• Segment:");
    out = out.replace(/nokta \(/, "pts (");
    out = out.replace(/1\. Isıtma/, "1st Heating");
    out = out.replace(/2\. Isıtma/, "2nd Heating");
    out = out.replace(/3\. Isıtma/, "3rd Heating");
    out = out.replace(/4\. Isıtma/, "4th Heating");
    out = out.replace(/1\. Soğutma/, "1st Cooling");
    out = out.replace(/2\. Soğutma/, "2nd Cooling");
    out = out.replace(/3\. Soğutma/, "3rd Cooling");
    out = out.replace(/Güçlü$/, "Strong");
    out = out.replace(/Orta$/, "Medium");
    out = out.replace(/Zayıf$/, "Weak");
    out = out.replace(/Geniş$/, "Broad");
    return leading + out + trailing;
  }

  function applyToDom(rootEl) {
    const scope = rootEl || document.body;
    if (!scope) return;

    // Update <html lang> & <title>
    document.documentElement.lang = currentLang;
    document.title =
      currentLang === "en"
        ? "Spectroscopy & Analytical Characterization Workbench"
        : "Spektroskopi & Analitik Karakterizasyon Platformu";

    // Sync TR | EN pill buttons
    document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
      const active = btn.dataset.langBtn === currentLang;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    // Walk text nodes (skip SCRIPT/STYLE/CODE/Plotly SVG text)
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent) return NodeFilter.FILTER_REJECT;
        const tag = parent.tagName;
        if (tag === "SCRIPT" || tag === "STYLE" || tag === "NOSCRIPT") return NodeFilter.FILTER_REJECT;
        if (parent.closest(".plotly, .js-plotly-plot, #api-status-badge, .ai-body, .chat-bubble")) {
          return NodeFilter.FILTER_REJECT;
        }
        return node.nodeValue && node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    let n;
    while ((n = walker.nextNode())) {
      if (!origTextMap.has(n)) {
        origTextMap.set(n, n.nodeValue);
      }
      const orig = origTextMap.get(n);
      const next = currentLang === "en" ? translateString(orig) : orig;
      if (n.nodeValue !== next) n.nodeValue = next;
    }

    // Translate key attributes
    scope.querySelectorAll?.("[placeholder], [title], [aria-label]").forEach((el) => {
      if (el.closest(".plotly, .js-plotly-plot")) return;
      let stored = origAttrMap.get(el);
      if (!stored) {
        stored = {};
        origAttrMap.set(el, stored);
      }
      TRANSLATED_ATTRS.forEach((attr) => {
        if (!el.hasAttribute(attr)) return;
        if (!(attr in stored)) stored[attr] = el.getAttribute(attr);
        const orig = stored[attr];
        const next = currentLang === "en" ? translateString(orig) : orig;
        if (el.getAttribute(attr) !== next) el.setAttribute(attr, next);
      });
    });
  }

  function setLang(nextLang) {
    const clean = String(nextLang || "").toLowerCase().startsWith("en") ? "en" : "tr";
    const changed = clean !== currentLang;
    currentLang = clean;
    try {
      global.localStorage?.setItem(STORAGE_KEY, clean);
    } catch {
      // ignore
    }
    try {
      const url = new URL(global.location.href);
      url.searchParams.set("lang", clean);
      global.history?.replaceState?.({}, "", url.toString());
    } catch {
      // ignore
    }
    applyToDom(document.body);
    if (changed) {
      listeners.forEach((fn) => {
        try {
          fn(clean);
        } catch {
          // keep other subscribers healthy
        }
      });
    }
  }

  const api = {
    getLang: () => currentLang,
    isEn: () => currentLang === "en",
    setLang,
    t: (trText, enText) => (currentLang === "en" ? enText : trText),
    translateString,
    applyToDom,
    onLangChange: (cb) => {
      if (typeof cb === "function") listeners.add(cb);
      return () => listeners.delete(cb);
    },
    CLASS_LABELS_TR,
    CLASS_LABELS_EN,
    IR_REGIONS_TR,
    IR_REGIONS_EN,
    QUICK_PROMPTS_TR,
    QUICK_PROMPTS_EN,
    getClassLabel: (cls) => {
      if (!cls) return "-";
      const tbl = currentLang === "en" ? CLASS_LABELS_EN : CLASS_LABELS_TR;
      return tbl[cls] || cls;
    },
    getIrRegions: () => (currentLang === "en" ? IR_REGIONS_EN : IR_REGIONS_TR),
    getQuickPrompts: (modKey) => {
      const src = currentLang === "en" ? QUICK_PROMPTS_EN : QUICK_PROMPTS_TR;
      return src[modKey] || src.ftir;
    },
  };

  global.LabI18n = api;

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
      btn.addEventListener("click", () => setLang(btn.dataset.langBtn));
    });
    applyToDom(document.body);
  });
})(window);
