// Canlı arka uç servisi adresi (yalnızca dahili yönlendirme için; kullanıcı arayüzünde gösterilmez).
const PROD_API_URL = "https://ftir-analyzer-api.onrender.com";
const IS_LOCAL_HOST = ["127.0.0.1", "localhost", ""].includes(window.location.hostname);
const API_BASE_URL = IS_LOCAL_HOST
  ? "http://127.0.0.1:8000"
  : PROD_API_URL || "http://127.0.0.1:8000";

const FETCH_TIMEOUT_MS = 90000;
const HEALTH_TIMEOUT_MS = 65000;
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
const MAX_BATCH_FILES = 50;
const MAX_BATCH_TOTAL_BYTES = 30 * 1024 * 1024;
const TRASH_ICON_SVG =
  '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4h6v2"/></svg>';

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

const IR_REGIONS = [
  { x0: 3150, x1: 3650, label: "O–H / N–H", fill: "rgba(14, 165, 233, 0.11)" },
  { x0: 2800, x1: 3050, label: "C–H", fill: "rgba(16, 185, 129, 0.11)" },
  { x0: 1650, x1: 1780, label: "C=O", fill: "rgba(245, 158, 11, 0.13)" },
  { x0: 1450, x1: 1620, label: "Aromatik / C=C", fill: "rgba(139, 92, 246, 0.11)" },
  { x0: 400, x1: 1450, label: "Parmak İzi", fill: "rgba(100, 116, 139, 0.08)" },
];

const QUICK_PROMPTS_BY_MODULE = {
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

// DOM References
const themeToggleBtn = document.getElementById("theme-toggle-btn");
const themeIconMoon = document.getElementById("theme-icon-moon");
const themeIconSun = document.getElementById("theme-icon-sun");
const apiStatusBadge = document.getElementById("api-status-badge");
const apiStatusText = document.getElementById("api-status-text");

const modulePills = document.querySelectorAll(".module-pill");
const modulePanels = {
  ftir: document.getElementById("module-ftir"),
  uvvis: document.getElementById("module-uvvis"),
  xrd: document.getElementById("module-xrd"),
  tga: document.getElementById("module-tga"),
  chromatography: document.getElementById("module-chromatography"),
};

const tabButtons = document.querySelectorAll("#module-ftir > .mode-tabs .tab-btn[data-tab]");
const singlePane = document.getElementById("single-pane");
const comparePane = document.getElementById("compare-pane");
const batchPane = document.getElementById("batch-pane");

const fileInput = document.getElementById("file-input");
const dropZone = document.getElementById("drop-zone");
const dropEmptyState = document.getElementById("drop-empty-state");
const dropFileCard = document.getElementById("drop-file-card");
const selectedFileExt = document.getElementById("selected-file-ext");
const selectedFileName = document.getElementById("selected-file-name");
const selectedFileLabel = document.getElementById("selected-file-label");
const singleSheetWrap = document.getElementById("single-sheet-wrap");
const singleSheetSelect = document.getElementById("single-sheet-select");
const sampleNoteInput = document.getElementById("sample-note");
const audienceSelect = document.getElementById("audience-mode");
const peakSensitivitySelect = document.getElementById("peak-sensitivity");
const useAiCheckbox = document.getElementById("use-ai-checkbox");
const baselineMethodSelect = document.getElementById("baseline-method");
const alsLamSelect = document.getElementById("als-lam");
const searchModeSelect = document.getElementById("search-mode");
const cutMinInput = document.getElementById("cut-min-cm1");
const cutMaxInput = document.getElementById("cut-max-cm1");
const flattenDiamondCheckbox = document.getElementById("flatten-atr-diamond");
const analyzeBtn = document.getElementById("analyze-btn");
const singleClearBtn = document.getElementById("single-clear-btn");
const singleClearAllBtn = document.getElementById("single-clear-all-btn");
const errorBanner = document.getElementById("error-banner");
const loadingBanner = document.getElementById("loading-banner");
const resultsSection = document.getElementById("results-section");

const ftirCoordBadge = document.getElementById("ftir-coord-badge");
const peaksFilterInput = document.getElementById("peaks-filter-input");
const toggleIrRegionsBtn = document.getElementById("toggle-ir-regions-btn");
const ftirShowBaselineBtn = document.getElementById("ftir-show-baseline-btn");
const ftirInvertYBtn = document.getElementById("ftir-invert-y-btn");
const ftirManualPinBtn = document.getElementById("ftir-manual-pin-btn");
const ftirClearPinsBtn = document.getElementById("ftir-clear-pins-btn");
const ftirGridBtn = document.getElementById("ftir-grid-btn");
const ftirPubBtn = document.getElementById("ftir-pub-btn");
const downloadPlotPngBtn = document.getElementById("download-plot-png-btn");
const downloadPlotSvgBtn = document.getElementById("download-plot-svg-btn");
const copyAiBtn = document.getElementById("copy-ai-btn");
const copyThesisBtn = document.getElementById("copy-thesis-btn");

const mirrorPlotCard = document.getElementById("mirror-plot-card");
const mirrorTitleEl = document.getElementById("mirror-title");
const mirrorSubtitleEl = document.getElementById("mirror-subtitle");
const mirrorCloseBtn = document.getElementById("mirror-close-btn");
const mirrorPngBtn = document.getElementById("mirror-png-btn");
const mirrorSvgBtn = document.getElementById("mirror-svg-btn");

const compareFileInput = document.getElementById("compare-file-input");
const compareDropZone = document.getElementById("compare-drop-zone");
const compareSelectedLabel = document.getElementById("compare-selected-label");
const compareFileChips = document.getElementById("compare-file-chips");
const compareSheetsWrap = document.getElementById("compare-sheets-wrap");
const compareSampleNoteInput = document.getElementById("compare-sample-note");
const compareAudienceSelect = document.getElementById("compare-audience-mode");
const compareUseAiCheckbox = document.getElementById("compare-use-ai-checkbox");
const compareBtn = document.getElementById("compare-btn");
const compareAddBtn = document.getElementById("compare-add-btn");
const compareClearBtn = document.getElementById("compare-clear-btn");
const compareErrorBanner = document.getElementById("compare-error-banner");
const compareLoadingBanner = document.getElementById("compare-loading-banner");
const compareResultsSection = document.getElementById("compare-results-section");
const compareCoordBadge = document.getElementById("compare-coord-badge");
const compareIrRegionsBtn = document.getElementById("compare-ir-regions-btn");
const compareInvertYBtn = document.getElementById("compare-invert-y-btn");
const compareGridBtn = document.getElementById("compare-grid-btn");
const comparePubBtn = document.getElementById("compare-pub-btn");
const comparePlotPngBtn = document.getElementById("compare-plot-png-btn");
const comparePlotSvgBtn = document.getElementById("compare-plot-svg-btn");
const subtractControlsBar = document.getElementById("subtract-controls-bar");
const subtractKSlider = document.getElementById("subtract-k-slider");
const subtractKVal = document.getElementById("subtract-k-val");
const subtractAutoBtn = document.getElementById("subtract-auto-btn");
const copyCompareAiBtn = document.getElementById("copy-compare-ai-btn");
const copyCompareThesisBtn = document.getElementById("copy-compare-thesis-btn");

const chatCard = document.getElementById("chat-card");
const chatContextBadge = document.getElementById("chat-context-badge");
const quickPromptsContainer = document.getElementById("quick-prompts-container");
const chatMessagesEl = document.getElementById("chat-messages");
const chatErrorBanner = document.getElementById("chat-error-banner");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSendBtn = document.getElementById("chat-send-btn");
const chatClearBtn = document.getElementById("chat-clear-btn");

// Application state
let activeModule = "ftir";
let activeTab = "single";

let selectedFile = null;
let lastResult = null;
let currentView = "als";
let currentZoom = "full";
let showIrRegionsSingle = false;
let ftirShowBaseline = false;
let ftirInvertY = false;
let ftirShowGrid = true;
let ftirPubMode = false;
let ftirManualPinActive = false;
let manualPins = [];
let selectedPeakWn = null;

let activeMirrorRef = null;
let mirrorMode = "mirror";

let compareFiles = [];
let compareSheetSelections = {};
let lastCompareResult = null;
let currentCompareView = "als_corrected";
let currentCompareLayout = "overlay";
let currentCompareZoom = "full";
let showIrRegionsCompare = false;
let compareInvertY = false;
let compareShowGrid = true;
let comparePubMode = false;
let lastBatchResult = null;

const moduleResults = { uvvis: null, xrd: null, tga: null, chromatography: null };
const chatHistoryByKey = {
  ftir_single: [],
  ftir_compare: [],
  ftir_batch: [],
  uvvis: [],
  xrd: [],
  tga: [],
  chromatography: [],
};
const chatPendingByKey = {};

let cachedRefCount = null;
let cachedXrdPhaseCount = null;
let systemIsReady = false;
let healthRetryCount = 0;
let healthRetryTimer = null;
let wakeupStartMs = null;
let wakeupTickTimer = null;

function _isEn() {
  return Boolean(window.LabI18n?.isEn?.());
}

function _langCode() {
  return window.LabI18n?.getLang?.() || "tr";
}

function _t(trText, enText) {
  return _isEn() ? enText : trText;
}

/* ------------------ Utilities ------------------ */
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function translateChemClass(cls) {
  if (window.LabI18n?.getClassLabel) return window.LabI18n.getClassLabel(cls);
  return cls ? CLASS_LABELS_TR[cls] || cls : "-";
}

function localizeClassMentions(text) {
  let out = String(text ?? "");
  const tbl = _isEn() ? (window.LabI18n?.CLASS_LABELS_EN || CLASS_LABELS_TR) : CLASS_LABELS_TR;
  Object.entries(tbl).forEach(([raw, lbl]) => {
    out = out.replace(new RegExp(`'${raw}'`, "g"), `'${lbl}'`);
    out = out.replace(new RegExp(`\\b${raw}\\b`, "g"), lbl);
  });
  return out;
}

function formatFormulaHtml(text) {
  const safe = escapeHtml(text);
  return safe.replace(/([₀₁₂₃₄₅₆₇₈₉])/g, (ch) => {
    const map = { "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9" };
    return `<sub>${map[ch] || ch}</sub>`;
  });
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function renderSafeMarkdown(mdText) {
  const safe = escapeHtml(mdText);
  const lines = safe.split(/\r?\n/);
  let html = "";
  let listTag = null;

  const closeList = () => {
    if (listTag) {
      html += `</${listTag}>`;
      listTag = null;
    }
  };

  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      closeList();
      continue;
    }
    if (/^#{1,4}\s+/.test(line)) {
      closeList();
      html += `<h4>${formatInlineMarkdown(line.replace(/^#{1,4}\s+/, ""))}</h4>`;
    } else if (/^[-*]\s+/.test(line)) {
      if (listTag !== "ul") {
        closeList();
        html += "<ul>";
        listTag = "ul";
      }
      html += `<li>${formatInlineMarkdown(line.replace(/^[-*]\s+/, ""))}</li>`;
    } else if (/^\d+\.\s+/.test(line)) {
      if (listTag !== "ol") {
        closeList();
        html += "<ol>";
        listTag = "ol";
      }
      html += `<li>${formatInlineMarkdown(line.replace(/^\d+\.\s+/, ""))}</li>`;
    } else {
      closeList();
      html += `<p>${formatInlineMarkdown(line)}</p>`;
    }
  }
  closeList();
  return html;
}

async function copyTextWithFeedback(btnEl, text, originalLabel) {
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } finally {
      document.body.removeChild(ta);
    }
  }
  const prev = originalLabel || btnEl.textContent;
  btnEl.textContent = "Kopyalandı ✓";
  setTimeout(() => {
    btnEl.textContent = prev;
  }, 1800);
}

/* ------------------ Theme & Status ------------------ */
function getActiveTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  const safeTheme = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", safeTheme);
  if (themeIconMoon && themeIconSun) {
    themeIconMoon.classList.toggle("hidden", safeTheme === "dark");
    themeIconSun.classList.toggle("hidden", safeTheme === "light");
  }
  try {
    localStorage.setItem("ftir_theme", safeTheme);
  } catch {
    // ignore
  }
  if (lastResult) renderSpectrumPlot(lastResult);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
  if (activeMirrorRef && lastResult) renderCurrentMirrorPlot();
  if (window.LabWorkbench) {
    window.LabWorkbench.redrawSingleTools?.();
    window.LabWorkbench.redrawBatchPca?.();
  }
  if (window.LabAnalytical) window.LabAnalytical.redrawAll();
}

if (themeToggleBtn) {
  themeToggleBtn.addEventListener("click", () => {
    applyTheme(getActiveTheme() === "dark" ? "light" : "dark");
  });
}

try {
  const savedTheme = localStorage.getItem("ftir_theme");
  if (savedTheme === "dark" || savedTheme === "light") applyTheme(savedTheme);
} catch {
  // ignore
}

function updateReferenceMetadataTexts(refCount) {
  if (!refCount || Number(refCount) <= 0) return;
  const refFormatted = Number(refCount).toLocaleString(_isEn() ? "en-US" : "tr-TR");
  const heroRefEl = document.getElementById("hero-ref-summary");
  if (heroRefEl) {
    heroRefEl.textContent = _isEn()
      ? `Spectroscopy & Chemometrics Lab • ${refFormatted} Open ATR-FTIR References`
      : `Spektroskopi & Kemometri Laboratuvarı • ${refFormatted} Açık ATR-FTIR Referansı`;
  }
  const footerRefEl = document.getElementById("footer-ref-summary");
  if (footerRefEl) {
    footerRefEl.textContent = _isEn()
      ? `Spectroscopy & Analytical Characterization Platform • ${refFormatted} open-access FTIR references • Uploaded files are not stored after your session.`
      : `Spektroskopi & Analitik Karakterizasyon Platformu • ${refFormatted} açık erişimli FTIR referansı • Yüklenen ölçüm verileri oturum dışında saklanmaz.`;
  }
  if (cachedXrdPhaseCount) {
    const badge = document.getElementById("xrd-phases-count-badge");
    if (badge) {
      const xf = Number(cachedXrdPhaseCount).toLocaleString(_isEn() ? "en-US" : "tr-TR");
      badge.textContent = _isEn() ? `${xf} Phases Searched` : `${xf} Faz Taranır`;
    }
  }
}

