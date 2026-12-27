// Canlı arka uç servisi adresi (yalnızca dahili yönlendirme için; kullanıcı arayüzünde gösterilmez).
const PROD_API_URL = "https://ftir-analyzer-api.onrender.com";
const IS_LOCAL_HOST = ["127.0.0.1", "localhost", ""].includes(window.location.hostname);
const API_BASE_URL = IS_LOCAL_HOST
  ? "http://127.0.0.1:8000"
  : PROD_API_URL || "http://127.0.0.1:8000";

const COMPARE_COLORS = ["#0f5298", "#0d9488", "#d97706"];
const FETCH_TIMEOUT_MS = 90000;
const HEALTH_TIMEOUT_MS = 65000;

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

// DOM references
const themeToggleBtn = document.getElementById("theme-toggle-btn");
const themeIconMoon = document.getElementById("theme-icon-moon");
const themeIconSun = document.getElementById("theme-icon-sun");

const tabButtons = document.querySelectorAll(".tab-btn");
const singlePane = document.getElementById("single-pane");
const comparePane = document.getElementById("compare-pane");

const fileInput = document.getElementById("file-input");
const dropZone = document.getElementById("drop-zone");
const dropEmptyState = document.getElementById("drop-empty-state");
const dropFileCard = document.getElementById("drop-file-card");
const selectedFileExt = document.getElementById("selected-file-ext");
const selectedFileName = document.getElementById("selected-file-name");
const selectedFileLabel = document.getElementById("selected-file-label");
const sampleNoteInput = document.getElementById("sample-note");
const audienceSelect = document.getElementById("audience-mode");
const useAiCheckbox = document.getElementById("use-ai-checkbox");
const analyzeBtn = document.getElementById("analyze-btn");
const sampleSonBtn = document.getElementById("sample-son-btn");
const sampleCeznoBtn = document.getElementById("sample-cezno-btn");
const errorBanner = document.getElementById("error-banner");
const loadingBanner = document.getElementById("loading-banner");
const resultsSection = document.getElementById("results-section");
const apiStatusBadge = document.getElementById("api-status-badge");
const apiStatusText = document.getElementById("api-status-text");

const peaksFilterInput = document.getElementById("peaks-filter-input");
const toggleIrRegionsBtn = document.getElementById("toggle-ir-regions-btn");
const downloadPlotPngBtn = document.getElementById("download-plot-png-btn");
const copyAiBtn = document.getElementById("copy-ai-btn");
const copyThesisBtn = document.getElementById("copy-thesis-btn");

const compareFileInput = document.getElementById("compare-file-input");
const compareDropZone = document.getElementById("compare-drop-zone");
const compareSelectedLabel = document.getElementById("compare-selected-label");
const compareFileChips = document.getElementById("compare-file-chips");
const compareSampleNoteInput = document.getElementById("compare-sample-note");
const compareAudienceSelect = document.getElementById("compare-audience-mode");
const compareUseAiCheckbox = document.getElementById("compare-use-ai-checkbox");
const compareBtn = document.getElementById("compare-btn");
const compareDemoBtn = document.getElementById("compare-demo-btn");
const compareClearBtn = document.getElementById("compare-clear-btn");
const compareErrorBanner = document.getElementById("compare-error-banner");
const compareLoadingBanner = document.getElementById("compare-loading-banner");
const compareResultsSection = document.getElementById("compare-results-section");
const compareIrRegionsBtn = document.getElementById("compare-ir-regions-btn");
const comparePlotPngBtn = document.getElementById("compare-plot-png-btn");
const copyCompareAiBtn = document.getElementById("copy-compare-ai-btn");
const copyCompareThesisBtn = document.getElementById("copy-compare-thesis-btn");

const chatCard = document.getElementById("chat-card");
const chatContextBadge = document.getElementById("chat-context-badge");
const chatMessagesEl = document.getElementById("chat-messages");
const chatErrorBanner = document.getElementById("chat-error-banner");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSendBtn = document.getElementById("chat-send-btn");
const chatClearBtn = document.getElementById("chat-clear-btn");

let activeTab = "single";
let selectedFile = null;
let lastResult = null;
let currentView = "als";
let currentZoom = "full";
let showIrRegionsSingle = false;
let selectedPeakWn = null;

let compareFiles = [];
let lastCompareResult = null;
let currentCompareView = "als_corrected";
let currentCompareZoom = "full";
let showIrRegionsCompare = false;

let chatHistoryByTab = { single: [], compare: [] };
let chatPendingByTab = { single: false, compare: false };

let cachedRefCount = null;
let systemIsReady = false;
let healthRetryCount = 0;
let healthRetryTimer = null;

/* ------------------ Utility Helpers ------------------ */
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function translateChemClass(cls) {
  if (!cls) return "-";
  return CLASS_LABELS_TR[cls] || cls;
}

function localizeClassMentions(text) {
  let out = String(text ?? "");
  Object.entries(CLASS_LABELS_TR).forEach(([raw, tr]) => {
    out = out.replace(new RegExp(`'${raw}'`, "g"), `'${tr}'`);
    out = out.replace(new RegExp(`\\b${raw}\\b`, "g"), tr);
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
      const txt = line.replace(/^#{1,4}\s+/, "");
      html += `<h4>${formatInlineMarkdown(txt)}</h4>`;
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
    const prev = originalLabel || btnEl.textContent;
    btnEl.textContent = "Kopyalandı ✓";
    setTimeout(() => {
      btnEl.textContent = prev;
    }, 1800);
  } catch {
    // Fallback textarea copy if clipboard API blocked
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      const prev = originalLabel || btnEl.textContent;
      btnEl.textContent = "Kopyalandı ✓";
      setTimeout(() => {
        btnEl.textContent = prev;
      }, 1800);
    } finally {
      document.body.removeChild(ta);
    }
  }
}

/* ------------------ Theme Management ------------------ */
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
    // ignore storage restriction
  }
  if (lastResult) renderSpectrumPlot(lastResult);
  if (lastCompareResult) renderComparePlot(lastCompareResult);
}

