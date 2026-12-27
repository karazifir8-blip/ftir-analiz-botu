// Render.com canlı backend URL'nizi dağıtımdan sonra PROD_API_URL içine yazın
// (Örn: "https://ftir-analyzer-api.onrender.com").
// Yerelde (localhost / 127.0.0.1) otomatik olarak http://127.0.0.1:8000 kullanılır.
const PROD_API_URL = "https://ftir-analyzer-api.onrender.com";
const IS_LOCAL_HOST = ["127.0.0.1", "localhost", ""].includes(window.location.hostname);
const API_BASE_URL = IS_LOCAL_HOST
  ? "http://127.0.0.1:8000"
  : PROD_API_URL || "http://127.0.0.1:8000";

const COMPARE_COLORS = ["#1b5e9e", "#0f766e", "#d97706"];

// Tabs & panes
const tabButtons = document.querySelectorAll(".tab-btn");
const singlePane = document.getElementById("single-pane");
const comparePane = document.getElementById("compare-pane");

// Single-mode DOM elements
const fileInput = document.getElementById("file-input");
const dropZone = document.getElementById("drop-zone");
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

// Compare-mode DOM elements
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

// Chat DOM elements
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

let compareFiles = [];
let lastCompareResult = null;
let currentCompareView = "als_corrected";

let chatHistoryByTab = { single: [], compare: [] };

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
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

const FETCH_TIMEOUT_MS = 90000;
const HEALTH_TIMEOUT_MS = 65000;

async function fetchWithTimeout(url, options = {}, timeoutMs = FETCH_TIMEOUT_MS) {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw new Error(
        `Sunucu yanıtı ${Math.round(timeoutMs / 1000)} saniye içinde tamamlanamadı (zaman aşımı). ` +
        "Soğuk başlangıç (cold-start) veya dosya boyutunu kontrol edip tekrar deneyin."
      );
    }
    throw err;
  } finally {
    clearTimeout(timerId);
  }
}