function _renderWakeupBadgeText() {
  if (systemIsReady) return;
  const elapsedSec = wakeupStartMs ? Math.max(0, Math.floor((Date.now() - wakeupStartMs) / 1000)) : 0;
  apiStatusText.textContent = elapsedSec >= 2
    ? _t(`Analiz motoru uyanıyor (~30 sn)… (${elapsedSec} sn)`, `Waking up cloud engine (~30s)… (${elapsedSec}s)`)
    : _t("Analiz motoru uyanıyor (~30 sn)…", "Waking up cloud engine (~30s)…");
}

function setStatusPreparing() {
  if (systemIsReady) return;
  apiStatusBadge.className = "status-pill status-checking";
  if (!wakeupStartMs) wakeupStartMs = Date.now();
  _renderWakeupBadgeText();
  if (!wakeupTickTimer) {
    wakeupTickTimer = setInterval(() => {
      if (systemIsReady) {
        clearInterval(wakeupTickTimer);
        wakeupTickTimer = null;
        return;
      }
      _renderWakeupBadgeText();
    }, 1000);
  }
}

function setStatusReconnecting() {
  apiStatusBadge.className = "status-pill status-checking";
  apiStatusText.textContent = _t(
    "Analiz motoru hazırlanıyor, bağlantı yeniden deneniyor...",
    "Preparing analysis engine, retrying connection..."
  );
}

function isTransientNetworkError(err) {
  if (!err || err.name === "AbortError") return false;
  const msg = String(err.message || err).toLowerCase();
  return (
    err instanceof TypeError ||
    msg.includes("failed to fetch") ||
    msg.includes("networkerror") ||
    msg.includes("network request failed") ||
    msg.includes("load failed")
  );
}

function validateUploadSelection(fileList, maxCount = MAX_BATCH_FILES) {
  const arr = Array.from(fileList || []);
  if (!arr.length) return null;
  if (arr.length > maxCount) {
    return `En fazla ${maxCount} dosya seçebilirsiniz (seçili: ${arr.length}).`;
  }
  const oversized = arr.find((f) => Number(f.size) > MAX_UPLOAD_BYTES);
  if (oversized) {
    const mb = (Number(oversized.size) / (1024 * 1024)).toFixed(2);
    return `'${oversized.name}' dosyası (${mb} MB) 5 MB tekil dosya sınırını aşıyor.`;
  }
  const totalBytes = arr.reduce((acc, f) => acc + (Number(f.size) || 0), 0);
  if (totalBytes > MAX_BATCH_TOTAL_BYTES) {
    const mb = (totalBytes / (1024 * 1024)).toFixed(2);
    return `Toplam dosya boyutu (${mb} MB) 30 MB sınırını aşıyor. Lütfen bazı dosyaları kaldırın.`;
  }
  return null;
}

function mergeUniqueFilesSorted(existingFiles, incomingFiles, maxCount = MAX_BATCH_FILES) {
  const combined = [];
  const seen = new Set();
  let duplicatesSkipped = 0;

  const pushUnique = (f) => {
    if (!f) return;
    const key = `${f.name}::${Number(f.size) || 0}`;
    if (seen.has(key)) {
      duplicatesSkipped += 1;
      return;
    }
    seen.add(key);
    combined.push(f);
  };

  (Array.from(existingFiles || [])).forEach(pushUnique);
  (Array.from(incomingFiles || [])).forEach(pushUnique);

  const sorted = window.LabPlotStudio
    ? window.LabPlotStudio.naturalSortFiles(combined)
    : combined.sort((a, b) => a.name.localeCompare(b.name, "tr"));

  const truncated = sorted.length > maxCount;
  return {
    files: sorted.slice(0, maxCount),
    duplicatesSkipped,
    truncated,
  };
}

function renderQueueChips(containerEl, files, onRemoveAt) {
  if (!containerEl) return;
  if (!files || !files.length) {
    containerEl.innerHTML = "";
    containerEl.classList.add("hidden");
    return;
  }

  containerEl.innerHTML = files
    .map(
      (f, idx) => `
      <span class="file-chip">
        <span class="chip-file-label">${idx + 1}. ${escapeHtml(f.name)} (${(f.size / 1024).toFixed(1)} KB)</span>
        <button type="button" class="chip-remove-btn" data-remove-idx="${idx}" aria-label="Dosyayı kaldır" title="Bu dosyayı listeden sil">
          ${TRASH_ICON_SVG}
        </button>
      </span>
    `
    )
    .join("");
  containerEl.classList.remove("hidden");

  if (!containerEl.dataset.queueBound) {
    containerEl.dataset.queueBound = "1";
    containerEl.addEventListener("click", (e) => {
      const btn = e.target.closest(".chip-remove-btn[data-remove-idx]");
      if (!btn) return;
      e.stopPropagation();
      const idx = Number(btn.dataset.removeIdx);
      if (Number.isInteger(idx) && typeof containerEl._onQueueRemove === "function") {
        containerEl._onQueueRemove(idx);
      }
    });
  }
  containerEl._onQueueRemove = onRemoveAt;
}

function setStatusReady(refCount) {
  systemIsReady = true;
  if (healthRetryTimer) {
    clearTimeout(healthRetryTimer);
    healthRetryTimer = null;
  }
  if (wakeupTickTimer) {
    clearInterval(wakeupTickTimer);
    wakeupTickTimer = null;
  }
  wakeupStartMs = null;
  if (refCount) cachedRefCount = Number(refCount);
  apiStatusBadge.className = "status-pill status-ok";
  if (cachedRefCount && cachedRefCount > 0) {
    const refFormatted = cachedRefCount.toLocaleString(_isEn() ? "en-US" : "tr-TR");
    apiStatusText.textContent = _isEn()
      ? `System Ready • ${refFormatted} Refs`
      : `Sistem Hazır • ${refFormatted} Referans`;
    updateReferenceMetadataTexts(cachedRefCount);
  } else {
    apiStatusText.textContent = _t("Sistem Hazır", "System Ready");
  }
}

function markSystemReady() {
  if (!systemIsReady) {
    setStatusReady(cachedRefCount);
    if (!cachedRefCount) checkApiHealth(true);
  }
}

async function _singleTimedFetch(url, options, timeoutMs) {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw new Error(
        `İşlem ${Math.round(timeoutMs / 1000)} saniye içinde tamamlanamadı. Lütfen tekrar deneyin.`
      );
    }
    throw err;
  } finally {
    clearTimeout(timerId);
  }
}

async function fetchWithTimeout(url, options = {}, timeoutMs = FETCH_TIMEOUT_MS, retryOpts = {}) {
  try {
    return await _singleTimedFetch(url, options, timeoutMs);
  } catch (err) {
    if (!retryOpts.noRetry && isTransientNetworkError(err)) {
      const retryMsg = "Analiz motoru hazırlanıyor, bağlantı otomatik yeniden deneniyor...";
      setStatusReconnecting();
      if (typeof retryOpts.onRetry === "function") {
        retryOpts.onRetry(retryMsg);
      }
      fetch(`${API_BASE_URL}/health`).catch(() => {});
      await new Promise((resolve) => setTimeout(resolve, 2500));
      try {
        return await _singleTimedFetch(url, options, timeoutMs);
      } catch (retryErr) {
        if (isTransientNetworkError(retryErr)) {
          throw new Error(
            "Sunucuya şu an ulaşılamıyor. İnternet bağlantınızı kontrol edin veya analiz motorunun uyanması için birkaç saniye bekleyip tekrar deneyin."
          );
        }
        throw retryErr;
      }
    }
    if (isTransientNetworkError(err)) {
      throw new Error(
        "Sunucuya şu an ulaşılamıyor. İnternet bağlantınızı kontrol edin veya analiz motorunun uyanması için birkaç saniye bekleyip tekrar deneyin."
      );
    }
    throw err;
  }
}

async function checkApiHealth(silentRetry = false) {
  if (!IS_LOCAL_HOST && !PROD_API_URL) {
    setStatusPreparing();
    return;
  }
  if (!silentRetry) setStatusPreparing();

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/health`, {}, HEALTH_TIMEOUT_MS, { noRetry: true });
    if (!resp.ok) throw new Error("Not ready");
    const data = await resp.json();
    setStatusReady(data.n_reference_spectra);
    if (data.n_xrd_reference_phases) {
      cachedXrdPhaseCount = Number(data.n_xrd_reference_phases);
      const badge = document.getElementById("xrd-phases-count-badge");
      if (badge) {
        const xf = cachedXrdPhaseCount.toLocaleString(_isEn() ? "en-US" : "tr-TR");
        badge.textContent = _isEn() ? `${xf} Phases Searched` : `${xf} Faz Taranır`;
      }
    }
  } catch {
    if (!systemIsReady) {
      setStatusPreparing();
      if (healthRetryCount < 6) {
        const waitMs = [10000, 15000, 22000, 30000, 35000, 45000][healthRetryCount] || 30000;
        healthRetryCount += 1;
        healthRetryTimer = setTimeout(() => checkApiHealth(true), waitMs);
      }
    }
  }
}

/* ------------------ Excel Multi-Sheet Inspector ------------------ */
async function inspectExcelSheets(file) {
  const ext = (file?.name || "").split(".").pop().toLowerCase();
  if (ext !== "xlsx" && ext !== "xls") return [];
  const fd = new FormData();
  fd.append("file", file);
  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/inspect-sheets`, { method: "POST", body: fd }, 25000, { noRetry: true });
    if (!resp.ok) return [];
    const data = await resp.json();
    return Array.isArray(data.sheets) ? data.sheets : [];
  } catch {
    return [];
  }
}

async function inspectExcelSheetsForSelect(file, wrapEl, selectEl) {
  if (!wrapEl || !selectEl) return;
  wrapEl.classList.add("hidden");
  selectEl.innerHTML = "";
  const sheets = await inspectExcelSheets(file);
  if (sheets.length >= 2) {
    selectEl.innerHTML = sheets.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join("");
    wrapEl.classList.remove("hidden");
  }
}

/* ------------------ Stepped Loader ------------------ */
function setStepperRetryMessage(stepperEl, msg) {
  if (!stepperEl || !msg) return;
  const activeTxt = stepperEl.querySelector(".step-item.active span:last-child");
  if (activeTxt) activeTxt.textContent = msg;
}

function startStepper(stepperEl) {
  if (!stepperEl) return [];
  stepperEl.classList.remove("hidden");
  const steps = stepperEl.querySelectorAll(".step-item");
  steps.forEach((s, idx) => {
    const lbl = s.querySelector("span:last-child");
    if (lbl && s.dataset.origLabel) lbl.textContent = s.dataset.origLabel;
    else if (lbl && !s.dataset.origLabel) s.dataset.origLabel = lbl.textContent;
    if (lbl && _isEn() && window.LabI18n?.translateString) {
      lbl.textContent = window.LabI18n.translateString(s.dataset.origLabel || lbl.textContent);
    }
    s.classList.toggle("active", idx === 0);
    s.classList.remove("done");
  });
  // Calm cold-start notice when free cloud server is still waking from idle
  let wakeNote = stepperEl.querySelector(".coldstart-hint");
  if (!systemIsReady) {
    if (!wakeNote) {
      wakeNote = document.createElement("div");
      wakeNote.className = "coldstart-hint";
      stepperEl.appendChild(wakeNote);
    }
    wakeNote.textContent = _t(
      "Ücretsiz bulut sunucu uyku modundan uyanıyor — ilk istek ~30–40 sn sürebilir.",
      "Free cloud server is waking up from idle — the first request may take ~30–40s."
    );
    wakeNote.classList.remove("hidden");
  } else if (wakeNote) {
    wakeNote.classList.add("hidden");
  }
  const t1 = setTimeout(() => {
    if (steps[0]) {
      steps[0].classList.remove("active");
      steps[0].classList.add("done");
    }
    if (steps[1]) steps[1].classList.add("active");
  }, 800);
  const t2 = setTimeout(() => {
    if (steps[1]) {
      steps[1].classList.remove("active");
      steps[1].classList.add("done");
    }
    if (steps[2]) steps[2].classList.add("active");
  }, 2200);
  return [t1, t2];
}

function stopStepper(stepperEl, timers) {
  (timers || []).forEach((t) => clearTimeout(t));
  if (stepperEl) stepperEl.classList.add("hidden");
}

/* ------------------ Module & Tab Navigation ------------------ */
function switchModule(modKey) {
  activeModule = modKey;
  modulePills.forEach((pill) => {
    const on = pill.dataset.module === modKey;
    pill.classList.toggle("active", on);
    pill.setAttribute("aria-selected", on ? "true" : "false");
  });
  Object.entries(modulePanels).forEach(([k, panel]) => {
    if (panel) panel.classList.toggle("hidden", k !== modKey);
  });
  if (modKey === "ftir") {
    switchFtirSubTab(activeTab || "single");
  } else {
    window.LabAnalytical?.syncSubtabUI?.(modKey);
  }
  refreshChatVisibility();
}

modulePills.forEach((pill) => {
  pill.addEventListener("click", () => switchModule(pill.dataset.module));
});

tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => switchFtirSubTab(btn.dataset.tab));
});

audienceSelect.addEventListener("change", () => {
  compareAudienceSelect.value = audienceSelect.value;
});
compareAudienceSelect.addEventListener("change", () => {
  audienceSelect.value = compareAudienceSelect.value;
});