function getPlotlyTheme() {
  const isDark = getActiveTheme() === "dark";
  return {
    paperBg: isDark ? "#11192a" : "#ffffff",
    plotBg: isDark ? "#0f172a" : "#ffffff",
    gridColor: isDark ? "#1e293b" : "#e2e8f0",
    fontColor: isDark ? "#e2e8f0" : "#1e293b",
    lineColor: isDark ? "#38bdf8" : "#0f5298",
    peakColor: isDark ? "#fb7185" : "#dc2626",
    peakTextColor: isDark ? "#fda4af" : "#b91c1c",
    regionLabelColor: isDark ? "#cbd5e1" : "#334155",
  };
}

if (themeToggleBtn) {
  themeToggleBtn.addEventListener("click", () => {
    applyTheme(getActiveTheme() === "dark" ? "light" : "dark");
  });
}

try {
  const savedTheme = localStorage.getItem("ftir_theme");
  if (savedTheme === "dark" || savedTheme === "light") {
    applyTheme(savedTheme);
  }
} catch {
  // ignore
}

/* ------------------ Status Pill & Silent Background Retry ------------------ */
function updateReferenceMetadataTexts(refCount) {
  if (!refCount || Number(refCount) <= 0) return;
  const refFormatted = Number(refCount).toLocaleString("tr-TR");
  const heroRefEl = document.getElementById("hero-ref-summary");
  if (heroRefEl) {
    heroRefEl.textContent = `Spektroskopi & Kemometri Laboratuvarı • ${refFormatted} Açık ATR-FTIR Referansı`;
  }
  const footerRefEl = document.getElementById("footer-ref-summary");
  if (footerRefEl) {
    footerRefEl.textContent =
      `FTIR Spektroskopi & Kemometri Laboratuvarı • ${refFormatted} açık erişimli referans spektrumu • ` +
      "Kendi ölçümleriniz saklanmaz ve eğitime dahil edilmez.";
  }
}

function setStatusPreparing() {
  if (systemIsReady) return;
  apiStatusBadge.className = "status-pill status-checking";
  apiStatusText.textContent = "Analiz Motoru Hazırlanıyor...";
}

function setStatusReady(refCount) {
  systemIsReady = true;
  if (healthRetryTimer) {
    clearTimeout(healthRetryTimer);
    healthRetryTimer = null;
  }
  if (refCount) cachedRefCount = Number(refCount);
  apiStatusBadge.className = "status-pill status-ok";
  if (cachedRefCount && cachedRefCount > 0) {
    const refFormatted = cachedRefCount.toLocaleString("tr-TR");
    apiStatusText.textContent = `Sistem Hazır • ${refFormatted} Referans`;
    updateReferenceMetadataTexts(cachedRefCount);
  } else {
    apiStatusText.textContent = "Sistem Hazır";
  }
}

async function fetchWithTimeout(url, options = {}, timeoutMs = FETCH_TIMEOUT_MS) {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw new Error(
        `İşlem ${Math.round(timeoutMs / 1000)} saniye içinde tamamlanamadı. ` +
          "Sistem ilk açılışta hazırlanıyor olabilir; lütfen birkaç saniye sonra tekrar deneyin."
      );
    }
    throw err;
  } finally {
    clearTimeout(timerId);
  }
}

async function checkApiHealth(silentRetry = false) {
  if (!IS_LOCAL_HOST && !PROD_API_URL) {
    setStatusPreparing();
    return;
  }
  if (!silentRetry) setStatusPreparing();

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/health`, {}, HEALTH_TIMEOUT_MS);
    if (!resp.ok) throw new Error("Health not ready");
    const data = await resp.json();
    setStatusReady(data.n_reference_spectra);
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

/* ------------------ Stepped Loading Indicator ------------------ */
function startStepper(stepperEl) {
  if (!stepperEl) return [];
  stepperEl.classList.remove("hidden");
  const steps = stepperEl.querySelectorAll(".step-item");
  steps.forEach((s, idx) => {
    s.classList.toggle("active", idx === 0);
    s.classList.remove("done");
  });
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

/* ------------------ Tab Switching ------------------ */
tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    activeTab = btn.dataset.tab;
    tabButtons.forEach((b) => {
      const isSelected = b === btn;
      b.classList.toggle("active", isSelected);
      b.setAttribute("aria-selected", isSelected ? "true" : "false");
    });
    singlePane.classList.toggle("hidden", activeTab !== "single");
    comparePane.classList.toggle("hidden", activeTab !== "compare");
    refreshChatVisibility();
  });
});

audienceSelect.addEventListener("change", () => {
  compareAudienceSelect.value = audienceSelect.value;
});
compareAudienceSelect.addEventListener("change", () => {
  audienceSelect.value = compareAudienceSelect.value;
});

/* ------------------ Single Mode Upload & Analysis ------------------ */
function setSelectedFile(file) {
  selectedFile = file;
  const extMatch = (file.name || "").match(/\.([^.]+)$/);
  const ext = extMatch ? extMatch[1].toUpperCase() : "DOSYA";
  if (selectedFileExt) selectedFileExt.textContent = ext;
  if (selectedFileName) selectedFileName.textContent = file.name;
  if (selectedFileLabel) {
    selectedFileLabel.textContent = `${(file.size / 1024).toFixed(1)} KB • Analiz için hazır`;
  }
  if (dropEmptyState) dropEmptyState.classList.add("hidden");
  if (dropFileCard) dropFileCard.classList.remove("hidden");
  analyzeBtn.disabled = false;
  errorBanner.classList.add("hidden");
}

dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener("change", () => {
  if (fileInput.files && fileInput.files[0]) setSelectedFile(fileInput.files[0]);
});
dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("drag-over");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  if (e.dataTransfer.files && e.dataTransfer.files[0]) {
    setSelectedFile(e.dataTransfer.files[0]);
  }
});

document.querySelectorAll(".toggle-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".toggle-btn").forEach((b) => b.classList.remove("active"));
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

if (downloadPlotPngBtn) {
  downloadPlotPngBtn.addEventListener("click", () => {
    if (!lastResult || typeof Plotly === "undefined") return;
    const base = (lastResult.file_info?.filename || "ftir_spektrum").replace(/\.[^/.]+$/, "");
    Plotly.downloadImage("spectrum-plot", {
      format: "png",
      width: 1400,
      height: 680,
      scale: 2,
      filename: `${base}_ftir_grafik`,
    });
  });
}

async function runAnalysis() {
  if (!selectedFile) return;

  errorBanner.classList.add("hidden");
  const stepperTimers = startStepper(loadingBanner);
  analyzeBtn.disabled = true;

  const formData = new FormData();
  formData.append("file", selectedFile);
  formData.append("sample_note", sampleNoteInput.value || "");
  formData.append("audience_mode", audienceSelect.value || "student");
  formData.append("use_ai", useAiCheckbox.checked ? "true" : "false");

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/analyze`, {
      method: "POST",
      body: formData,
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `İstek tamamlanamadı (Kod: ${resp.status})`);
    }
    if (!systemIsReady) {
      setStatusReady(cachedRefCount);
      if (!cachedRefCount) checkApiHealth(true);
    }
    lastResult = payload;
    selectedPeakWn = null;
    currentZoom = "full";
    updateZoomButtonStates(".zoom-group [data-zoom]", "zoom", "full");
    chatHistoryByTab.single = [];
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