async function checkApiHealth() {
  if (!IS_LOCAL_HOST && !PROD_API_URL) {
    apiStatusBadge.textContent = "Canlı Backend URL (PROD_API_URL) tanımlanmadı";
    apiStatusBadge.className = "status-pill status-offline";
    return;
  }
  apiStatusBadge.textContent = "Sunucu uyanıyor (~30-60 sn)...";
  apiStatusBadge.className = "status-pill status-checking";
  try {
    const resp = await fetchWithTimeout(`${API_BASE_URL}/health`, {}, HEALTH_TIMEOUT_MS);
    if (!resp.ok) throw new Error("Health endpoint failed");
    const data = await resp.json();
    const refFormatted = Number(data.n_reference_spectra || 0).toLocaleString("tr-TR");
    const aiText = data.gemini_configured ? "Gemini AI Aktif" : "Gemini Anahtarı Yok (ML Aktif)";
    apiStatusBadge.textContent = `API Çevrimiçi • ${refFormatted} Referans • ${aiText}`;
    apiStatusBadge.className = "status-pill status-ok";
    const heroRefEl = document.getElementById("hero-ref-summary");
    if (heroRefEl) {
      heroRefEl.textContent = `TÜBİTAK 2209-A • RRUFF + INFRA-ART + SWGDRUG + FLOPP + Open Specy (${refFormatted} Referans) • v2`;
    }
    const footerRefEl = document.getElementById("footer-ref-summary");
    if (footerRefEl) {
      footerRefEl.textContent = `FTIR Kemometri Portföy Projesi v2 • Eğitim verisi: ${refFormatted} açık spektrum • Kendi TÜBİTAK ölçümleri eğitimden hariç tutulmuştur.`;
    }
  } catch {
    apiStatusBadge.textContent = `API Bağlantısı Yok (${API_BASE_URL})`;
    apiStatusBadge.className = "status-pill status-offline";
  }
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
  selectedFileLabel.textContent = `Seçili dosya: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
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
  if (fileInput.files && fileInput.files[0]) {
    setSelectedFile(fileInput.files[0]);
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

async function runAnalysis() {
  if (!selectedFile) return;

  errorBanner.classList.add("hidden");
  loadingBanner.classList.remove("hidden");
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
      throw new Error(payload.detail || `Sunucu hatası (HTTP ${resp.status})`);
    }
    lastResult = payload;
    chatHistoryByTab.single = [];
    renderResults(payload);
    refreshChatVisibility();
  } catch (err) {
    errorBanner.textContent = err.message || "Analiz sırasında beklenmeyen bir hata oluştu.";
    errorBanner.classList.remove("hidden");
  } finally {
    loadingBanner.classList.add("hidden");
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
  loadDemoSample("son ürün (1).txt", "TÜBİTAK 2209-A Ce-ZnO / Ag3PO4 nanokompozit (son ürün)")
);
sampleCeznoBtn.addEventListener("click", () =>
  loadDemoSample("CeZnO (1).txt", "TÜBİTAK 2209-A Ce-katkılı ZnO fotokatalizör")
);

function renderSpectrumPlot(data) {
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
    yTitle = "ALS + SNV (z-skor)";
    traceName = "ALS + SNV (Eğitim Izgarası 3800–452)";
    peakYField = null;
  }

  const traces = [
    {
      x: wn,
      y: yVals,
      type: "scatter",
      mode: "lines",
      name: traceName,
      line: { color: "#1b5e9e", width: 2 },
    },
  ];

  if (peakYField && data.peaks && data.peaks.length > 0) {
    // Select strongest peaks by relative strength (preserving broad O-H/N-H, boundary bands & strong fingerprint peaks)
    const prioritized = [...data.peaks]
      .sort((a, b) => {
        const boostA = (a.is_broad_band || a.is_boundary_band ? 25 : 0) + (a.relative_strength_pct || 0);
        const boostB = (b.is_broad_band || b.is_boundary_band ? 25 : 0) + (b.relative_strength_pct || 0);
        return boostB - boostA;
      })
      .slice(0, 16)
      .sort((a, b) => b.wavenumber_cm1 - a.wavenumber_cm1);

    traces.push({
      x: prioritized.map((p) => p.wavenumber_cm1),
      y: prioritized.map((p) => p[peakYField]),
      type: "scatter",
      mode: "markers+text",
      name: "Tespit Edilen Pikler",
      text: prioritized.map((p) => `${p.wavenumber_cm1}`),
      textposition: markerTextPos,
      textfont: { size: 10, color: "#b91c1c" },
      marker: { color: "#dc2626", size: 7, symbol: "diamond" },
    });
  }

  const layout = {
    margin: { t: 24, r: 20, b: 52, l: 62 },
    xaxis: {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: "reversed",
      gridcolor: "#edf2f7",
    },
    yaxis: {
      title: yTitle,
      gridcolor: "#edf2f7",
    },
    legend: { orientation: "h", y: 1.09 },
    hovermode: "x unified",
    paper_bgcolor: "#ffffff",
    plot_bgcolor: "#ffffff",
  };

  Plotly.newPlot("spectrum-plot", traces, layout, { responsive: true });
}

function renderProbBars(probMap) {
  return Object.entries(probMap)
    .map(([cls, prob]) => {
      const pct = (prob * 100).toFixed(1);
      return `
        <div class="prob-row">
          <span>${escapeHtml(cls)}</span>
          <div class="prob-bar-bg"><div class="prob-bar-fill" style="width:${pct}%"></div></div>
          <span>${pct}%</span>
        </div>
      `;
    })
    .join("");
}

function renderResults(data) {
  resultsSection.classList.remove("hidden");

  const info = data.file_info;
  const maxWn = Math.round(info.native_range_cm1[1]);
  const minWn = Math.round(info.native_range_cm1[0]);
  const sheetPart = info.sheet_name ? ` • Sekme: ${info.sheet_name}` : "";
  document.getElementById("spectrum-card-title").textContent =
    `2. İnteraktif FTIR Spektrumu (${maxWn} → ${minWn} cm⁻¹)`;
  document.getElementById("file-meta-summary").textContent =
    `${info.filename} • Format: ${info.format}${sheetPart} • ${info.n_native_points} nokta ` +
    `(${info.native_range_cm1[0]}–${info.native_range_cm1[1]} cm⁻¹) • ` +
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
      `<strong>Bant Çakışması / Sınıf Dengesizliği Uyarısı:</strong> ` +
      escapeHtml(data.class_conflict.warning);
    conflictBanner.classList.remove("hidden");
  } else {
    conflictBanner.classList.add("hidden");
  }

  const sup = data.predictions.superclass;
  const inorg = data.predictions.inorganic_5class;
  const mlDiv = document.getElementById("ml-prediction-content");
  mlDiv.innerHTML = `
    <div class="pred-block">
      <div class="pred-title">Model 1 — Üst Alan (İnorganik / Polimer / İlaç-Organik / Doğal-Boya)</div>
      <div class="pred-main">${escapeHtml(sup.predicted)}</div>
      ${renderProbBars(sup.probabilities)}
    </div>
    <div class="pred-block">
      <div class="pred-title">Model 2 — 5-Sınıflı İnorganik Alt Sınıf</div>
      <div class="pred-main">${escapeHtml(inorg.predicted)}</div>
      ${inorg.note ? `<div class="alert alert-warning">${escapeHtml(inorg.note)}</div>` : ""}
      ${renderProbBars(inorg.probabilities)}
    </div>
  `;

  // OOD indicator
  const ood = data.ood;
  const oodDiv = document.getElementById("ood-content");
  const alertClass = ood.is_ood ? "alert-warning" : "alert-ok";
  const statusText = ood.is_ood
    ? ood.warning
    : "Spektrum, eğitim kütüphanesindeki referanslarla uyumlu aralıktadır (In-Distribution).";
  oodDiv.innerHTML = `
    <div class="pred-title">En Yüksek Kosinüs Benzerliği (ALS+SNV)</div>
    <div class="ood-score">${ood.max_cosine_similarity.toFixed(4)}</div>
    <div class="meta-line">OOD Eşiği: &lt; ${ood.threshold.toFixed(2)}</div>
    <div class="alert ${alertClass}">${escapeHtml(statusText)}</div>
  `;

  // Top 3 Deduplicated Matches table
  const matchBody = document.querySelector("#matches-table tbody");
  matchBody.innerHTML = data.top_matches
    .map(
      (m) => `
      <tr>
        <td>${m.rank}</td>
        <td><strong>${m.similarity.toFixed(4)}</strong></td>
        <td>${escapeHtml(m.label)}</td>
        <td>${escapeHtml(m.chem_class)}</td>
        <td>${escapeHtml(m.source)}</td>
        <td>${escapeHtml(m.technique)}</td>
        <td>${formatFormulaHtml(m.chemical_info || "-")}</td>
      </tr>
    `
    )
    .join("");

  // Peaks table
  const peakBody = document.querySelector("#peaks-table tbody");
  if (data.peaks.length === 0) {
    peakBody.innerHTML = `<tr><td colspan="6">Belirgin pik tespit edilemedi.</td></tr>`;
  } else {
    peakBody.innerHTML = data.peaks
      .map(
        (p) => `
        <tr>
          <td>
            <strong>${p.wavenumber_cm1}</strong>
            ${p.is_boundary_band ? '<span class="tag-boundary">Sınır Bandı</span>' : ""}
            ${p.is_broad_band ? '<span class="tag-boundary">Geniş Bant</span>' : ""}
          </td>
          <td>${p.intensity_als.toFixed(4)}</td>
          <td>${p.intensity_raw.toFixed(4)}</td>
          <td>%${p.relative_strength_pct.toFixed(1)}</td>
          <td>${escapeHtml(p.strength)}</td>
          <td>${escapeHtml(p.ir_region || "-")}</td>
        </tr>
      `
      )
      .join("");
  }

  // Gemini AI interpretation
  renderAiSection(
    data.ai_interpretation,
    document.getElementById("ai-content"),
    document.getElementById("ai-model-badge"),
    "AI yorumu üretilmedi."
  );

  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderAiSection(ai, aiDiv, aiBadge, defaultMsg) {
  if (ai && ai.status === "ok" && ai.text) {
    aiBadge.textContent = `Model: ${ai.model}`;
    aiDiv.innerHTML = renderSafeMarkdown(ai.text);
    return;
  }
  const status = ai?.status || "missing_api_key";
  if (status === "timeout") {
    aiBadge.textContent = "Zaman Aşımı";
    aiDiv.innerHTML = `<div class="alert alert-warning">${escapeHtml(ai?.note || "Gemini AI zaman aşımına uğradı.")}</div>`;
  } else if (status === "api_error" || status === "error") {
    aiBadge.textContent = "AI Hatası";
    aiDiv.innerHTML = `<div class="alert alert-error">${escapeHtml(ai?.note || "Gemini API çağrısı başarısız oldu.")}</div>`;
  } else if (status === "disabled_by_user") {
    aiBadge.textContent = "AI Kapatıldı";
    aiDiv.innerHTML = `<div class="alert alert-info">${escapeHtml(ai?.note || defaultMsg)}</div>`;
  } else {
    aiBadge.textContent = "AI Pasif / Anahtar Yok";
    aiDiv.innerHTML = `<div class="alert alert-info">${escapeHtml(ai?.note || defaultMsg)}</div>`;
  }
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

async function runComparison() {
  if (compareFiles.length < 2 || compareFiles.length > 3) return;

  compareErrorBanner.classList.add("hidden");
  compareLoadingBanner.classList.remove("hidden");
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
      throw new Error(payload.detail || `Karşılaştırma hatası (HTTP ${resp.status})`);
    }
    lastCompareResult = payload;
    chatHistoryByTab.compare = [];
    renderCompareResults(payload);
    refreshChatVisibility();
  } catch (err) {
    compareErrorBanner.textContent = err.message || "Çoklu karşılaştırma sırasında beklenmeyen bir hata oluştu.";
    compareErrorBanner.classList.remove("hidden");
  } finally {
    compareLoadingBanner.classList.add("hidden");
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
      "TÜBİTAK 2209-A Ce-ZnO (bileşen 1) + Ag3PO4 (bileşen 2) + son nanokompozit ürün karşılaştırması";
    await runComparison();
  } catch (err) {
    compareErrorBanner.textContent = err.message;
    compareErrorBanner.classList.remove("hidden");
  }
});

function renderComparePlot(data) {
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
    line: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length], width: 2.1 },
  }));

  const layout = {
    margin: { t: 24, r: 20, b: 52, l: 62 },
    xaxis: {
      title: "Dalga Sayısı (cm⁻¹)",
      autorange: "reversed",
      gridcolor: "#edf2f7",
    },
    yaxis: {
      title: yTitle,
      gridcolor: "#edf2f7",
    },
    legend: { orientation: "h", y: 1.1 },
    hovermode: "x unified",
    paper_bgcolor: "#ffffff",
    plot_bgcolor: "#ffffff",
  };

  Plotly.newPlot("compare-plot", traces, layout, { responsive: true });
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
        .map((val, j) => `<td>${i === j ? "<strong>1.0000</strong>" : val.toFixed(4)}</td>`)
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

  // Individual ML summary pills
  const summaryDiv = document.getElementById("compare-samples-summary");
  summaryDiv.innerHTML = data.spectra
    .map((s, idx) => {
      const ml = s.ml_summary;
      const topSim = ml.top_match ? Number(ml.top_match.similarity) : 0;
      const isOod = ml.top_match ? topSim < 0.7 : true;
      const topMatch = ml.top_match ? `${ml.top_match.label} (${topSim.toFixed(3)})` : "-";
      const topClass = ml.top_match?.chem_class || "";
      const hasConflict =
        ml.superclass === "Inorganic" &&
        topClass &&
        topClass !== "Organic_or_Paint" &&
        ml.inorganic_5class !== topClass;
      const conflictTxt = hasConflict
        ? ` • <em>Sınıf Çakışması: ${escapeHtml(ml.inorganic_5class)} vs ${escapeHtml(topClass)}</em>`
        : "";
      return `
        <div class="compare-sample-pill">
          <strong>#${idx + 1} ${escapeHtml(s.filename)}</strong> &bull;
          ML: ${escapeHtml(ml.superclass)} / ${escapeHtml(ml.inorganic_5class)} &bull;
          1. Eşleşme: ${escapeHtml(topMatch)} &bull;
          Kosinüs: ${topSim.toFixed(3)} ${isOod ? "(OOD)" : "(In-Dist)"}${conflictTxt}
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
              <td><strong>${m.peak_target_cm1}</strong></td>
              <td>${escapeHtml(m.ref_sample)}</td>
              <td>${m.peak_ref_cm1}</td>
              <td class="${cls}">${sign}${m.delta_cm1.toFixed(1)}</td>
            </tr>
          `;
        })
        .join("")
    : `<tr><td colspan="4">Belirgin eşleşen pik kayması bulunamadı.</td></tr>`;

  const disappearedItems = summary.disappeared_peaks.length
    ? summary.disappeared_peaks
        .map(
          (d) =>
            `<li><strong>${d.wavenumber_cm1} cm⁻¹</strong> (${escapeHtml(d.source_sample)}, ${escapeHtml(d.strength || "-")})</li>`
        )
        .join("")
    : "<li>Yok</li>";

  const newItems = summary.new_peaks.length
    ? summary.new_peaks
        .map(
          (n) =>
            `<li><strong>${n.wavenumber_cm1} cm⁻¹</strong> (ALS: ${Number(n.intensity_als).toFixed(3)}, ${escapeHtml(n.strength || "-")})</li>`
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

  // Compare Gemini AI output
  renderAiSection(
    data.ai_interpretation,
    document.getElementById("compare-ai-content"),
    document.getElementById("compare-ai-badge"),
    "Karşılaştırma AI yorumu üretilmedi."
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
  if (history.length === 0) {
    chatMessagesEl.innerHTML =
      `<div class="chat-empty">Yukarıdaki hazır sorulardan birini seçin veya bu spektrum sonucu hakkında kendi sorunuzu yazın.</div>`;
    return;
  }

  chatMessagesEl.innerHTML = history
    .map((msg) => {
      if (msg.role === "user") {
        return `<div class="chat-bubble chat-bubble-user">${escapeHtml(msg.content)}</div>`;
      }
      return `<div class="chat-bubble chat-bubble-assistant">${renderSafeMarkdown(msg.content)}</div>`;
    })
    .join("");
  chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
}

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
  const history = chatHistoryByTab[activeTab];
  const priorHistory = history.slice();
  history.push({ role: "user", content: trimmed });
  renderChatMessages();

  chatInput.value = "";
  chatSendBtn.disabled = true;

  const activeAudience =
    activeTab === "compare" ? compareAudienceSelect.value : audienceSelect.value;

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
      throw new Error(payload.detail || `Sohbet hatası (HTTP ${resp.status})`);
    }
    if (payload.status === "api_error" || payload.status === "timeout") {
      chatErrorBanner.textContent =
        payload.note || "Gemini AI yanıtı alınamadı; lütfen tekrar deneyin.";
      chatErrorBanner.classList.remove("hidden");
    } else {
      const assistantText =
        payload.status === "ok" && payload.reply
          ? payload.reply
          : payload.note || "AI yanıtı şu anda üretilemedi.";
      history.push({ role: "assistant", content: assistantText });
      renderChatMessages();
    }
  } catch (err) {
    chatErrorBanner.textContent = err.message || "Sohbet isteği gönderilemedi.";
    chatErrorBanner.classList.remove("hidden");
  } finally {
    chatSendBtn.disabled = false;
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
  chatErrorBanner.classList.add("hidden");
  renderChatMessages();
});

function exportPeaksCsv() {
  if (!lastResult || !Array.isArray(lastResult.peaks) || lastResult.peaks.length === 0) {
    return;
  }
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
if (exportPeaksCsvBtn) {
  exportPeaksCsvBtn.addEventListener("click", exportPeaksCsv);
}

const printReportBtn = document.getElementById("print-report-btn");
if (printReportBtn) {
  printReportBtn.addEventListener("click", () => window.print());
}

const comparePrintBtn = document.getElementById("compare-print-btn");
if (comparePrintBtn) {
  comparePrintBtn.addEventListener("click", () => window.print());
}

checkApiHealth();