function switchFtirSubTab(targetTab) {
  activeTab = targetTab;
  tabButtons.forEach((b) => {
    const on = b.dataset.tab === targetTab;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", on ? "true" : "false");
  });
  singlePane?.classList.toggle("hidden", activeTab !== "single");
  comparePane?.classList.toggle("hidden", activeTab !== "compare");
  batchPane?.classList.toggle("hidden", activeTab !== "batch");
  refreshChatVisibility();
}

/* ------------------ Single FTIR Mode ------------------ */
function handleSingleOrBatchFtirSelection(fileList) {
  const arr = window.LabPlotStudio
    ? window.LabPlotStudio.naturalSortFiles(fileList)
    : Array.from(fileList || []);
  if (!arr.length) return;
  if (arr.length >= 2) {
    setCompareFiles(arr);
    switchFtirSubTab("compare");
    const notice = document.getElementById("ftir-redirect-notice");
    const nText = document.getElementById("ftir-redirect-text");
    const pcaBtn = document.getElementById("ftir-goto-pca-btn");
    if (notice) {
      if (nText) {
        nText.textContent = `${arr.length} dosya algılandı — Çoklu Kıyas & Çıkarma (A − kB) sekmesine aktarıldı.`;
      }
      pcaBtn?.classList.toggle("hidden", arr.length < 4);
      notice.classList.remove("hidden");
    }
    return;
  }
  setSelectedFile(arr[0]);
}

document.getElementById("ftir-goto-pca-btn")?.addEventListener("click", () => {
  if (compareFiles.length >= 4 && window.LabWorkbench?.setBatchFiles) {
    window.LabWorkbench.setBatchFiles(compareFiles);
  }
  document.getElementById("ftir-redirect-notice")?.classList.add("hidden");
  switchFtirSubTab("batch");
});

function setSelectedFile(file) {
  selectedFile = file;
  const extMatch = (file.name || "").match(/\.([^.]+)$/);
  const ext = extMatch ? extMatch[1].toUpperCase() : "DOSYA";
  if (selectedFileExt) selectedFileExt.textContent = ext;
  if (selectedFileName) selectedFileName.textContent = file.name;
  if (selectedFileLabel) selectedFileLabel.textContent = `${(file.size / 1024).toFixed(1)} KB • Analiz için hazır`;
  dropEmptyState?.classList.add("hidden");
  dropFileCard?.classList.remove("hidden");
  singleClearAllBtn?.classList.remove("hidden");
  analyzeBtn.disabled = false;
  errorBanner.classList.add("hidden");
  inspectExcelSheetsForSelect(file, singleSheetWrap, singleSheetSelect);
}

function clearSingleFile() {
  selectedFile = null;
  if (fileInput) fileInput.value = "";
  dropFileCard?.classList.add("hidden");
  dropEmptyState?.classList.remove("hidden");
  singleClearAllBtn?.classList.add("hidden");
  if (singleSheetWrap) singleSheetWrap.classList.add("hidden");
  if (singleSheetSelect) singleSheetSelect.innerHTML = "";
  errorBanner.classList.add("hidden");
  analyzeBtn.disabled = true;
}

singleClearBtn?.addEventListener("click", (e) => {
  e.stopPropagation();
  clearSingleFile();
});
singleClearAllBtn?.addEventListener("click", clearSingleFile);

dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener("change", () => {
  if (fileInput.files && fileInput.files.length > 0) {
    handleSingleOrBatchFtirSelection(fileInput.files);
    fileInput.value = "";
  }
});
dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("drag-over");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) handleSingleOrBatchFtirSelection(e.dataTransfer.files);
});

document.querySelectorAll(".toggle-btn[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".toggle-btn[data-view]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentView = btn.dataset.view;
    if (lastResult) renderSpectrumPlot(lastResult);
  });
});

document.querySelectorAll(".zoom-group [data-zoom]").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentZoom = btn.dataset.zoom;
    selectedPeakWn = null;
    highlightActivePeakRow();
    updateZoomButtonStates(".zoom-group [data-zoom]", "zoom", currentZoom);
    if (lastResult) renderSpectrumPlot(lastResult);
  });
});