async function fetchSampleAsFile(sampleFilename) {
  const resp = await fetch(`samples/${encodeURIComponent(sampleFilename)}`);
  if (!resp.ok) throw new Error(`Örnek spektrum yüklenemedi: ${sampleFilename}`);
  const blob = await resp.blob();
  return new File([blob], sampleFilename, { type: "text/plain" });
}

async function loadDemoSample(sampleFilename, defaultNote) {
  errorBanner.classList.add("hidden");
  try {
    const demoFile = await fetchSampleAsFile(sampleFilename);
    setSelectedFile(demoFile);
    sampleNoteInput.value = defaultNote;
    await runAnalysis();
  } catch (err) {
    errorBanner.textContent = err.message;
    errorBanner.classList.remove("hidden");
  }
}

sampleSonBtn.addEventListener("click", () =>
  loadDemoSample("son ürün (1).txt", "Ce-ZnO / Ag3PO4 nanokompozit (son ürün)")
);
sampleCeznoBtn.addEventListener("click", () =>
  loadDemoSample("CeZnO (1).txt", "Ce-katkılı ZnO fotokatalizör")
);

/* ------------------ Plotting Helpers ------------------ */
function updateZoomButtonStates(selector, dataKey, activeVal) {
  document.querySelectorAll(selector).forEach((b) => {
    b.classList.toggle("active", b.dataset[dataKey] === activeVal);
  });
}

function buildIrRegionDecorations(wnArr, showRegions, theme) {
  if (!showRegions || !wnArr || wnArr.length === 0) {
    return { shapes: [], annotations: [] };
  }
  const minW = Math.min(...wnArr);
  const maxW = Math.max(...wnArr);
  const shapes = [];
  const annotations = [];

  IR_REGIONS.forEach((reg) => {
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

  const topMarkers = strongSorted.slice(0, 22).sort((a, b) => b.wavenumber_cm1 - a.wavenumber_cm1);
  const labeledSet = new Set();
  const placedWns = [];
  const minGapCm1 = 92;

  // Greedily pick labels for strongest peaks keeping minimum spacing to prevent text collisions
  for (const p of strongSorted) {
    if (placedWns.length >= 12) break;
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
      name: "Tespit Edilen Pikler",
      text: topMarkers.map((p) => (labeledSet.has(p.wavenumber_cm1) ? `${p.wavenumber_cm1}` : "")),
      textposition: markerTextPos,
      textfont: { size: 10.5, color: theme.peakTextColor },
      hovertext: topMarkers.map(
        (p) => `${p.wavenumber_cm1} cm⁻¹ (${p.strength})<br>${p.ir_region || ""}`
      ),
      hoverinfo: "text+y",
      marker: { color: theme.peakColor, size: 7, symbol: "diamond" },
    },
  ];
}

function applyPlotZoom(plotId, rangeTuple, zoomMode) {
  if (typeof Plotly === "undefined") return;
  const minWn = Math.floor(rangeTuple[0]);
  const maxWn = Math.ceil(rangeTuple[1]);
  if (zoomMode === "functional") {
    Plotly.relayout(plotId, { "xaxis.autorange": false, "xaxis.range": [Math.min(4000, maxWn), 1500] });
  } else if (zoomMode === "fingerprint") {
    Plotly.relayout(plotId, { "xaxis.autorange": false, "xaxis.range": [1500, minWn] });
  } else {
    Plotly.relayout(plotId, { "xaxis.autorange": "reversed" });
  }
}

function renderSpectrumPlot(data) {
  if (typeof Plotly === "undefined") return;
  const theme = getPlotlyTheme();
  let wn = data.spectrum.wavenumbers_cm1;
  let yVals = data.spectrum.als_corrected;
  let yTitle = "ALS Düzeltilmiş Absorbans";
  let traceName = "ALS Düzeltilmiş";
  let peakYField = "intensity_als";
  let markerTextPos = "top center";

  if (currentView === "raw") {
    yVals = data.spectrum.raw_absorbance;
    yTitle = "Ham Absorbans";
    traceName = "Ham Absorbans";
    peakYField = "intensity_raw";
  } else if (currentView === "transmittance") {
    yVals = data.spectrum.raw_transmittance_pct || data.spectrum.raw_absorbance;
    yTitle = "Ham Geçirgenlik (%T)";
    traceName = "Ham %T (Aşağı Yönlü)";
    peakYField = "intensity_transmittance_pct";
    markerTextPos = "bottom center";
  } else if (currentView === "snv") {
    wn = data.spectrum.grid_wavenumbers_cm1 || wn;
    yVals = data.spectrum.als_snv;
    yTitle = "ALS + SNV (Normalize)";
    traceName = "ALS + SNV (Eğitim Izgarası)";
    peakYField = null;
  }

  const traces = [
    {
      x: wn,
      y: yVals,
      type: "scatter",
      mode: "lines",
      name: traceName,
      line: { color: theme.lineColor, width: 2.1 },
    },
    ...buildNonOverlappingPeakTraces(data.peaks, peakYField, markerTextPos, theme),
  ];

  // Add focus ring trace when user clicks a peak row in Table 6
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

  const { shapes, annotations } = buildIrRegionDecorations(wn, showIrRegionsSingle, theme);

  const minWn = Math.min(...wn);
  const maxWn = Math.max(...wn);
  let xaxisCfg = {
    title: "Dalga Sayısı (cm⁻¹)",
    autorange: "reversed",
    gridcolor: theme.gridColor,
    zerolinecolor: theme.gridColor,
  };
  if (selectedPeakWn !== null) {
    xaxisCfg = {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: false,
      range: [Math.min(maxWn, selectedPeakWn + 200), Math.max(minWn, selectedPeakWn - 200)],
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    };
  } else if (currentZoom === "functional") {
    xaxisCfg = {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: false,
      range: [Math.min(4000, maxWn), 1500],
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    };
  } else if (currentZoom === "fingerprint") {
    xaxisCfg = {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: false,
      range: [1500, minWn],
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    };
  }

  const layout = {
    margin: { t: showIrRegionsSingle ? 38 : 24, r: 20, b: 54, l: 64 },
    font: { color: theme.fontColor, family: "Inter, sans-serif" },
    xaxis: xaxisCfg,
    yaxis: {
      title: yTitle,
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    },
    shapes,
    annotations,
    legend: { orientation: "h", y: 1.09 },
    hovermode: "x unified",
    paper_bgcolor: theme.paperBg,
    plot_bgcolor: theme.plotBg,
  };

  Plotly.newPlot("spectrum-plot", traces, layout, { responsive: true, displaylogo: false });
}

/* ------------------ Results Rendering ------------------ */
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
  const arcTotal = Math.PI * 95; // ~298.45
  const arcDash = ((pctNum / 100) * arcTotal).toFixed(2);
  const strokeColor = pctNum >= thrPct ? "#10b981" : pctNum >= 55 ? "#f59e0b" : "#ef4444";

  // Threshold marker coordinate on semi-circle centered at (120, 115), r=95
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
          <path
            d="M 25 115 A 95 95 0 0 1 215 115"
            fill="none"
            stroke="var(--bar-bg)"
            stroke-width="15"
            stroke-linecap="round"
          />
          <path
            d="M 25 115 A 95 95 0 0 1 215 115"
            fill="none"
            stroke="${strokeColor}"
            stroke-width="15"
            stroke-linecap="round"
            stroke-dasharray="${arcDash} ${arcTotal.toFixed(2)}"
          />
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
      return {
        value: "Nem (O–H) + CO₂ İzi",
        sub: `O–H ~${d.moisture_peak_cm1} cm⁻¹ • CO₂ temizlendi`,
        cls: "kpi-badge-warn",
      };
    }
    if (d.has_moisture_oh) {
      return {
        value: "Nem / O–H Bandı",
        sub: `Geniş bant ~${d.moisture_peak_cm1} cm⁻¹`,
        cls: "kpi-badge-warn",
      };
    }
    if (d.has_co2_band) {
      return {
        value: "CO₂ İzi Arındırıldı",
        sub: "~2350 cm⁻¹ atmosferik bant düzeltildi",
        cls: "",
      };
    }
    return {
      value: "Temiz Spektrum",
      sub: "Belirgin O–H veya CO₂ girişimi yok",
      cls: "kpi-badge-ok",
    };
  }
  const hasOh = Array.isArray(data.broad_bands) && data.broad_bands.length > 0;
  return hasOh
    ? { value: "Nem / O–H Bandı", sub: `~${data.broad_bands[0].wavenumber_cm1} cm⁻¹`, cls: "kpi-badge-warn" }
    : { value: "Temiz Spektrum", sub: "Geniş O–H bandı belirgin değil", cls: "kpi-badge-ok" };
}

function renderKpiBar(data) {
  const sup = data.predictions.superclass;
  const supTr = translateChemClass(sup.predicted);
  const topProb = Math.round(((sup.probabilities[sup.predicted] || 0) * 1000)) / 10;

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
  const mainPeak =
    peaks.length > 0
      ? peaks.reduce((best, p) => (p.relative_strength_pct > best.relative_strength_pct ? p : best), peaks[0])
      : null;
  document.getElementById("kpi-peaks-value").textContent = `${peaks.length} Pik`;
  document.getElementById("kpi-peaks-sub").textContent = mainPeak
    ? `Ana Pik: ${mainPeak.wavenumber_cm1} cm⁻¹`
    : "Belirgin pik yok";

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

if (peaksFilterInput) {
  peaksFilterInput.addEventListener("input", () => {
    if (lastResult) renderPeaksTable(lastResult.peaks);
  });
}

const peaksTableEl = document.getElementById("peaks-table");
if (peaksTableEl) {
  peaksTableEl.addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-wn]");
    if (!tr || !lastResult) return;
    const wnVal = Number(tr.dataset.wn);
    if (!Number.isFinite(wnVal)) return;

    selectedPeakWn = wnVal;
    if (currentView === "snv") {
      currentView = "als";
      document.querySelectorAll(".toggle-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.view === "als");
      });
    }
    updateZoomButtonStates(".zoom-group [data-zoom]", "zoom", "");
    highlightActivePeakRow();
    renderSpectrumPlot(lastResult);
    document.getElementById("spectrum-plot")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
}