if (toggleIrRegionsBtn) {
  toggleIrRegionsBtn.addEventListener("click", () => {
    showIrRegionsSingle = !showIrRegionsSingle;
    toggleIrRegionsBtn.setAttribute("aria-pressed", showIrRegionsSingle ? "true" : "false");
    toggleIrRegionsBtn.classList.toggle("active", showIrRegionsSingle);
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (ftirShowBaselineBtn) {
  ftirShowBaselineBtn.addEventListener("click", () => {
    ftirShowBaseline = !ftirShowBaseline;
    ftirShowBaselineBtn.setAttribute("aria-pressed", ftirShowBaseline ? "true" : "false");
    ftirShowBaselineBtn.classList.toggle("active", ftirShowBaseline);
    if (ftirShowBaseline && currentView !== "raw") {
      currentView = "raw";
      document.querySelectorAll(".toggle-btn[data-view]").forEach((b) => {
        b.classList.toggle("active", b.dataset.view === "raw");
      });
    }
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (ftirInvertYBtn) {
  ftirInvertYBtn.addEventListener("click", () => {
    ftirInvertY = !ftirInvertY;
    ftirInvertYBtn.setAttribute("aria-pressed", ftirInvertY ? "true" : "false");
    ftirInvertYBtn.classList.toggle("active", ftirInvertY);
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (ftirGridBtn) {
  ftirGridBtn.addEventListener("click", () => {
    ftirShowGrid = !ftirShowGrid;
    ftirGridBtn.setAttribute("aria-pressed", ftirShowGrid ? "true" : "false");
    ftirGridBtn.classList.toggle("active", ftirShowGrid);
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (ftirPubBtn) {
  ftirPubBtn.addEventListener("click", () => {
    ftirPubMode = !ftirPubMode;
    ftirPubBtn.setAttribute("aria-pressed", ftirPubMode ? "true" : "false");
    ftirPubBtn.classList.toggle("active", ftirPubMode);
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (ftirManualPinBtn) {
  ftirManualPinBtn.addEventListener("click", () => {
    ftirManualPinActive = !ftirManualPinActive;
    ftirManualPinBtn.setAttribute("aria-pressed", ftirManualPinActive ? "true" : "false");
    ftirManualPinBtn.classList.toggle("active", ftirManualPinActive);
    document.getElementById("spectrum-plot")?.classList.toggle("plot-manual-pin", ftirManualPinActive);
  });
}

if (ftirClearPinsBtn) {
  ftirClearPinsBtn.addEventListener("click", () => {
    manualPins = [];
    ftirClearPinsBtn.classList.add("hidden");
    if (lastResult) renderSpectrumPlot(lastResult);
  });
}

if (downloadPlotPngBtn) {
  downloadPlotPngBtn.addEventListener("click", () => {
    if (!lastResult) return;
    const base = (lastResult.file_info?.filename || "ftir_spektrum").replace(/\.[^/.]+$/, "");
    window.LabPlot?.downloadImage("spectrum-plot", "png", `${base}_ftir_grafik`);
  });
}

if (downloadPlotSvgBtn) {
  downloadPlotSvgBtn.addEventListener("click", () => {
    if (!lastResult) return;
    const base = (lastResult.file_info?.filename || "ftir_spektrum").replace(/\.[^/.]+$/, "");
    window.LabPlot?.downloadImage("spectrum-plot", "svg", `${base}_ftir_vektorel`);
  });
}

async function runAnalysis() {
  if (!selectedFile) return;
  const valErr = validateUploadSelection([selectedFile], 1);
  if (valErr) {
    errorBanner.textContent = valErr;
    errorBanner.classList.remove("hidden");
    return;
  }

  errorBanner.classList.add("hidden");
  const stepperTimers = startStepper(loadingBanner);
  analyzeBtn.disabled = true;

  const formData = new FormData();
  formData.append("file", selectedFile);
  formData.append("sample_note", sampleNoteInput.value || "");
  formData.append("audience_mode", audienceSelect.value || "student");
  formData.append("peak_sensitivity", peakSensitivitySelect?.value || "medium");
  formData.append("baseline_method", baselineMethodSelect?.value || "als");
  formData.append("als_lam", alsLamSelect?.value || "100000");
  formData.append("search_mode", searchModeSelect?.value || "hybrid");
  formData.append("flatten_atr_diamond", flattenDiamondCheckbox?.checked ? "true" : "false");
  const cutMin = (cutMinInput?.value || "").trim();
  const cutMax = (cutMaxInput?.value || "").trim();
  if (cutMin) formData.append("cut_min_cm1", cutMin);
  if (cutMax) formData.append("cut_max_cm1", cutMax);
  if (singleSheetWrap && !singleSheetWrap.classList.contains("hidden") && singleSheetSelect?.value) {
    formData.append("sheet_name", singleSheetSelect.value);
  }
  formData.append("use_ai", useAiCheckbox.checked ? "true" : "false");
  formData.append("lang", _langCode());

  try {
    const resp = await fetchWithTimeout(
      `${API_BASE_URL}/analyze`,
      { method: "POST", body: formData },
      FETCH_TIMEOUT_MS,
      { onRetry: (msg) => setStepperRetryMessage(loadingBanner, msg) }
    );
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `İstek tamamlanamadı (Kod: ${resp.status})`);
    }
    markSystemReady();
    lastResult = payload;
    selectedPeakWn = null;
    manualPins = [];
    activeMirrorRef = null;
    mirrorPlotCard?.classList.add("hidden");
    ftirClearPinsBtn?.classList.add("hidden");
    currentZoom = "full";
    updateZoomButtonStates(".zoom-group [data-zoom]", "zoom", "full");
    window.LabWorkbench?.resetSingleTools?.();
    chatHistoryByKey.ftir_single = [];
    renderResults(payload);
    refreshChatVisibility();
  } catch (err) {
    errorBanner.textContent = err.message || "Analiz sırasında beklenmeyen bir hata oluştu.";
    errorBanner.classList.remove("hidden");
  } finally {
    stopStepper(loadingBanner, stepperTimers);
    analyzeBtn.disabled = false;
  }
}

analyzeBtn.addEventListener("click", runAnalysis);

/* ------------------ Plotting Helpers ------------------ */
function updateZoomButtonStates(selector, dataKey, activeVal) {
  document.querySelectorAll(selector).forEach((b) => {
    b.classList.toggle("active", b.dataset[dataKey] === activeVal);
  });
}

function buildIrRegionDecorations(wnArr, showRegions, theme) {
  if (!showRegions || !wnArr || wnArr.length === 0) return { shapes: [], annotations: [] };
  const minW = Math.min(...wnArr);
  const maxW = Math.max(...wnArr);
  const shapes = [];
  const annotations = [];
  const regions = window.LabI18n?.getIrRegions ? window.LabI18n.getIrRegions() : IR_REGIONS;

  regions.forEach((reg) => {
    const lo = Math.max(minW, reg.x0);
    const hi = Math.min(maxW, reg.x1);
    if (hi - lo < 40) return;
    shapes.push({
      type: "rect",
      xref: "x",
      yref: "paper",
      x0: hi,
      x1: lo,
      y0: 0,
      y1: 1,
      fillcolor: reg.fill,
      line: { width: 0 },
      layer: "below",
    });
    annotations.push({
      x: (lo + hi) / 2,
      y: 0.99,
      xref: "x",
      yref: "paper",
      text: reg.label,
      showarrow: false,
      font: { size: 10, color: theme.regionLabelColor },
      yanchor: "top",
    });
  });

  return { shapes, annotations };
}

function buildNonOverlappingPeakTraces(peaks, peakYField, markerTextPos, theme) {
  if (!peakYField || !peaks || peaks.length === 0) return [];

  const strongSorted = [...peaks].sort((a, b) => {
    const scoreA = (a.is_broad_band || a.is_boundary_band ? 25 : 0) + (a.relative_strength_pct || 0);
    const scoreB = (b.is_broad_band || b.is_boundary_band ? 25 : 0) + (b.relative_strength_pct || 0);
    return scoreB - scoreA;
  });

  const topMarkers = strongSorted.slice(0, 26).sort((a, b) => b.wavenumber_cm1 - a.wavenumber_cm1);
  const labeledSet = new Set();
  const placedWns = [];
  const minGapCm1 = 92;

  for (const p of strongSorted) {
    if (placedWns.length >= 14) break;
    if (placedWns.every((w) => Math.abs(w - p.wavenumber_cm1) >= minGapCm1)) {
      labeledSet.add(p.wavenumber_cm1);
      placedWns.push(p.wavenumber_cm1);
    }
  }

  return [
    {
      x: topMarkers.map((p) => p.wavenumber_cm1),
      y: topMarkers.map((p) => p[peakYField]),
      type: "scatter",
      mode: "markers+text",
      name: _t("Tespit Edilen Pikler", "Detected Peaks"),
      text: topMarkers.map((p) => (labeledSet.has(p.wavenumber_cm1) ? `${p.wavenumber_cm1}` : "")),
      textposition: markerTextPos,
      textfont: { size: 10.5, color: theme.peakTextColor },
      hovertext: topMarkers.map((p) => `${p.wavenumber_cm1} cm⁻¹ (${p.strength})<br>${p.ir_region || ""}`),
      hoverinfo: "text+y",
      marker: { color: theme.peakColor, size: 7, symbol: "diamond" },
    },
  ];
}

let ftirSingleStudio = null;
let ftirCompareStudio = null;
let ftirSingleOfflineSession = false;

function getFtirSingleStudio() {
  if (ftirSingleStudio || !window.LabPlotStudio) return ftirSingleStudio;
  ftirSingleStudio = window.LabPlotStudio.createStudio({
    mountId: "ftir-single-studio-mount",
    moduleKey: "ftir_single",
    acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx,.spa,.0,.1,.2,.opus",
    defaultXTitle: "Dalga Sayısı (cm⁻¹)",
    defaultYTitle: "ALS Düzeltilmiş Absorbans",
    defaultReverseX: true,
    defaultInvertY: false,
    getActiveViewKey: () => currentView,
    onRenderRequest: () => {
      if (lastResult || ftirSingleOfflineSession) renderSpectrumPlot(lastResult);
    },
    onAddFiles: async (pickedFiles) => {
      const merged = [selectedFile, ...pickedFiles].filter(Boolean);
      if (merged.length >= 2) {
        setCompareFiles(merged);
        switchFtirSubTab("compare");
        await runComparison(false);
      }
    },
    onLoadSession: () => {
      ftirSingleOfflineSession = true;
      lastResult = null;
      resultsSection?.classList.remove("hidden");
      document.getElementById("file-meta-summary").textContent = "Kayıtlı grafik oturumundan geri yüklendi";
      renderSpectrumPlot(null);
    },
  });
  return ftirSingleStudio;
}

function getFtirCompareStudio() {
  if (ftirCompareStudio || !window.LabPlotStudio) return ftirCompareStudio;
  ftirCompareStudio = window.LabPlotStudio.createStudio({
    mountId: "ftir-compare-studio-mount",
    moduleKey: "ftir_compare",
    acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx,.spa,.0,.1,.2,.opus",
    defaultXTitle: "Dalga Sayısı (cm⁻¹)",
    defaultYTitle: "ALS Düzeltilmiş Absorbans",
    defaultReverseX: true,
    defaultInvertY: false,
    getActiveViewKey: () => currentCompareView,
    onRenderRequest: () => {
      const st = ftirCompareStudio.getStyle();
      if (currentCompareLayout !== "difference") {
        currentCompareLayout = st.stacked ? "stacked" : "overlay";
        document.querySelectorAll(".compare-layout-btn").forEach((b) => {
          b.classList.toggle("active", b.dataset.clayout === currentCompareLayout);
        });
      }
      renderComparePlot(lastCompareResult);
    },
    onAddFiles: async (pickedFiles) => {
      addCompareFiles(pickedFiles);
      if (compareFiles.length >= 2) {
        await runComparison(true);
      }
    },
    onLoadSession: () => {
      compareResultsSection?.classList.remove("hidden");
      document.getElementById("compare-meta-summary").textContent = "Kayıtlı çoklu grafik oturumundan geri yüklendi";
      renderComparePlot(null);
    },
  });
  return ftirCompareStudio;
}

function renderSpectrumPlot(data) {
  if (!window.LabPlot) return;
  const pal = window.LabPlot.getPalette(ftirPubMode);
  const studio = getFtirSingleStudio();

  if (!data && ftirSingleOfflineSession && studio) {
    const built = studio.buildPlotlyTracesAndLayoutOpts(currentView, {
      defaultXTitle: "Dalga Sayısı (cm⁻¹)",
      defaultYTitle: "ALS Düzeltilmiş Absorbans",
      invertY: ftirInvertY,
      showGrid: ftirShowGrid,
      pubMode: ftirPubMode,
    });
    window.LabPlot.render("spectrum-plot", built.traces, built.layoutOpts);
    return;
  }
  if (!data) return;

  let wn = data.spectrum.wavenumbers_cm1;
  let yTitle = _t("ALS Düzeltilmiş Absorbans", "ALS-Corrected Absorbance");
  let peakYField = "intensity_als";
  let defaultPos = "top center";

  if (currentView === "raw") {
    yTitle = _t("Ham Absorbans", "Raw Absorbance");
    peakYField = "intensity_raw";
  } else if (currentView === "transmittance") {
    yTitle = _t("Ham Geçirgenlik (%T)", "Raw Transmittance (%T)");
    peakYField = "intensity_transmittance_pct";
    defaultPos = "bottom center";
  } else if (currentView === "snv") {
    wn = data.spectrum.grid_wavenumbers_cm1 || wn;
    yTitle = _t("ALS + SNV (Normalize)", "ALS + SNV (Normalized)");
    peakYField = null;
  } else if (currentView === "second_derivative") {
    yTitle = _t("2. Türev (d²A / dν̃²)", "2nd Derivative (d²A / dν̃²)");
    peakYField = null;
  }

  const effectiveInvertY = ftirInvertY || Boolean(studio?.getStyle()?.invertY);
  const markerTextPos = effectiveInvertY
    ? defaultPos === "top center"
      ? "bottom center"
      : "top center"
    : defaultPos;

  const { shapes, annotations } = buildIrRegionDecorations(wn, showIrRegionsSingle, pal);
  const minWn = Math.min(...wn);
  const maxWn = Math.max(...wn);

  let xRange = null;
  if (selectedPeakWn !== null) {
    xRange = [Math.min(maxWn, selectedPeakWn + 200), Math.max(minWn, selectedPeakWn - 200)];
  } else if (currentZoom === "functional") {
    xRange = [Math.min(4000, maxWn), 1500];
  } else if (currentZoom === "fingerprint") {
    xRange = [1500, minWn];
  }

  let traces = [];
  let layoutOpts = {
    xTitle: "Dalga Sayısı (cm⁻¹)",
    yTitle,
    reverseX: true,
    xRange,
    invertY: effectiveInvertY,
    showGrid: ftirShowGrid,
    pubMode: ftirPubMode,
    topMargin: showIrRegionsSingle ? 40 : 28,
    shapes,
    annotations,
  };

  if (studio && studio.getSeries().length) {
    const built = studio.buildPlotlyTracesAndLayoutOpts(currentView, {
      defaultXTitle: "Dalga Sayısı (cm⁻¹)",
      defaultYTitle: yTitle,
      xRange,
      invertY: effectiveInvertY,
      showGrid: ftirShowGrid,
      pubMode: ftirPubMode,
      topMargin: showIrRegionsSingle ? 40 : 28,
      shapes,
      annotations,
    });
    traces = built.traces;
    layoutOpts = built.layoutOpts;
  } else {
    let yVals = data.spectrum.als_corrected;
    if (currentView === "raw") yVals = data.spectrum.raw_absorbance;
    else if (currentView === "transmittance") yVals = data.spectrum.raw_transmittance_pct || data.spectrum.raw_absorbance;
    else if (currentView === "snv") yVals = data.spectrum.als_snv;
    else if (currentView === "second_derivative") yVals = data.spectrum.second_derivative || data.spectrum.als_corrected;
    traces.push({
      x: wn,
      y: yVals,
      type: "scatter",
      mode: "lines",
      name: yTitle,
      line: { color: pal.primaryLine, width: ftirPubMode ? 2.3 : 2.1 },
    });
  }

  traces.push(...buildNonOverlappingPeakTraces(data.peaks, peakYField, markerTextPos, pal));

  if (
    ftirShowBaseline &&
    currentView === "raw" &&
    Array.isArray(data.spectrum.baseline) &&
    data.spectrum.baseline.length === wn.length
  ) {
    traces.push({
      x: wn,
      y: data.spectrum.baseline,
      type: "scatter",
      mode: "lines",
      name: `Taban Çizgisi (${(data.preprocessing?.baseline_method || "als").toUpperCase()})`,
      line: { color: "#f59e0b", width: 1.8, dash: "dash" },
    });
  }

  if (selectedPeakWn !== null && peakYField && data.peaks) {
    const selPeak = data.peaks.find((p) => p.wavenumber_cm1 === selectedPeakWn);
    if (selPeak && selPeak[peakYField] !== undefined) {
      traces.push({
        x: [selPeak.wavenumber_cm1],
        y: [selPeak[peakYField]],
        type: "scatter",
        mode: "markers+text",
        name: "Seçili Pik",
        text: [`★ ${selPeak.wavenumber_cm1} cm⁻¹`],
        textposition: markerTextPos,
        textfont: { size: 11.5, color: "#0d9488", family: "JetBrains Mono, monospace" },
        marker: { color: "#0d9488", size: 12, symbol: "circle-open", line: { width: 2.5 } },
      });
    }
  }

  if (manualPins.length > 0) {
    traces.push({
      x: manualPins.map((p) => p.x),
      y: manualPins.map((p) => p.y),
      type: "scatter",
      mode: "markers+text",
      name: "Manuel Pikler",
      text: manualPins.map((p) => `${p.x.toFixed(1)}`),
      textposition: markerTextPos,
      textfont: { size: 10.5, color: "#0d9488", family: "JetBrains Mono, monospace" },
      marker: { color: "#0d9488", size: 9, symbol: "x" },
    });
  }

  window.LabPlot.render("spectrum-plot", traces, layoutOpts);

  if (ftirCoordBadge) ftirCoordBadge.textContent = "X: — cm⁻¹  |  Y: —";
  window.LabPlot.attachCoordReadout("spectrum-plot", ftirCoordBadge, "cm⁻¹");
  window.LabPlot.attachClickPin("spectrum-plot", (xVal, yVal) => {
    if (!ftirManualPinActive) return;
    manualPins.push({ x: xVal, y: yVal });
    ftirClearPinsBtn?.classList.remove("hidden");
    renderSpectrumPlot(lastResult);
  });
}

/* ------------------ Reference Mirror Plot ------------------ */
function renderCurrentMirrorPlot() {
  if (!activeMirrorRef || !lastResult || !window.LabPlot) return;
  mirrorTitleEl.textContent = `Referans Ayna Grafiği — ${activeMirrorRef.label}`;
  mirrorSubtitleEl.textContent =
    `${translateChemClass(activeMirrorRef.chem_class)} • Kaynak: ${activeMirrorRef.source} • ` +
    `Teknik: ${activeMirrorRef.technique || "-"}`;

  window.LabPlot.renderMirrorPlot("mirror-plot", {
    userWn: lastResult.spectrum.grid_wavenumbers_cm1 || lastResult.spectrum.wavenumbers_cm1,
    userY: lastResult.spectrum.als_snv || lastResult.spectrum.als_corrected,
    userLabel: lastResult.file_info?.filename || "Yüklenen Numune",
    refWn: activeMirrorRef.wavenumbers_cm1,
    refY: activeMirrorRef.als_snv_unit,
    refLabel: activeMirrorRef.label,
    mode: mirrorMode,
    pubMode: ftirPubMode,
    showGrid: ftirShowGrid,
  });
}

async function openMirrorForMatch(refIndex) {
  if (refIndex === undefined || refIndex === null || !lastResult) return;
  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/reference/${Number(refIndex)}`, {}, 30000);
    if (!resp.ok) throw new Error(`Referans verisi alınamadı (Kod: ${resp.status})`);
    activeMirrorRef = await resp.json();
    mirrorPlotCard.classList.remove("hidden");
    renderCurrentMirrorPlot();
    mirrorPlotCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (err) {
    errorBanner.textContent = err.message || "Referans eğrisi yüklenemedi.";
    errorBanner.classList.remove("hidden");
  }
}

function openMirrorForCustomRecord(customId) {
  if (!customId || !lastResult || !window.LabCustomLibrary) return;
  const rec = window.LabCustomLibrary.getRecordById(customId);
  if (!rec) return;
  activeMirrorRef = {
    label: rec.label,
    chem_class: rec.chem_class,
    source: "Özel Kütüphane",
    technique: rec.technique || "Tarayıcı Kaydı",
    wavenumbers_cm1: rec.grid_wavenumbers_cm1,
    als_snv_unit: rec.als_snv_unit,
  };
  mirrorPlotCard.classList.remove("hidden");
  renderCurrentMirrorPlot();
  mirrorPlotCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

document.querySelectorAll(".mirror-mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".mirror-mode-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    mirrorMode = btn.dataset.mmode;
    renderCurrentMirrorPlot();
  });
});
mirrorCloseBtn?.addEventListener("click", () => {
  activeMirrorRef = null;
  mirrorPlotCard?.classList.add("hidden");
});
mirrorPngBtn?.addEventListener("click", () => window.LabPlot?.downloadImage("mirror-plot", "png", "referans_ayna_grafik"));
mirrorSvgBtn?.addEventListener("click", () => window.LabPlot?.downloadImage("mirror-plot", "svg", "referans_ayna_vektorel"));

/* ------------------ FTIR Results Rendering ------------------ */
function renderProbBars(probMap) {
  return Object.entries(probMap)
    .map(([cls, prob]) => {
      const pct = (prob * 100).toFixed(1);
      return `
        <div class="prob-row">
          <span>${escapeHtml(translateChemClass(cls))}</span>
          <div class="prob-bar-bg"><div class="prob-bar-fill" style="width:${pct}%"></div></div>
          <span class="mono">${pct}%</span>
        </div>
      `;
    })
    .join("");
}

function renderConfidenceGauge(ood) {
  const simVal = Number(ood.max_cosine_similarity || 0);
  const pctNum = Math.max(0, Math.min(100, simVal * 100));
  const pctStr = pctNum.toFixed(1);
  const thrPct = Math.round(Number(ood.threshold || 0.7) * 100);
  const arcTotal = Math.PI * 95;
  const arcDash = ((pctNum / 100) * arcTotal).toFixed(2);
  const strokeColor = pctNum >= thrPct ? "#10b981" : pctNum >= 55 ? "#f59e0b" : "#ef4444";

  const thrAngle = Math.PI * (1 - thrPct / 100);
  const tx1 = (120 + 87 * Math.cos(thrAngle)).toFixed(1);
  const ty1 = (115 - 87 * Math.sin(thrAngle)).toFixed(1);
  const tx2 = (120 + 103 * Math.cos(thrAngle)).toFixed(1);
  const ty2 = (115 - 103 * Math.sin(thrAngle)).toFixed(1);

  const alertClass = ood.is_ood ? "alert-warning" : "alert-ok";
  const statusText = ood.is_ood
    ? "Eğitim referans kütüphanesindeki spektrumlarla düşük yapısal benzerlik tespit edildi; sınıf tahminini piklerle birlikte değerlendirin."
    : "Spektrum, referans kütüphanesindeki örneklerle güçlü yapısal uyum göstermektedir (kütüphane içi).";

  return `
    <div class="gauge-card-body">
      <div class="gauge-wrap">
        <svg class="gauge-svg" viewBox="0 0 240 135" role="img" aria-label="Referans benzerlik göstergesi %${pctStr}">
          <path d="M 25 115 A 95 95 0 0 1 215 115" fill="none" stroke="var(--bar-bg)" stroke-width="15" stroke-linecap="round" />
          <path d="M 25 115 A 95 95 0 0 1 215 115" fill="none" stroke="${strokeColor}" stroke-width="15" stroke-linecap="round" stroke-dasharray="${arcDash} ${arcTotal.toFixed(2)}" />
          <line x1="${tx1}" y1="${ty1}" x2="${tx2}" y2="${ty2}" stroke="var(--text-strong)" stroke-width="2.5" />
          <text x="120" y="96" text-anchor="middle" class="gauge-score-text">%${pctStr}</text>
          <text x="120" y="114" text-anchor="middle" class="gauge-sub-text">Kütüphane Kosinüs Benzerliği</text>
          <text x="24" y="131" text-anchor="middle" class="gauge-sub-text">%0</text>
          <text x="216" y="131" text-anchor="middle" class="gauge-sub-text">%100</text>
        </svg>
      </div>
      <div class="gauge-meta mono">Güvenli Eşleşme Eşiği: ≥ %${thrPct}</div>
      <div class="alert ${alertClass}" style="width:100%;margin-top:4px">${escapeHtml(statusText)}</div>
    </div>
  `;
}

function computeMoistureAndCo2Summary(data) {
  if (data.diagnostics) {
    const d = data.diagnostics;
    if (d.has_moisture_oh && d.has_co2_band) {
      return { value: "Nem (O–H) + CO₂ İzi", sub: `O–H ~${d.moisture_peak_cm1} cm⁻¹ • CO₂ temizlendi`, cls: "kpi-badge-warn" };
    }
    if (d.has_moisture_oh) {
      return { value: "Nem / O–H Bandı", sub: `Geniş bant ~${d.moisture_peak_cm1} cm⁻¹`, cls: "kpi-badge-warn" };
    }
    if (d.has_co2_band) {
      return { value: "CO₂ İzi Arındırıldı", sub: "~2350 cm⁻¹ atmosferik bant düzeltildi", cls: "" };
    }
    return { value: "Temiz Spektrum", sub: "Belirgin O–H veya CO₂ girişimi yok", cls: "kpi-badge-ok" };
  }
  const hasOh = Array.isArray(data.broad_bands) && data.broad_bands.length > 0;
  return hasOh
    ? { value: "Nem / O–H Bandı", sub: `~${data.broad_bands[0].wavenumber_cm1} cm⁻¹`, cls: "kpi-badge-warn" }
    : { value: "Temiz Spektrum", sub: "Geniş O–H bandı belirgin değil", cls: "kpi-badge-ok" };
}

function renderKpiBar(data) {
  const sup = data.predictions.superclass;
  const supTr = translateChemClass(sup.predicted);
  const topProb = Math.round((sup.probabilities[sup.predicted] || 0) * 1000) / 10;

  document.getElementById("kpi-family-value").textContent = supTr;
  document.getElementById("kpi-family-sub").textContent = `%${topProb.toFixed(1)} model olasılığı`;

  const simPct = (Number(data.ood.max_cosine_similarity || 0) * 100).toFixed(1);
  const simEl = document.getElementById("kpi-confidence-value");
  const simSubEl = document.getElementById("kpi-confidence-sub");
  simEl.textContent = `%${simPct}`;
  if (!data.ood.is_ood) {
    simSubEl.textContent = "Yüksek Benzerlik • Kütüphane İçi";
    simEl.className = "kpi-value mono kpi-badge-ok";
  } else {
    simSubEl.textContent = "Düşük Benzerlik • Dikkatli Yorumlayın";
    simEl.className = "kpi-value mono kpi-badge-warn";
  }

  const peaks = data.peaks || [];
  const mainPeak = peaks.length
    ? peaks.reduce((best, p) => (p.relative_strength_pct > best.relative_strength_pct ? p : best), peaks[0])
    : null;
  document.getElementById("kpi-peaks-value").textContent = `${peaks.length} Pik`;
  document.getElementById("kpi-peaks-sub").textContent = mainPeak ? `Ana Pik: ${mainPeak.wavenumber_cm1} cm⁻¹` : "Belirgin pik yok";

  const snrValEl = document.getElementById("kpi-snr-value");
  const snrSubEl = document.getElementById("kpi-snr-sub");
  const diagSnr = data.diagnostics;
  if (snrValEl && snrSubEl) {
    if (diagSnr && diagSnr.snr !== undefined && diagSnr.snr !== null) {
      snrValEl.textContent = `${Number(diagSnr.snr).toFixed(1)}`;
      snrSubEl.textContent = `${diagSnr.snr_quality || "Orta"} Kalite`;
      snrValEl.className =
        diagSnr.snr_quality === "Yüksek"
          ? "kpi-value mono kpi-badge-ok"
          : diagSnr.snr_quality === "Düşük"
            ? "kpi-value mono kpi-badge-warn"
            : "kpi-value mono";
    } else {
      snrValEl.textContent = "-";
      snrSubEl.textContent = "-";
      snrValEl.className = "kpi-value mono";
    }
  }

  const diag = computeMoistureAndCo2Summary(data);
  const diagValEl = document.getElementById("kpi-diagnostics-value");
  diagValEl.textContent = diag.value;
  diagValEl.className = `kpi-value ${diag.cls}`;
  document.getElementById("kpi-diagnostics-sub").textContent = diag.sub;
}

function renderPeaksTable(peaks) {
  const peakBody = document.querySelector("#peaks-table tbody");
  const filterQ = (peaksFilterInput?.value || "").trim().toLowerCase();
  const visible = (peaks || []).filter((p) => {
    if (!filterQ) return true;
    return (
      String(p.wavenumber_cm1).includes(filterQ) ||
      String(p.ir_region || "").toLowerCase().includes(filterQ) ||
      String(p.strength || "").toLowerCase().includes(filterQ)
    );
  });

  if (visible.length === 0) {
    peakBody.innerHTML = `<tr><td colspan="6">Eşleşen pik bulunamadı.</td></tr>`;
    return;
  }

  peakBody.innerHTML = visible
    .map((p) => {
      const isActive = selectedPeakWn === p.wavenumber_cm1;
      return `
        <tr class="peak-row-clickable ${isActive ? "peak-row-active" : ""}" data-wn="${p.wavenumber_cm1}" title="Grafikte ${p.wavenumber_cm1} cm⁻¹ üzerine yakınlaş">
          <td class="mono">
            <strong>${p.wavenumber_cm1}</strong>
            ${p.is_boundary_band ? '<span class="tag-boundary">Sınır Bandı</span>' : ""}
            ${p.is_broad_band ? '<span class="tag-boundary">Geniş Bant</span>' : ""}
          </td>
          <td class="mono">${p.intensity_als.toFixed(4)}</td>
          <td class="mono">${p.intensity_raw.toFixed(4)}</td>
          <td class="mono">%${p.relative_strength_pct.toFixed(1)}</td>
          <td>${escapeHtml(p.strength)}</td>
          <td>${escapeHtml(p.ir_region || "-")}</td>
        </tr>
      `;
    })
    .join("");
}

function highlightActivePeakRow() {
  document.querySelectorAll("#peaks-table tbody tr[data-wn]").forEach((row) => {
    row.classList.toggle("peak-row-active", Number(row.dataset.wn) === selectedPeakWn);
  });
}

peaksFilterInput?.addEventListener("input", () => {
  if (lastResult) renderPeaksTable(lastResult.peaks);
});

document.getElementById("peaks-table")?.addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-wn]");
  if (!tr || !lastResult) return;
  const wnVal = Number(tr.dataset.wn);
  if (!Number.isFinite(wnVal)) return;

  selectedPeakWn = wnVal;
  if (currentView === "snv" || currentView === "second_derivative") {
    currentView = "als";
    document.querySelectorAll(".toggle-btn[data-view]").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === "als");
    });
  }
  updateZoomButtonStates(".zoom-group [data-zoom]", "zoom", "");
  highlightActivePeakRow();
  renderSpectrumPlot(lastResult);
  document.getElementById("spectrum-plot")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
});

/* ------------------ Structured AI Report ------------------ */
function parseAiSections(mdText) {
  const lines = String(mdText || "").split(/\r?\n/);
  const sections = [];
  let currentTitle = null;
  let currentLines = [];

  for (const line of lines) {
    const trimmed = line.trim();
    const headingMatch = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (headingMatch) {
      if (currentTitle !== null || currentLines.join("").trim()) {
        sections.push({ title: currentTitle || "Özet Değerlendirme", body: currentLines.join("\n").trim() });
      }
      currentTitle = headingMatch[1].trim();
      currentLines = [];
    } else {
      currentLines.push(line);
    }
  }
  if (currentTitle !== null || currentLines.join("").trim()) {
    sections.push({ title: currentTitle || "Değerlendirme", body: currentLines.join("\n").trim() });
  }
  return sections;
}

function extractThesisSummaryText(aiText) {
  const secs = parseAiSections(aiText);
  const sec4 = secs.find(
    (s) =>
      /^4\./.test(s.title) ||
      s.title.toLowerCase().includes("deney raporu") ||
      s.title.toLowerCase().includes("tez") ||
      s.title.toLowerCase().includes("hazır özet")
  );
  if (sec4 && sec4.body) return sec4.body.replace(/\*\*/g, "").trim();
  return secs.length > 0 ? secs[secs.length - 1].body.replace(/\*\*/g, "").trim() : "";
}

function renderAiSection(ai, aiDiv, aiBadge, defaultMsg, copyBtn, copyThesisBtnEl) {
  if (copyBtn) copyBtn.classList.add("hidden");
  if (copyThesisBtnEl) copyThesisBtnEl.classList.add("hidden");

  if (ai && ai.status === "ok" && ai.text) {
    aiBadge.textContent = "Rapor Hazır";
    const sections = parseAiSections(ai.text);
    if (sections.length >= 2) {
      aiDiv.innerHTML = sections
        .map((sec, idx) => {
          const numMatch = sec.title.match(/^(\d+)\.\s*(.+)$/);
          const badgeNum = numMatch ? numMatch[1] : String(idx + 1);
          const cleanTitle = numMatch ? numMatch[2] : sec.title;
          return `
            <div class="ai-section-card">
              <div class="ai-section-header">
                <span class="ai-sec-badge">${escapeHtml(badgeNum)}</span>
                <span>${escapeHtml(cleanTitle)}</span>
              </div>
              <div>${renderSafeMarkdown(sec.body)}</div>
            </div>
          `;
        })
        .join("");
    } else {
      aiDiv.innerHTML = renderSafeMarkdown(ai.text);
    }

    if (copyBtn) {
      copyBtn.classList.remove("hidden");
      copyBtn.onclick = () => copyTextWithFeedback(copyBtn, ai.text, "Raporu Kopyala");
    }
    const thesisTxt = extractThesisSummaryText(ai.text);
    if (copyThesisBtnEl && thesisTxt) {
      copyThesisBtnEl.classList.remove("hidden");
      copyThesisBtnEl.onclick = () =>
        copyTextWithFeedback(copyThesisBtnEl, thesisTxt, copyThesisBtnEl.dataset.defaultLabel || "Tez Özetini Kopyala");
    }
    return;
  }

  const status = ai?.status || "missing_api_key";
  if (status === "timeout") {
    aiBadge.textContent = "Zaman Aşımı";
    aiDiv.innerHTML = `<div class="alert alert-warning">Yapay zeka yorumu zaman aşımına uğradı; sayısal sonuçlar eksiksiz sunuldu.</div>`;
  } else if (status === "api_error" || status === "error") {
    aiBadge.textContent = "Geçici Hata";
    aiDiv.innerHTML = `<div class="alert alert-error">Yapay zeka raporu şu anda üretilemedi; sayısal sonuçlar korundu.</div>`;
  } else if (status === "disabled_by_user") {
    aiBadge.textContent = "Kapalı";
    aiDiv.innerHTML = `<div class="alert alert-info">${escapeHtml(ai?.note || defaultMsg)}</div>`;
  } else {
    aiBadge.textContent = "Hazır Değil";
    aiDiv.innerHTML = `<div class="alert alert-info">Yapay zeka yorum servisi şu anda devre dışı; sayısal analiz bulguları eksiksiz hesaplandı.</div>`;
  }
}

function renderResults(data) {
  resultsSection.classList.remove("hidden");
  renderKpiBar(data);

  const info = data.file_info;
  const maxWn = Math.round(info.native_range_cm1[1]);
  const minWn = Math.round(info.native_range_cm1[0]);
  const sheetPart = info.sheet_name ? ` • Sekme: ${info.sheet_name}` : "";
  document.getElementById("spectrum-card-title").textContent = `2. İnteraktif FTIR Spektrumu (${maxWn} → ${minWn} cm⁻¹)`;
  document.getElementById("file-meta-summary").textContent =
    `${info.filename} • ${info.n_native_points} nokta (${info.native_range_cm1[0]}–${info.native_range_cm1[1]} cm⁻¹)${sheetPart} • ` +
    `Algılanan Y: ${info.y_unit_detected}${info.converted_to_absorbance ? " → Absorbansa çevrildi" : ""}`;

  const repairBanner = document.getElementById("repair-note-banner");
  if (repairBanner) {
    if (info.repair_note) {
      repairBanner.innerHTML = `<strong>Otomatik Veri Onarımı:</strong> ${escapeHtml(info.repair_note)}` + (info.sheet_name ? ` (Sekme: <code>${escapeHtml(info.sheet_name)}</code>)` : "");
      repairBanner.classList.remove("hidden");
    } else {
      repairBanner.classList.add("hidden");
    }
  }

  const snrBanner = document.getElementById("snr-warning-banner");
  if (snrBanner) {
    if (data.diagnostics?.snr_warning) {
      snrBanner.textContent = data.diagnostics.snr_warning;
      snrBanner.classList.remove("hidden");
    } else {
      snrBanner.classList.add("hidden");
    }
  }

  const covBanner = document.getElementById("coverage-warning-banner");
  if (info.coverage_warning) {
    covBanner.textContent = info.coverage_warning;
    covBanner.classList.remove("hidden");
  } else {
    covBanner.classList.add("hidden");
  }

  ftirSingleOfflineSession = false;
  const sStudio = getFtirSingleStudio();
  if (sStudio) {
    const sp = data.spectrum;
    sStudio.setSeries(
      [
        {
          filename: info.filename,
          dataByView: {
            als: { x: sp.wavenumbers_cm1, y: sp.als_corrected },
            raw: { x: sp.wavenumbers_cm1, y: sp.raw_absorbance },
            transmittance: { x: sp.wavenumbers_cm1, y: sp.raw_transmittance_pct || sp.raw_absorbance },
            snv: { x: sp.grid_wavenumbers_cm1 || sp.wavenumbers_cm1, y: sp.als_snv },
            second_derivative: { x: sp.wavenumbers_cm1, y: sp.second_derivative || sp.als_corrected },
          },
        },
      ],
      false
    );
  }
  renderSpectrumPlot(data);

  const conflictBanner = document.getElementById("class-conflict-banner");
  if (data.class_conflict && data.class_conflict.has_conflict) {
    conflictBanner.innerHTML = `<strong>Bant Çakışması / Sınıf Uyarısı:</strong> ${escapeHtml(localizeClassMentions(data.class_conflict.warning))}`;
    conflictBanner.classList.remove("hidden");
  } else {
    conflictBanner.classList.add("hidden");
  }

  const sup = data.predictions.superclass;
  const inorg = data.predictions.inorganic_5class;
  const isInorgPrimary = sup.predicted === "Inorganic";
  const inorgHtml = `
    <div class="pred-block" style="margin-bottom:0">
      <div class="pred-title">İnorganik Alt Sınıf Analizi (5 Sınıf)</div>
      <div class="pred-main">${escapeHtml(translateChemClass(inorg.predicted))}</div>
      ${inorg.note ? `<div class="alert alert-info" style="margin-bottom:10px">${escapeHtml(localizeClassMentions(inorg.note))}</div>` : ""}
      ${renderProbBars(inorg.probabilities)}
    </div>
  `;

  document.getElementById("ml-prediction-content").innerHTML = `
    <div class="pred-block">
      <div class="pred-title">Ana Malzeme Alanı (4 Üst Kategori)</div>
      <div class="pred-main">${escapeHtml(translateChemClass(sup.predicted))}</div>
      ${renderProbBars(sup.probabilities)}
    </div>
    ${isInorgPrimary ? inorgHtml : `<details class="secondary-details"><summary>İnorganik Alt Sınıf Detayı (İkincil Bilgi)</summary>${inorgHtml}</details>`}
  `;

  document.getElementById("ood-content").innerHTML = renderConfidenceGauge(data.ood);

  renderMatchesTable(data);
  window.LabI18n?.applyToDom?.(resultsSection);

  if (peaksFilterInput) peaksFilterInput.value = "";
  renderPeaksTable(data.peaks);

  if (copyThesisBtn) copyThesisBtn.dataset.defaultLabel = "Tez Özetini Kopyala";
  renderAiSection(
    data.ai_interpretation,
    document.getElementById("ai-content"),
    document.getElementById("ai-model-badge"),
    "Yapay zeka yorumu kapatıldı; yalnızca sayısal analiz gösteriliyor.",
    copyAiBtn,
    copyThesisBtn
  );

  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderMatchesTable(data) {
  const matchBody = document.querySelector("#matches-table tbody");
  if (!matchBody || !data) return;
  const searchMode = data.preprocessing?.search_mode || "hybrid";
  const customMatches = window.LabCustomLibrary?.findMatches?.(data, searchMode, 3) || [];
  const serverMatches = Array.isArray(data.top_matches) ? data.top_matches : [];
  const combined = [...serverMatches, ...customMatches]
    .sort((a, b) => Number(b.similarity || 0) - Number(a.similarity || 0))
    .slice(0, 5);

  matchBody.innerHTML = combined
    .map((m, idx) => {
      const simPct = (Number(m.similarity || 0) * 100).toFixed(1);
      const alsPart = m.similarity_als_snv !== undefined ? `ALS+SNV: %${(Number(m.similarity_als_snv) * 100).toFixed(1)}` : "";
      const d1Part = m.similarity_deriv1 !== undefined ? `1. Türev: %${(Number(m.similarity_deriv1) * 100).toFixed(1)}` : "";
      const breakdownTitle = [alsPart, d1Part].filter(Boolean).join(" • ");
      const sourceCls = m.is_custom_library ? "source-pill source-pill-custom" : "source-pill";
      const mirrorBtn = m.is_custom_library
        ? `<button type="button" class="chip-btn mirror-trigger-btn" data-custom-id="${escapeHtml(m.custom_record_id)}">Grafikte Kıyasla</button>`
        : `<button type="button" class="chip-btn mirror-trigger-btn" data-ref-index="${m.ref_index}">Grafikte Kıyasla</button>`;
      return `
        <tr>
          <td class="mono"><strong>${idx + 1}</strong></td>
          <td title="${escapeHtml(breakdownTitle)}">
            <div class="sim-cell">
              <div class="sim-bar-bg"><div class="sim-bar-fill" style="width:${Math.min(100, Number(simPct))}%"></div></div>
              <span class="mono"><strong>%${simPct}</strong></span>
            </div>
          </td>
          <td><strong>${escapeHtml(m.label)}</strong></td>
          <td><span class="class-pill">${escapeHtml(translateChemClass(m.chem_class))}</span></td>
          <td><span class="${sourceCls}">${escapeHtml(m.source)}</span></td>
          <td>${escapeHtml(m.technique || "-")}</td>
          <td>${formatFormulaHtml(m.chemical_info || "-")}</td>
          <td class="no-print">${mirrorBtn}</td>
        </tr>
      `;
    })
    .join("");
}

document.querySelector("#matches-table tbody")?.addEventListener("click", (e) => {
  const customBtn = e.target.closest(".mirror-trigger-btn[data-custom-id]");
  if (customBtn) {
    openMirrorForCustomRecord(customBtn.dataset.customId);
    return;
  }
  const btn = e.target.closest(".mirror-trigger-btn[data-ref-index]");
  if (!btn) return;
  openMirrorForMatch(Number(btn.dataset.refIndex));
});

/* ------------------ Multi-Spectrum FTIR Compare ------------------ */
async function populateCompareSheets(files) {
  if (!compareSheetsWrap) return;
  compareSheetSelections = {};
  compareSheetsWrap.innerHTML = "";
  compareSheetsWrap.classList.add("hidden");

  const results = await Promise.all(
    files.map(async (f, idx) => ({ idx, name: f.name, sheets: await inspectExcelSheets(f) }))
  );
  const multi = results.filter((r) => r.sheets.length >= 2);
  if (multi.length === 0) return;

  compareSheetsWrap.innerHTML = multi
    .map((r) => {
      compareSheetSelections[r.idx] = r.sheets[0];
      const opts = r.sheets.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join("");
      return `
        <div class="compare-sheet-row">
          <span><strong>#${r.idx + 1} ${escapeHtml(r.name)}</strong> Excel Sayfası:</span>
          <select class="compare-sheet-sel" data-file-idx="${r.idx}">${opts}</select>
        </div>
      `;
    })
    .join("");
  compareSheetsWrap.classList.remove("hidden");
}

compareSheetsWrap?.addEventListener("change", (e) => {
  const sel = e.target.closest(".compare-sheet-sel");
  if (!sel) return;
  compareSheetSelections[Number(sel.dataset.fileIdx)] = sel.value;
});

function setCompareFiles(fileList) {
  document.getElementById("ftir-redirect-notice")?.classList.add("hidden");
  compareFiles = mergeUniqueFilesSorted([], fileList, MAX_BATCH_FILES).files;
  compareErrorBanner.classList.add("hidden");
  window.LabWorkbench?.clearSubtractCache?.();
  if (subtractControlsBar) subtractControlsBar.classList.add("hidden");

  if (compareFiles.length === 0) {
    renderQueueChips(compareFileChips, [], null);
    compareSheetsWrap?.classList.add("hidden");
    if (compareSheetsWrap) compareSheetsWrap.innerHTML = "";
    compareSelectedLabel.textContent = "Henüz dosya seçilmedi (2 ila 50 dosya seçin • en fazla 30 MB toplam).";
    compareBtn.disabled = true;
    compareClearBtn?.classList.add("hidden");
    return;
  }
  compareClearBtn?.classList.remove("hidden");

  renderQueueChips(compareFileChips, compareFiles, (removeIdx) => {
    const next = compareFiles.filter((_, idx) => idx !== removeIdx);
    setCompareFiles(next);
  });
  populateCompareSheets(compareFiles);

  const totalKb = compareFiles.reduce((acc, f) => acc + f.size, 0) / 1024;
  if (compareFiles.length < 2) {
    compareSelectedLabel.textContent = `Karşılaştırma için en az 2 dosya seçilmelidir (şu an 1 seçili • ${totalKb.toFixed(1)} KB).`;
    compareBtn.disabled = true;
  } else {
    compareSelectedLabel.textContent =
      `${compareFiles.length} dosya seçildi (${totalKb.toFixed(1)} KB toplam • doğal sıra • hedef: ${compareFiles[compareFiles.length - 1].name}).`;
    compareBtn.disabled = false;
  }
}

function addCompareFiles(fileList) {
  const merged = mergeUniqueFilesSorted(compareFiles, fileList, MAX_BATCH_FILES);
  setCompareFiles(merged.files);
  const valErr = validateUploadSelection(merged.files, MAX_BATCH_FILES);
  if (valErr) {
    compareErrorBanner.textContent = valErr;
    compareErrorBanner.classList.remove("hidden");
  }
}

compareDropZone.addEventListener("click", () => compareFileInput.click());
compareDropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    compareFileInput.click();
  }
});
compareAddBtn?.addEventListener("click", () => compareFileInput.click());
compareFileInput.addEventListener("change", () => {
  if (compareFileInput.files && compareFileInput.files.length > 0) {
    addCompareFiles(compareFileInput.files);
    compareFileInput.value = "";
  }
});
compareDropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  compareDropZone.classList.add("drag-over");
});
compareDropZone.addEventListener("dragleave", () => compareDropZone.classList.remove("drag-over"));
compareDropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  compareDropZone.classList.remove("drag-over");
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) addCompareFiles(e.dataTransfer.files);
});

compareClearBtn.addEventListener("click", () => {
  if (compareFileInput) compareFileInput.value = "";
  setCompareFiles([]);
});

document.querySelectorAll(".compare-toggle-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".compare-toggle-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentCompareView = btn.dataset.cview;
    if (lastCompareResult) renderComparePlot(lastCompareResult);
  });
});

document.querySelectorAll(".compare-layout-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".compare-layout-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentCompareLayout = btn.dataset.clayout;
    if (lastCompareResult) renderComparePlot(lastCompareResult);
  });
});

document.querySelectorAll(".compare-zoom-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentCompareZoom = btn.dataset.czoom;
    updateZoomButtonStates(".compare-zoom-btn", "czoom", currentCompareZoom);
    if (lastCompareResult) renderComparePlot(lastCompareResult);
  });
});

compareIrRegionsBtn?.addEventListener("click", () => {
  showIrRegionsCompare = !showIrRegionsCompare;
  compareIrRegionsBtn.setAttribute("aria-pressed", showIrRegionsCompare ? "true" : "false");
  compareIrRegionsBtn.classList.toggle("active", showIrRegionsCompare);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
});
compareInvertYBtn?.addEventListener("click", () => {
  compareInvertY = !compareInvertY;
  compareInvertYBtn.setAttribute("aria-pressed", compareInvertY ? "true" : "false");
  compareInvertYBtn.classList.toggle("active", compareInvertY);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
});
compareGridBtn?.addEventListener("click", () => {
  compareShowGrid = !compareShowGrid;
  compareGridBtn.setAttribute("aria-pressed", compareShowGrid ? "true" : "false");
  compareGridBtn.classList.toggle("active", compareShowGrid);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
});
comparePubBtn?.addEventListener("click", () => {
  comparePubMode = !comparePubMode;
  comparePubBtn.setAttribute("aria-pressed", comparePubMode ? "true" : "false");
  comparePubBtn.classList.toggle("active", comparePubMode);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
});
comparePlotPngBtn?.addEventListener("click", () => window.LabPlot?.downloadImage("compare-plot", "png", "ftir_coklu_karsilastirma"));
comparePlotSvgBtn?.addEventListener("click", () => window.LabPlot?.downloadImage("compare-plot", "svg", "ftir_coklu_vektorel"));

async function runComparison(preserveStyles = false) {
  if (compareFiles.length < 2 || compareFiles.length > MAX_BATCH_FILES) return;

  compareErrorBanner.classList.add("hidden");
  const stepperTimers = startStepper(compareLoadingBanner);
  compareBtn.disabled = true;
  window.LabWorkbench?.clearSubtractCache?.();
  if (subtractKSlider) subtractKSlider.value = "1.00";
  if (subtractKVal) subtractKVal.textContent = "k = 1.00";

  const formData = new FormData();
  const sheetArr = compareFiles.map((_, idx) => compareSheetSelections[idx] || null);
  compareFiles.forEach((file) => formData.append("files", file));
  if (sheetArr.some(Boolean)) formData.append("sheet_names", JSON.stringify(sheetArr));
  formData.append("sample_note", compareSampleNoteInput.value || "");
  formData.append("audience_mode", compareAudienceSelect.value || "student");
  formData.append("use_ai", compareUseAiCheckbox.checked ? "true" : "false");
  formData.append("lang", _langCode());

  try {
    const resp = await fetchWithTimeout(
      `${API_BASE_URL}/compare`,
      { method: "POST", body: formData },
      FETCH_TIMEOUT_MS,
      { onRetry: (msg) => setStepperRetryMessage(compareLoadingBanner, msg) }
    );
    const payload = await resp.json();
    if (!resp.ok) throw new Error(payload.detail || `Karşılaştırma tamamlanamadı (Kod: ${resp.status})`);
    markSystemReady();
    lastCompareResult = payload;
    currentCompareZoom = "full";
    updateZoomButtonStates(".compare-zoom-btn", "czoom", "full");
    chatHistoryByKey.ftir_compare = [];
    const cStudio = getFtirCompareStudio();
    if (cStudio) {
      const wn = payload.wavenumbers_cm1;
      cStudio.setSeries(
        payload.spectra.map((s) => ({
          filename: s.filename,
          dataByView: {
            als_corrected: { x: wn, y: s.als_corrected },
            raw_absorbance: { x: wn, y: s.raw_absorbance },
            raw_transmittance_pct: { x: wn, y: s.raw_transmittance_pct || s.raw_absorbance },
            als_l2: { x: wn, y: s.als_l2 },
          },
        })),
        Boolean(preserveStyles)
      );
    }
    renderCompareResults(payload);
    refreshChatVisibility();
  } catch (err) {
    compareErrorBanner.textContent = err.message || "Çoklu karşılaştırma sırasında beklenmeyen bir hata oluştu.";
    compareErrorBanner.classList.remove("hidden");
  } finally {
    stopStepper(compareLoadingBanner, stepperTimers);
    compareBtn.disabled = false;
  }
}

compareBtn.addEventListener("click", () => runComparison(false));

let subtractFetchInFlight = false;
if (subtractKSlider) {
  subtractKSlider.addEventListener("input", async () => {
    const kVal = Number(subtractKSlider.value || 1);
    if (subtractKVal) subtractKVal.textContent = `k = ${kVal.toFixed(2)}`;
    if (!window.LabWorkbench) return;
    if (window.LabWorkbench.getSubtractCache?.()) {
      window.LabWorkbench.renderLocalScaledSubtract(kVal);
    } else if (!subtractFetchInFlight && compareFiles.length >= 2) {
      subtractFetchInFlight = true;
      try {
        await window.LabWorkbench.fetchSubtractFromServer(compareFiles, compareSheetSelections, kVal, false);
        const latestK = Number(subtractKSlider.value || kVal);
        window.LabWorkbench.renderLocalScaledSubtract(latestK);
      } catch (err) {
        compareErrorBanner.textContent = err.message || "Spektrum çıkarma başarısız oldu.";
        compareErrorBanner.classList.remove("hidden");
      } finally {
        subtractFetchInFlight = false;
      }
    }
  });
}

if (subtractAutoBtn) {
  subtractAutoBtn.addEventListener("click", async () => {
    if (!window.LabWorkbench || compareFiles.length < 2) return;
    subtractAutoBtn.disabled = true;
    compareErrorBanner.classList.add("hidden");
    try {
      const kVal = Number(subtractKSlider?.value || 1);
      const res = await window.LabWorkbench.fetchSubtractFromServer(compareFiles, compareSheetSelections, kVal, true);
      if (res) {
        if (subtractKSlider) subtractKSlider.value = Number(res.factor_k).toFixed(2);
        if (subtractKVal) subtractKVal.textContent = `k = ${Number(res.factor_k).toFixed(2)}`;
        window.LabWorkbench.renderLocalScaledSubtract(res.factor_k);
      }
    } catch (err) {
      compareErrorBanner.textContent = err.message || "Otomatik k optimizasyonu başarısız oldu.";
      compareErrorBanner.classList.remove("hidden");
    } finally {
      subtractAutoBtn.disabled = false;
    }
  });
}

function renderComparePlot(data) {
  if (!window.LabPlot) return;
  const cStudio = getFtirCompareStudio();
  if (subtractControlsBar) {
    subtractControlsBar.classList.toggle("hidden", !(currentCompareLayout === "difference" && compareFiles.length >= 2));
  }
  if (currentCompareLayout === "difference" && window.LabWorkbench?.getSubtractCache?.()) {
    window.LabWorkbench.renderLocalScaledSubtract(Number(subtractKSlider?.value || 1));
    return;
  }

  let yTitle = "ALS Düzeltilmiş Absorbans";
  if (currentCompareView === "raw_absorbance") yTitle = "Ham Absorbans";
  if (currentCompareView === "raw_transmittance_pct") yTitle = "Ham Geçirgenlik (%T)";
  if (currentCompareView === "als_l2") yTitle = "ALS + L2 Normalize Şiddet";

  const pal = window.LabPlot.getPalette(comparePubMode);
  const wn = data?.wavenumbers_cm1 || cStudio?.getSeries()?.[0]?.dataByView?.[currentCompareView]?.x || [];
  if (!wn.length) return;

  const { shapes, annotations } = buildIrRegionDecorations(wn, showIrRegionsCompare, pal);
  const minWn = Math.min(...wn);
  const maxWn = Math.max(...wn);
  let xRange = null;
  if (currentCompareZoom === "functional") xRange = [Math.min(4000, maxWn), 1500];
  if (currentCompareZoom === "fingerprint") xRange = [1500, minWn];

  if (currentCompareLayout !== "difference" && cStudio && cStudio.getSeries().length) {
    const stStyle = cStudio.getStyle();
    stStyle.stacked = currentCompareLayout === "stacked";
    cStudio.syncInputsFromStyle();
    const built = cStudio.buildPlotlyTracesAndLayoutOpts(currentCompareView, {
      defaultXTitle: "Dalga Sayısı (cm⁻¹)",
      defaultYTitle: yTitle,
      xRange,
      invertY: compareInvertY || Boolean(stStyle.invertY),
      showGrid: compareShowGrid,
      pubMode: comparePubMode,
      topMargin: showIrRegionsCompare ? 40 : 28,
      shapes,
      annotations,
    });
    window.LabPlot.render("compare-plot", built.traces, built.layoutOpts);
    if (compareCoordBadge) compareCoordBadge.textContent = "X: — cm⁻¹  |  Y: —";
    window.LabPlot.attachCoordReadout("compare-plot", compareCoordBadge, "cm⁻¹");
    return;
  }

  let traces = [];
  if (currentCompareLayout === "difference" && data?.spectra?.length >= 2) {
    const s1 = data.spectra[0];
    const s2 = data.spectra[1];
    const arr1 = s1[currentCompareView] || s1.als_corrected;
    const arr2 = s2[currentCompareView] || s2.als_corrected;
    const diff = arr2.map((v, i) => Number(v) - Number(arr1[i] || 0));
    const diffPos = diff.map((v) => (v > 0 ? v : 0));
    const diffNeg = diff.map((v) => (v < 0 ? v : 0));
    yTitle = `Fark (${s2.filename} − ${s1.filename})`;
    traces = [
      {
        x: wn,
        y: diffPos,
        type: "scatter",
        mode: "lines",
        name: "Artan / Yeni Bantlar (+)",
        fill: "tozeroy",
        fillcolor: "rgba(16, 185, 129, 0.22)",
        line: { color: "#0d9488", width: 1.9 },
      },
      {
        x: wn,
        y: diffNeg,
        type: "scatter",
        mode: "lines",
        name: "Azalan / Kaybolan Bantlar (−)",
        fill: "tozeroy",
        fillcolor: "rgba(239, 68, 68, 0.20)",
        line: { color: "#dc2626", width: 1.9 },
      },
    ];
  }

  window.LabPlot.render("compare-plot", traces, {
    xTitle: "Dalga Sayısı (cm⁻¹)",
    yTitle,
    reverseX: true,
    xRange,
    invertY: compareInvertY,
    showGrid: compareShowGrid,
    pubMode: comparePubMode,
    topMargin: showIrRegionsCompare ? 40 : 28,
    shapes,
    annotations,
  });

  if (compareCoordBadge) compareCoordBadge.textContent = "X: — cm⁻¹  |  Y: —";
  window.LabPlot.attachCoordReadout("compare-plot", compareCoordBadge, "cm⁻¹");
}

function renderCompareResults(data) {
  compareResultsSection.classList.remove("hidden");
  document.getElementById("compare-meta-summary").textContent =
    `${data.spectra.length} spektrum • Ortak dalga sayısı aralığı: ${data.shared_range_cm1[0]}–${data.shared_range_cm1[1]} cm⁻¹ • Hedef numune: ${data.target_sample}`;

  const compRepairBanner = document.getElementById("compare-repair-banner");
  if (compRepairBanner) {
    const repairNotes = data.spectra
      .filter((s) => s.repair_note)
      .map((s) => `${s.filename}${s.sheet_name ? ` (${s.sheet_name})` : ""}: ${s.repair_note}`);
    if (repairNotes.length > 0) {
      compRepairBanner.innerHTML = `<strong>Otomatik Veri Onarımı:</strong> ${escapeHtml(repairNotes.join(" | "))}`;
      compRepairBanner.classList.remove("hidden");
    } else {
      compRepairBanner.classList.add("hidden");
    }
  }

  renderComparePlot(data);

  const matrixWrap = document.getElementById("compare-matrix-wrap");
  const headerCols = data.spectra.map((s, i) => `<th>#${i + 1} ${escapeHtml(s.filename)}</th>`).join("");
  const rowsHtml = data.cosine_similarity_matrix
    .map((row, i) => {
      const cells = row
        .map((val, j) => `<td class="mono">${i === j ? "<strong>%100.0</strong>" : `%${(val * 100).toFixed(1)}`}</td>`)
        .join("");
      return `<tr><th>#${i + 1} ${escapeHtml(data.spectra[i].filename)}</th>${cells}</tr>`;
    })
    .join("");
  matrixWrap.innerHTML = `<table><thead><tr><th>Numune</th>${headerCols}</tr></thead><tbody>${rowsHtml}</tbody></table>`;

  const summaryDiv = document.getElementById("compare-samples-summary");
  summaryDiv.innerHTML = data.spectra
    .map((s, idx) => {
      const ml = s.ml_summary;
      const topSim = ml.top_match ? Number(ml.top_match.similarity) : 0;
      const topSimPct = (topSim * 100).toFixed(1);
      const isLow = ml.top_match ? topSim < 0.7 : true;
      const supTr = translateChemClass(ml.superclass);
      const classSummary = ml.superclass === "Inorganic" ? `${supTr} / ${translateChemClass(ml.inorganic_5class)}` : supTr;
      const topMatch = ml.top_match ? `${ml.top_match.label} (%${topSimPct})` : "-";
      const topClass = ml.top_match?.chem_class || "";
      const hasConflict = ml.superclass === "Inorganic" && topClass && topClass !== "Organic_or_Paint" && ml.inorganic_5class !== topClass;
      const conflictTxt = hasConflict ? ` • <em>Sınıf Farkı: ${escapeHtml(translateChemClass(ml.inorganic_5class))} / ${escapeHtml(translateChemClass(topClass))}</em>` : "";
      return `
        <div class="compare-sample-pill">
          <strong>#${idx + 1} ${escapeHtml(s.filename)}</strong> &bull;
          Tahmin: ${escapeHtml(classSummary)} &bull;
          En Yakın Referans: ${escapeHtml(topMatch)} &bull;
          Uyum: ${isLow ? "Düşük Benzerlik" : "Güçlü Eşleşme"}${conflictTxt}
        </div>
      `;
    })
    .join("");

  const shiftsDiv = document.getElementById("compare-shifts-content");
  const summary = data.peak_comparison_summary;
  const shiftsRows = summary.matched_shifts.length
    ? summary.matched_shifts
        .map((m) => {
          const sign = m.delta_cm1 > 0 ? "+" : "";
          const cls = m.delta_cm1 > 0 ? "delta-pos" : m.delta_cm1 < 0 ? "delta-neg" : "";
          return `<tr><td class="mono"><strong>${m.peak_target_cm1}</strong></td><td>${escapeHtml(m.ref_sample)}</td><td class="mono">${m.peak_ref_cm1}</td><td class="mono ${cls}">${sign}${m.delta_cm1.toFixed(1)}</td></tr>`;
        })
        .join("")
    : `<tr><td colspan="4">Belirgin eşleşen pik kayması bulunamadı.</td></tr>`;

  const disappearedItems = summary.disappeared_peaks.length
    ? summary.disappeared_peaks.map((d) => `<li><strong class="mono">${d.wavenumber_cm1} cm⁻¹</strong> (${escapeHtml(d.source_sample)}, ${escapeHtml(d.strength || "-")})</li>`).join("")
    : "<li>Yok</li>";

  const newItems = summary.new_peaks.length
    ? summary.new_peaks.map((n) => `<li><strong class="mono">${n.wavenumber_cm1} cm⁻¹</strong> (ALS: ${Number(n.intensity_als).toFixed(3)}, ${escapeHtml(n.strength || "-")})</li>`).join("")
    : "<li>Yok</li>";

  shiftsDiv.innerHTML = `
    <p class="meta-line">Referans numuneler ile hedef numune (<strong>${escapeHtml(data.target_sample)}</strong>) arasındaki Δν̃ farkları (±25 cm⁻¹ penceresi):</p>
    <div class="table-wrap peaks-scroll">
      <table><thead><tr><th>Hedef Pik (cm⁻¹)</th><th>Referans</th><th>Ref. Pik (cm⁻¹)</th><th>Δν̃ (cm⁻¹)</th></tr></thead><tbody>${shiftsRows}</tbody></table>
    </div>
    <div class="diff-grid">
      <div class="diff-box"><h4>Hedefte Kaybolan Referans Pikleri</h4><ul>${disappearedItems}</ul></div>
      <div class="diff-box"><h4>Hedefte Yeni Oluşan / Baskın Pikler</h4><ul>${newItems}</ul></div>
    </div>
  `;

  if (copyCompareThesisBtn) copyCompareThesisBtn.dataset.defaultLabel = "Özeti Kopyala";
  renderAiSection(
    data.ai_interpretation,
    document.getElementById("compare-ai-content"),
    document.getElementById("compare-ai-badge"),
    "Karşılaştırma yapay zeka yorumu kapatıldı.",
    copyCompareAiBtn,
    copyCompareThesisBtn
  );

  compareResultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ------------------ 5-Module Contextual AI Chat ------------------ */
function getActiveChatKey() {
  if (activeModule === "ftir") {
    if (activeTab === "compare") return "ftir_compare";
    if (activeTab === "batch") return "ftir_batch";
    return "ftir_single";
  }
  return activeModule;
}

function getActiveAnalysisPayload() {
  if (activeModule === "ftir") {
    if (activeTab === "compare") return lastCompareResult;
    if (activeTab === "batch") return lastBatchResult;
    return lastResult;
  }
  return moduleResults[activeModule];
}

function buildCompactChatContext() {
  if (activeModule === "ftir") {
    if (activeTab === "batch" && lastBatchResult) {
      return {
        mode: "batch_pca",
        sample_note: lastBatchResult.sample_note || "",
        n_samples: lastBatchResult.n_samples,
        explained_variance_pct: lastBatchResult.explained_variance_pct,
        n_outliers: lastBatchResult.n_outliers,
        samples: lastBatchResult.samples,
      };
    }
    if (activeTab === "compare" && lastCompareResult) {
      const c = lastCompareResult;
      return {
        mode: "compare",
        sample_note: c.sample_note || "",
        shared_range_cm1: c.shared_range_cm1,
        target_sample: c.target_sample,
        cosine_similarity_matrix: c.cosine_similarity_matrix,
        peak_comparison_summary: c.peak_comparison_summary,
        samples: c.spectra.map((s) => ({
          filename: s.filename,
          peaks: s.peaks,
          ml_summary: s.ml_summary,
        })),
      };
    }
    if (activeTab === "single" && lastResult) {
      const r = lastResult;
      return {
        mode: "single",
        sample_note: r.sample_note || "",
        file_info: { filename: r.file_info.filename, native_range_cm1: r.file_info.native_range_cm1 },
        predictions: r.predictions,
        class_conflict: r.class_conflict,
        ood: r.ood,
        diagnostics: r.diagnostics || null,
        top_matches: r.top_matches,
        peaks: r.peaks,
        broad_bands: r.broad_bands || [],
      };
    }
    return null;
  }

  const res = moduleResults[activeModule];
  if (!res) return null;
  const copy = { ...res };
  delete copy.spectrum;
  if (Array.isArray(copy.series)) {
    copy.series = copy.series.map((s) => {
      const { spectrum, ...rest } = s;
      return rest;
    });
  }
  return copy;
}

function renderQuickPrompts() {
  if (!quickPromptsContainer) return;
  const list = window.LabI18n?.getQuickPrompts
    ? window.LabI18n.getQuickPrompts(activeModule)
    : QUICK_PROMPTS_BY_MODULE[activeModule] || QUICK_PROMPTS_BY_MODULE.ftir;
  quickPromptsContainer.innerHTML = list
    .map((q) => `<button type="button" class="quick-prompt-btn" data-prompt="${escapeHtml(q)}">${escapeHtml(q)}</button>`)
    .join("");
}

function renderChatMessages() {
  const key = getActiveChatKey();
  const history = chatHistoryByKey[key] || [];
  const isTyping = Boolean(chatPendingByKey[key]);

  if (history.length === 0 && !isTyping) {
    chatMessagesEl.innerHTML = `<div class="chat-empty">Yukarıdaki hazır sorulardan birini seçin veya aktif analiz sonucu hakkında sorunuzu yazın.</div>`;
    return;
  }

  let html = history
    .map((msg, idx) => {
      if (msg.role === "user") return `<div class="chat-bubble chat-bubble-user">${escapeHtml(msg.content)}</div>`;
      return `
        <div class="chat-bubble chat-bubble-assistant">
          <div class="chat-bubble-header">
            <span>Analitik Asistan</span>
            <button type="button" class="chat-copy-btn no-print" data-msg-idx="${idx}">Kopyala</button>
          </div>
          <div>${renderSafeMarkdown(msg.content)}</div>
        </div>
      `;
    })
    .join("");

  if (isTyping) {
    html += `<div class="chat-bubble chat-bubble-assistant"><div class="chat-bubble-header"><span>Analitik Asistan</span></div><div class="typing-dots"><span></span><span></span><span></span></div></div>`;
  }
  chatMessagesEl.innerHTML = html;
  chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
}

chatMessagesEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".chat-copy-btn[data-msg-idx]");
  if (!btn) return;
  const msg = (chatHistoryByKey[getActiveChatKey()] || [])[Number(btn.dataset.msgIdx)];
  if (msg && msg.content) copyTextWithFeedback(btn, msg.content, "Kopyala");
});

quickPromptsContainer?.addEventListener("click", (e) => {
  const btn = e.target.closest(".quick-prompt-btn[data-prompt]");
  if (btn?.dataset.prompt) sendChatMessage(btn.dataset.prompt);
});

function refreshChatVisibility() {
  const activeRes = getActiveAnalysisPayload();
  if (!activeRes) {
    chatCard.classList.add("hidden");
    return;
  }
  chatCard.classList.remove("hidden");
  chatErrorBanner.classList.add("hidden");
  renderQuickPrompts();

  if (activeModule === "ftir" && activeTab === "compare") {
    chatContextBadge.textContent = `Bağlam: FTIR Karşılaştırma (${activeRes.spectra.map((s) => s.filename).join(" vs ")})`;
  } else if (activeModule === "ftir" && activeTab === "batch") {
    chatContextBadge.textContent = `Bağlam: Toplu PCA (${activeRes.n_samples} numune)`;
  } else if (activeModule === "ftir") {
    chatContextBadge.textContent = `Bağlam: FTIR — ${activeRes.file_info.filename} (${activeRes.peaks.length} pik)`;
  } else {
    const labelPart = activeRes.file_info?.filename || `${activeRes.n_series || activeRes.series?.length || 0} Seri`;
    chatContextBadge.textContent = `Bağlam: ${activeModule.toUpperCase()} — ${labelPart}`;
  }
  renderChatMessages();
  window.LabI18n?.applyToDom?.(chatCard);
}

async function sendChatMessage(questionText) {
  const trimmed = (questionText || "").trim();
  const compactContext = buildCompactChatContext();
  if (!trimmed || !compactContext) return;

  chatErrorBanner.classList.add("hidden");
  const key = getActiveChatKey();
  const modForChat = activeModule;
  const history = chatHistoryByKey[key];
  const priorHistory = history.slice();
  history.push({ role: "user", content: trimmed });
  chatPendingByKey[key] = true;
  renderChatMessages();

  chatInput.value = "";
  chatSendBtn.disabled = true;

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        analysis_context: compactContext,
        analysis_type: modForChat,
        audience_mode: audienceSelect.value || "student",
        lang: _langCode(),
        history: priorHistory,
        message: trimmed,
      }),
    });
    const payload = await resp.json();
    if (!resp.ok) throw new Error(payload.detail || `Yanıt alınamadı (Kod: ${resp.status})`);
    markSystemReady();

    if (payload.status === "api_error" || payload.status === "timeout") {
      chatErrorBanner.textContent = "Yapay zeka yanıtı şu anda tamamlanamadı; lütfen kısa bir süre sonra tekrar deneyin.";
      chatErrorBanner.classList.remove("hidden");
    } else {
      history.push({
        role: "assistant",
        content: payload.status === "ok" && payload.reply ? payload.reply : "Yapay zeka sohbet yanıtı şu anda kullanılamıyor.",
      });
    }
  } catch (err) {
    chatErrorBanner.textContent = err.message || "Soru gönderilemedi.";
    chatErrorBanner.classList.remove("hidden");
  } finally {
    chatPendingByKey[key] = false;
    chatSendBtn.disabled = false;
    renderChatMessages();
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendChatMessage(chatInput.value);
});

chatClearBtn.addEventListener("click", () => {
  const key = getActiveChatKey();
  chatHistoryByKey[key] = [];
  chatPendingByKey[key] = false;
  chatErrorBanner.classList.add("hidden");
  renderChatMessages();
  window.LabI18n?.applyToDom?.(chatCard);
});

/* ------------------ Export & Print ------------------ */
function exportPeaksCsv() {
  if (!lastResult || !Array.isArray(lastResult.peaks) || lastResult.peaks.length === 0) return;
  const csvCell = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
  const headers = ["Dalga Sayisi (cm^-1)", "ALS Siddet", "Ham Absorbans", "Ham Gecirgenlik (%T)", "Bagil Guc (%)", "Seviye", "Olasi IR Bolgesi"];
  const rows = lastResult.peaks.map((p) => [p.wavenumber_cm1, p.intensity_als, p.intensity_raw, p.intensity_transmittance_pct ?? "", p.relative_strength_pct, p.strength, p.ir_region || "-"].map(csvCell).join(","));
  const csvContent = "\uFEFF" + [headers.map(csvCell).join(","), ...rows].join("\r\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const baseName = (lastResult.file_info?.filename || "ftir_spektrum").replace(/\.[^/.]+$/, "");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${baseName}_pikler.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(link.href);
}

document.getElementById("export-peaks-csv-btn")?.addEventListener("click", exportPeaksCsv);
document.getElementById("print-report-btn")?.addEventListener("click", () => window.print());
document.getElementById("compare-print-btn")?.addEventListener("click", () => window.print());

window.LabApp = {
  API_BASE_URL,
  MAX_UPLOAD_BYTES,
  MAX_BATCH_FILES,
  MAX_BATCH_TOTAL_BYTES,
  validateUploadSelection,
  fetchWithTimeout,
  mergeUniqueFilesSorted,
  renderQueueChips,
  setStepperRetryMessage,
  escapeHtml,
  translateChemClass,
  renderAiSection,
  startStepper,
  stopStepper,
  inspectExcelSheetsForSelect,
  getSharedAudienceMode: () => audienceSelect?.value || "student",
  getLastFtirResult: () => lastResult,
  getFtirPubMode: () => ftirPubMode,
  getFtirShowGrid: () => ftirShowGrid,
  getComparePubMode: () => comparePubMode,
  getCompareShowGrid: () => compareShowGrid,
  getCompareInvertY: () => compareInvertY,
  getCompareZoom: () => currentCompareZoom,
  setBatchPcaResult: (payload) => {
    lastBatchResult = payload;
    chatHistoryByKey.ftir_batch = [];
    refreshChatVisibility();
  },
  setModuleResult: (modKey, payload) => {
    moduleResults[modKey] = payload;
    chatHistoryByKey[modKey] = [];
    refreshChatVisibility();
  },
  markSystemReady,
};

window.LabCustomLibrary?.setOnLibraryChange?.(() => {
  if (lastResult) renderMatchesTable(lastResult);
});

// 1-Click Universal Sample Data button for FTIR (PET film)
document.getElementById("ftir-try-sample-btn")?.addEventListener("click", async () => {
  try {
    const resp = await fetch("samples/demo_ftir_pet_film.csv");
    if (!resp.ok) throw new Error(_t("Örnek dosya yüklenemedi.", "Failed to load sample file."));
    const blob = await resp.blob();
    const demoFile = new File([blob], "demo_ftir_pet_film.csv", { type: "text/csv" });
    setSelectedFile(demoFile);
    if (sampleNoteInput && !sampleNoteInput.value.trim()) {
      sampleNoteInput.value = _t("Polimer film (PET örnek veri)", "Polymer film (PET demo sample)");
    }
    if (useAiCheckbox) useAiCheckbox.checked = false;
    await runAnalysis();
  } catch (err) {
    if (errorBanner) {
      errorBanner.textContent = err.message || _t("Örnek veri başlatılamadı.", "Could not load sample data.");
      errorBanner.classList.remove("hidden");
    }
  }
});

// React live when user toggles TR | EN
window.LabI18n?.onLangChange?.(() => {
  if (systemIsReady) {
    setStatusReady(cachedRefCount);
  } else {
    _renderWakeupBadgeText();
  }
  updateReferenceMetadataTexts(cachedRefCount);
  renderQuickPrompts();
  if (lastResult) {
    renderSpectrumPlot(lastResult);
    renderMatchesTable(lastResult);
  }
  if (lastCompareResult) renderComparePlot(lastCompareResult);
  if (activeMirrorRef && lastResult) renderCurrentMirrorPlot();
  if (window.LabWorkbench) {
    window.LabWorkbench.redrawSingleTools?.();
    window.LabWorkbench.redrawBatchPca?.();
  }
  if (window.LabAnalytical) window.LabAnalytical.redrawAll();
  window.LabI18n?.applyToDom?.(document.body);
});

checkApiHealth(false);
// Ensure empty-state clear buttons stay hidden until files are queued
compareClearBtn?.classList.add("hidden");
document.getElementById("batch-clear-btn")?.classList.add("hidden");