/* ------------------ Structured AI Report Rendering & Copy ------------------ */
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
        sections.push({
          title: currentTitle || "Özet Değerlendirme",
          body: currentLines.join("\n").trim(),
        });
      }
      currentTitle = headingMatch[1].trim();
      currentLines = [];
    } else {
      currentLines.push(line);
    }
  }
  if (currentTitle !== null || currentLines.join("").trim()) {
    sections.push({
      title: currentTitle || "Değerlendirme",
      body: currentLines.join("\n").trim(),
    });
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
  if (sec4 && sec4.body) {
    return sec4.body.replace(/\*\*/g, "").trim();
  }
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
    aiDiv.innerHTML =
      `<div class="alert alert-warning">Yapay zeka yorumu zaman aşımına uğradı; sayısal analiz, pik listesi ve referans eşleşmeleri eksiksiz sunuldu.</div>`;
  } else if (status === "api_error" || status === "error") {
    aiBadge.textContent = "Geçici Hata";
    aiDiv.innerHTML =
      `<div class="alert alert-error">Yapay zeka raporu şu anda üretilemedi; sayısal sonuçlar korundu.</div>`;
  } else if (status === "disabled_by_user") {
    aiBadge.textContent = "Kapalı";
    aiDiv.innerHTML = `<div class="alert alert-info">${escapeHtml(ai?.note || defaultMsg)}</div>`;
  } else {
    aiBadge.textContent = "Hazır Değil";
    aiDiv.innerHTML =
      `<div class="alert alert-info">Yapay zeka yorum servisi şu anda devre dışı; sayısal kemometri sonuçları ve pik listesi eksiksiz hesaplandı.</div>`;
  }
}

function renderResults(data) {
  resultsSection.classList.remove("hidden");

  renderKpiBar(data);

  const info = data.file_info;
  const maxWn = Math.round(info.native_range_cm1[1]);
  const minWn = Math.round(info.native_range_cm1[0]);
  const sheetPart = info.sheet_name ? ` • Sekme: ${info.sheet_name}` : "";
  document.getElementById("spectrum-card-title").textContent =
    `2. İnteraktif FTIR Spektrumu (${maxWn} → ${minWn} cm⁻¹)`;
  document.getElementById("file-meta-summary").textContent =
    `${info.filename} • ${info.n_native_points} nokta ` +
    `(${info.native_range_cm1[0]}–${info.native_range_cm1[1]} cm⁻¹)${sheetPart} • ` +
    `Algılanan Y: ${info.y_unit_detected}${info.converted_to_absorbance ? " → Absorbansa çevrildi" : ""}`;

  const repairBanner = document.getElementById("repair-note-banner");
  if (repairBanner) {
    if (info.repair_note) {
      repairBanner.innerHTML =
        `<strong>Otomatik Veri Onarımı:</strong> ${escapeHtml(info.repair_note)}` +
        (info.sheet_name ? ` (Okunan sekme: <code>${escapeHtml(info.sheet_name)}</code>)` : "");
      repairBanner.classList.remove("hidden");
    } else {
      repairBanner.classList.add("hidden");
    }
  }

  const covBanner = document.getElementById("coverage-warning-banner");
  if (info.coverage_warning) {
    covBanner.textContent = info.coverage_warning;
    covBanner.classList.remove("hidden");
  } else {
    covBanner.classList.add("hidden");
  }

  renderSpectrumPlot(data);

  // Class conflict alert + ML Predictions
  const conflictBanner = document.getElementById("class-conflict-banner");
  if (data.class_conflict && data.class_conflict.has_conflict) {
    conflictBanner.innerHTML =
      `<strong>Bant Çakışması / Sınıf Uyarısı:</strong> ` +
      escapeHtml(localizeClassMentions(data.class_conflict.warning));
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

  const mlDiv = document.getElementById("ml-prediction-content");
  mlDiv.innerHTML = `
    <div class="pred-block">
      <div class="pred-title">Ana Malzeme Alanı (4 Üst Kategori)</div>
      <div class="pred-main">${escapeHtml(translateChemClass(sup.predicted))}</div>
      ${renderProbBars(sup.probabilities)}
    </div>
    ${
      isInorgPrimary
        ? inorgHtml
        : `<details class="secondary-details">
             <summary>İnorganik Alt Sınıf Detayı (İkincil Bilgi)</summary>
             ${inorgHtml}
           </details>`
    }
  `;

  // Confidence Gauge Card
  document.getElementById("ood-content").innerHTML = renderConfidenceGauge(data.ood);

  // Top 3 Matches Table with Similarity Progress Bars & Turkish Labels
  const matchBody = document.querySelector("#matches-table tbody");
  matchBody.innerHTML = data.top_matches
    .map((m) => {
      const simPct = (Number(m.similarity) * 100).toFixed(1);
      return `
        <tr>
          <td class="mono"><strong>${m.rank}</strong></td>
          <td>
            <div class="sim-cell">
              <div class="sim-bar-bg"><div class="sim-bar-fill" style="width:${Math.min(100, Number(simPct))}%"></div></div>
              <span class="mono"><strong>%${simPct}</strong></span>
            </div>
          </td>
          <td><strong>${escapeHtml(m.label)}</strong></td>
          <td><span class="class-pill">${escapeHtml(translateChemClass(m.chem_class))}</span></td>
          <td><span class="source-pill">${escapeHtml(m.source)}</span></td>
          <td>${escapeHtml(m.technique)}</td>
          <td>${formatFormulaHtml(m.chemical_info || "-")}</td>
        </tr>
      `;
    })
    .join("");

  if (peaksFilterInput) peaksFilterInput.value = "";
  renderPeaksTable(data.peaks);

  if (copyThesisBtn) copyThesisBtn.dataset.defaultLabel = "Tez Özetini Kopyala";
  renderAiSection(
    data.ai_interpretation,
    document.getElementById("ai-content"),
    document.getElementById("ai-model-badge"),
    "Yapay zeka yorumu kapatıldı; yalnızca sayısal kemometri analizi gösteriliyor.",
    copyAiBtn,
    copyThesisBtn
  );

  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ------------------ Multi-Spectrum Comparison Mode ------------------ */
function setCompareFiles(fileList) {
  compareFiles = Array.from(fileList || []).slice(0, 3);
  compareErrorBanner.classList.add("hidden");

  if (compareFiles.length === 0) {
    compareFileChips.classList.add("hidden");
    compareFileChips.innerHTML = "";
    compareSelectedLabel.textContent = "Henüz dosya seçilmedi (2 veya 3 dosya seçin).";
    compareBtn.disabled = true;
    return;
  }

  compareFileChips.innerHTML = compareFiles
    .map(
      (f, idx) =>
        `<span class="file-chip">${idx + 1}. ${escapeHtml(f.name)} (${(f.size / 1024).toFixed(1)} KB)</span>`
    )
    .join("");
  compareFileChips.classList.remove("hidden");

  if (compareFiles.length < 2) {
    compareSelectedLabel.textContent = "Karşılaştırma için en az 2 dosya seçilmelidir (şu an 1 seçili).";
    compareBtn.disabled = true;
  } else {
    compareSelectedLabel.textContent =
      `${compareFiles.length} dosya seçildi (hedef/karışım: ${compareFiles[compareFiles.length - 1].name}).`;
    compareBtn.disabled = false;
  }
}

compareDropZone.addEventListener("click", () => compareFileInput.click());
compareDropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    compareFileInput.click();
  }
});
compareFileInput.addEventListener("change", () => {
  if (compareFileInput.files && compareFileInput.files.length > 0) {
    setCompareFiles(compareFileInput.files);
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
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
    setCompareFiles(e.dataTransfer.files);
  }
});

compareClearBtn.addEventListener("click", () => {
  compareFileInput.value = "";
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

document.querySelectorAll(".compare-zoom-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentCompareZoom = btn.dataset.czoom;
    updateZoomButtonStates(".compare-zoom-btn", "czoom", currentCompareZoom);
    if (lastCompareResult) renderComparePlot(lastCompareResult);
  });
});

if (compareIrRegionsBtn) {
  compareIrRegionsBtn.addEventListener("click", () => {
    showIrRegionsCompare = !showIrRegionsCompare;
    compareIrRegionsBtn.setAttribute("aria-pressed", showIrRegionsCompare ? "true" : "false");
    compareIrRegionsBtn.classList.toggle("active", showIrRegionsCompare);
    if (lastCompareResult) renderComparePlot(lastCompareResult);
  });
}

if (comparePlotPngBtn) {
  comparePlotPngBtn.addEventListener("click", () => {
    if (!lastCompareResult || typeof Plotly === "undefined") return;
    Plotly.downloadImage("compare-plot", {
      format: "png",
      width: 1400,
      height: 680,
      scale: 2,
      filename: "ftir_coklu_karsilastirma",
    });
  });
}

async function runComparison() {
  if (compareFiles.length < 2 || compareFiles.length > 3) return;

  compareErrorBanner.classList.add("hidden");
  const stepperTimers = startStepper(compareLoadingBanner);
  compareBtn.disabled = true;

  const formData = new FormData();
  compareFiles.forEach((file) => formData.append("files", file));
  formData.append("sample_note", compareSampleNoteInput.value || "");
  formData.append("audience_mode", compareAudienceSelect.value || "student");
  formData.append("use_ai", compareUseAiCheckbox.checked ? "true" : "false");

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/compare`, {
      method: "POST",
      body: formData,
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `Karşılaştırma tamamlanamadı (Kod: ${resp.status})`);
    }
    if (!systemIsReady) {
      setStatusReady(cachedRefCount);
      if (!cachedRefCount) checkApiHealth(true);
    }
    lastCompareResult = payload;
    currentCompareZoom = "full";
    updateZoomButtonStates(".compare-zoom-btn", "czoom", "full");
    chatHistoryByTab.compare = [];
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

compareBtn.addEventListener("click", runComparison);

compareDemoBtn.addEventListener("click", async () => {
  compareErrorBanner.classList.add("hidden");
  try {
    const demoFiles = await Promise.all([
      fetchSampleAsFile("CeZnO (1).txt"),
      fetchSampleAsFile("Gümüş (2).txt"),
      fetchSampleAsFile("son ürün (1).txt"),
    ]);
    setCompareFiles(demoFiles);
    compareSampleNoteInput.value =
      "Ce-ZnO (bileşen 1) + Ag3PO4 (bileşen 2) + son nanokompozit ürün karşılaştırması";
    await runComparison();
  } catch (err) {
    compareErrorBanner.textContent = err.message;
    compareErrorBanner.classList.remove("hidden");
  }
});

function renderComparePlot(data) {
  if (typeof Plotly === "undefined") return;
  const theme = getPlotlyTheme();
  const wn = data.wavenumbers_cm1;
  let yTitle = "ALS Düzeltilmiş Absorbans";
  if (currentCompareView === "raw_absorbance") yTitle = "Ham Absorbans";
  if (currentCompareView === "als_l2") yTitle = "ALS + L2 Normalize Şiddet";

  const traces = data.spectra.map((spec, idx) => ({
    x: wn,
    y: spec[currentCompareView],
    type: "scatter",
    mode: "lines",
    name: `${idx + 1}. ${spec.filename}`,
    line: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length], width: 2.2 },
  }));

  const { shapes, annotations } = buildIrRegionDecorations(wn, showIrRegionsCompare, theme);
  const minWn = Math.min(...wn);
  const maxWn = Math.max(...wn);
  let xaxisCfg = {
    title: "Dalga Sayısı (cm⁻¹)",
    autorange: "reversed",
    gridcolor: theme.gridColor,
    zerolinecolor: theme.gridColor,
  };
  if (currentCompareZoom === "functional") {
    xaxisCfg = {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: false,
      range: [Math.min(4000, maxWn), 1500],
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    };
  } else if (currentCompareZoom === "fingerprint") {
    xaxisCfg = {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: false,
      range: [1500, minWn],
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    };
  }

  const layout = {
    margin: { t: showIrRegionsCompare ? 38 : 24, r: 20, b: 54, l: 64 },
    font: { color: theme.fontColor, family: "Inter, sans-serif" },
    xaxis: xaxisCfg,
    yaxis: {
      title: yTitle,
      gridcolor: theme.gridColor,
      zerolinecolor: theme.gridColor,
    },
    shapes,
    annotations,
    legend: { orientation: "h", y: 1.1 },
    hovermode: "x unified",
    paper_bgcolor: theme.paperBg,
    plot_bgcolor: theme.plotBg,
  };

  Plotly.newPlot("compare-plot", traces, layout, { responsive: true, displaylogo: false });
}

function renderCompareResults(data) {
  compareResultsSection.classList.remove("hidden");

  document.getElementById("compare-meta-summary").textContent =
    `${data.spectra.length} spektrum • Ortak dalga sayısı aralığı: ` +
    `${data.shared_range_cm1[0]}–${data.shared_range_cm1[1]} cm⁻¹ • Hedef numune: ${data.target_sample}`;

  const compRepairBanner = document.getElementById("compare-repair-banner");
  if (compRepairBanner) {
    const repairNotes = data.spectra
      .filter((s) => s.repair_note)
      .map((s) => `${s.filename}${s.sheet_name ? ` (${s.sheet_name})` : ""}: ${s.repair_note}`);
    if (repairNotes.length > 0) {
      compRepairBanner.innerHTML =
        `<strong>Otomatik Veri Onarımı:</strong> ${escapeHtml(repairNotes.join(" | "))}`;
      compRepairBanner.classList.remove("hidden");
    } else {
      compRepairBanner.classList.add("hidden");
    }
  }

  renderComparePlot(data);

  // Similarity matrix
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
  matrixWrap.innerHTML = `
    <table>
      <thead><tr><th>Numune</th>${headerCols}</tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table>
  `;

  // Individual summaries (clean Turkish labels, zero jargon)
  const summaryDiv = document.getElementById("compare-samples-summary");
  summaryDiv.innerHTML = data.spectra
    .map((s, idx) => {
      const ml = s.ml_summary;
      const topSim = ml.top_match ? Number(ml.top_match.similarity) : 0;
      const topSimPct = (topSim * 100).toFixed(1);
      const isLow = ml.top_match ? topSim < 0.7 : true;
      const supTr = translateChemClass(ml.superclass);
      const classSummary =
        ml.superclass === "Inorganic"
          ? `${supTr} / ${translateChemClass(ml.inorganic_5class)}`
          : supTr;
      const topMatch = ml.top_match ? `${ml.top_match.label} (%${topSimPct})` : "-";
      const topClass = ml.top_match?.chem_class || "";
      const hasConflict =
        ml.superclass === "Inorganic" &&
        topClass &&
        topClass !== "Organic_or_Paint" &&
        ml.inorganic_5class !== topClass;
      const conflictTxt = hasConflict
        ? ` • <em>Sınıf Farkı: ${escapeHtml(translateChemClass(ml.inorganic_5class))} / ${escapeHtml(translateChemClass(topClass))}</em>`
        : "";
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

  // Peak shifts & disappeared/new peaks
  const shiftsDiv = document.getElementById("compare-shifts-content");
  const summary = data.peak_comparison_summary;
  const shiftsRows = summary.matched_shifts.length
    ? summary.matched_shifts
        .map((m) => {
          const sign = m.delta_cm1 > 0 ? "+" : "";
          const cls = m.delta_cm1 > 0 ? "delta-pos" : m.delta_cm1 < 0 ? "delta-neg" : "";
          return `
            <tr>
              <td class="mono"><strong>${m.peak_target_cm1}</strong></td>
              <td>${escapeHtml(m.ref_sample)}</td>
              <td class="mono">${m.peak_ref_cm1}</td>
              <td class="mono ${cls}">${sign}${m.delta_cm1.toFixed(1)}</td>
            </tr>
          `;
        })
        .join("")
    : `<tr><td colspan="4">Belirgin eşleşen pik kayması bulunamadı.</td></tr>`;

  const disappearedItems = summary.disappeared_peaks.length
    ? summary.disappeared_peaks
        .map(
          (d) =>
            `<li><strong class="mono">${d.wavenumber_cm1} cm⁻¹</strong> (${escapeHtml(d.source_sample)}, ${escapeHtml(d.strength || "-")})</li>`
        )
        .join("")
    : "<li>Yok</li>";

  const newItems = summary.new_peaks.length
    ? summary.new_peaks
        .map(
          (n) =>
            `<li><strong class="mono">${n.wavenumber_cm1} cm⁻¹</strong> (ALS: ${Number(n.intensity_als).toFixed(3)}, ${escapeHtml(n.strength || "-")})</li>`
        )
        .join("")
    : "<li>Yok</li>";

  shiftsDiv.innerHTML = `
    <p class="meta-line">Referans numuneler ile hedef numune (<strong>${escapeHtml(data.target_sample)}</strong>) arasındaki Δν̃ farkları (±25 cm⁻¹ penceresi):</p>
    <div class="table-wrap peaks-scroll">
      <table>
        <thead>
          <tr>
            <th>Hedef Pik (cm⁻¹)</th>
            <th>Referans</th>
            <th>Ref. Pik (cm⁻¹)</th>
            <th>Δν̃ (cm⁻¹)</th>
          </tr>
        </thead>
        <tbody>${shiftsRows}</tbody>
      </table>
    </div>
    <div class="diff-grid">
      <div class="diff-box">
        <h4>Hedefte Kaybolan Referans Pikleri</h4>
        <ul>${disappearedItems}</ul>
      </div>
      <div class="diff-box">
        <h4>Hedefte Yeni Oluşan / Baskın Pikler</h4>
        <ul>${newItems}</ul>
      </div>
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

/* ------------------ Contextual AI Chat ------------------ */
function getActiveResult() {
  return activeTab === "compare" ? lastCompareResult : lastResult;
}

function buildCompactChatContext() {
  if (activeTab === "compare" && lastCompareResult) {
    const c = lastCompareResult;
    return {
      mode: "compare",
      sample_note: c.sample_note || "",
      shared_range_cm1: c.shared_range_cm1,
      target_sample: c.target_sample,
      cosine_similarity_matrix: c.cosine_similarity_matrix,
      peak_comparison_summary: c.peak_comparison_summary,
      pairwise_comparisons: c.pairwise_comparisons,
      samples: c.spectra.map((s) => ({
        filename: s.filename,
        y_unit_detected: s.y_unit_detected,
        native_range_cm1: s.native_range_cm1,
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
      file_info: {
        filename: r.file_info.filename,
        format: r.file_info.format,
        y_unit_detected: r.file_info.y_unit_detected,
        native_range_cm1: r.file_info.native_range_cm1,
      },
      predictions: r.predictions,
      class_conflict: r.class_conflict,
      ood: r.ood,
      top_matches: r.top_matches,
      peaks: r.peaks,
      broad_bands: r.broad_bands || [],
    };
  }
  return null;
}

function renderChatMessages() {
  const history = chatHistoryByTab[activeTab] || [];
  const isTyping = Boolean(chatPendingByTab[activeTab]);

  if (history.length === 0 && !isTyping) {
    chatMessagesEl.innerHTML =
      `<div class="chat-empty">Yukarıdaki hazır sorulardan birini seçin veya spektrum sonucu hakkında kendi sorunuzu yazın.</div>`;
    return;
  }

  let html = history
    .map((msg, idx) => {
      if (msg.role === "user") {
        return `<div class="chat-bubble chat-bubble-user">${escapeHtml(msg.content)}</div>`;
      }
      return `
        <div class="chat-bubble chat-bubble-assistant">
          <div class="chat-bubble-header">
            <span>Spektroskopi Asistanı</span>
            <button type="button" class="chat-copy-btn no-print" data-msg-idx="${idx}">Kopyala</button>
          </div>
          <div>${renderSafeMarkdown(msg.content)}</div>
        </div>
      `;
    })
    .join("");

  if (isTyping) {
    html += `
      <div class="chat-bubble chat-bubble-assistant" aria-label="Yanıt hazırlanıyor">
        <div class="chat-bubble-header"><span>Spektroskopi Asistanı</span></div>
        <div class="typing-dots"><span></span><span></span><span></span></div>
      </div>
    `;
  }

  chatMessagesEl.innerHTML = html;
  chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
}

chatMessagesEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".chat-copy-btn[data-msg-idx]");
  if (!btn) return;
  const idx = Number(btn.dataset.msgIdx);
  const msg = (chatHistoryByTab[activeTab] || [])[idx];
  if (msg && msg.content) {
    copyTextWithFeedback(btn, msg.content, "Kopyala");
  }
});

function refreshChatVisibility() {
  const activeRes = getActiveResult();
  if (!activeRes) {
    chatCard.classList.add("hidden");
    return;
  }
  chatCard.classList.remove("hidden");
  chatErrorBanner.classList.add("hidden");
  if (activeTab === "compare") {
    chatContextBadge.textContent = `Bağlam: Çoklu Karşılaştırma (${activeRes.spectra.map((s) => s.filename).join(" vs ")})`;
  } else {
    chatContextBadge.textContent = `Bağlam: ${activeRes.file_info.filename} (${activeRes.peaks.length} pik)`;
  }
  renderChatMessages();
}

async function sendChatMessage(questionText) {
  const trimmed = (questionText || "").trim();
  const compactContext = buildCompactChatContext();
  if (!trimmed || !compactContext) return;

  chatErrorBanner.classList.add("hidden");
  const targetTab = activeTab;
  const history = chatHistoryByTab[targetTab];
  const priorHistory = history.slice();
  history.push({ role: "user", content: trimmed });
  chatPendingByTab[targetTab] = true;
  renderChatMessages();

  chatInput.value = "";
  chatSendBtn.disabled = true;

  const activeAudience =
    targetTab === "compare" ? compareAudienceSelect.value : audienceSelect.value;

  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        analysis_context: compactContext,
        audience_mode: activeAudience || "student",
        history: priorHistory,
        message: trimmed,
      }),
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `Yanıt alınamadı (Kod: ${resp.status})`);
    }
    if (!systemIsReady) setStatusReady(cachedRefCount);

    if (payload.status === "api_error" || payload.status === "timeout") {
      chatErrorBanner.textContent =
        "Yapay zeka yanıtı şu anda tamamlanamadı; lütfen kısa bir süre sonra tekrar deneyin.";
      chatErrorBanner.classList.remove("hidden");
    } else {
      const assistantText =
        payload.status === "ok" && payload.reply
          ? payload.reply
          : "Yapay zeka sohbet yanıtı şu anda kullanılamıyor.";
      history.push({ role: "assistant", content: assistantText });
    }
  } catch (err) {
    chatErrorBanner.textContent = err.message || "Soru gönderilemedi.";
    chatErrorBanner.classList.remove("hidden");
  } finally {
    chatPendingByTab[targetTab] = false;
    chatSendBtn.disabled = false;
    renderChatMessages();
  }
}

document.querySelectorAll(".quick-prompt-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.dataset.prompt;
    if (prompt) sendChatMessage(prompt);
  });
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendChatMessage(chatInput.value);
});

chatClearBtn.addEventListener("click", () => {
  chatHistoryByTab[activeTab] = [];
  chatPendingByTab[activeTab] = false;
  chatErrorBanner.classList.add("hidden");
  renderChatMessages();
});

/* ------------------ Export & Print ------------------ */
function exportPeaksCsv() {
  if (!lastResult || !Array.isArray(lastResult.peaks) || lastResult.peaks.length === 0) return;
  const csvCell = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
  const headers = [
    "Dalga Sayisi (cm^-1)",
    "ALS Siddet",
    "Ham Absorbans",
    "Ham Gecirgenlik (%T)",
    "Bagil Guc (%)",
    "Seviye",
    "Olasi IR Bolgesi",
  ];
  const rows = lastResult.peaks.map((p) =>
    [
      p.wavenumber_cm1,
      p.intensity_als,
      p.intensity_raw,
      p.intensity_transmittance_pct ?? "",
      p.relative_strength_pct,
      p.strength,
      p.ir_region || "-",
    ]
      .map(csvCell)
      .join(",")
  );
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

const exportPeaksCsvBtn = document.getElementById("export-peaks-csv-btn");
if (exportPeaksCsvBtn) exportPeaksCsvBtn.addEventListener("click", exportPeaksCsv);

const printReportBtn = document.getElementById("print-report-btn");
if (printReportBtn) printReportBtn.addEventListener("click", () => window.print());

const comparePrintBtn = document.getElementById("compare-print-btn");
if (comparePrintBtn) comparePrintBtn.addEventListener("click", () => window.print());

checkApiHealth(false);
