// İleri FTIR Kemometri Çalışma Tezgahı (Dekonvolüsyon, Bant Oranı, A − kB Çıkarma, Toplu PCA)
(function (global) {
  "use strict";

  const RATIO_TEMPLATES = {
    carbonyl: { aMin: 1680, aMax: 1780, bMin: 2800, bMax: 3000, title: "Karbonil İndeksi" },
    hydroxyl: { aMin: 3100, aMax: 3650, bMin: 2800, bMax: 3000, title: "Hidroksil İndeksi" },
    aromatic: { aMin: 1580, aMax: 1630, bMin: 2800, bMax: 3000, title: "Aromatik / Alifatik" },
    sulfoxide: { aMin: 980, aMax: 1060, bMin: 2800, bMax: 3000, title: "Sülfoksit İndeksi" },
  };

  let lastDeconv = null;
  let lastRatio = null;
  let subtractCache = null;

  let batchFiles = [];
  let lastBatchResult = null;
  let pcaPubMode = false;
  let pcaShowGrid = true;

  function el(id) {
    return document.getElementById(id);
  }

  function exportProcessedXyCsv(analysis) {
    if (!analysis || !analysis.spectrum) return;
    const sp = analysis.spectrum;
    const wns = sp.wavenumbers_cm1 || [];
    const rawAbs = sp.raw_absorbance || [];
    const rawT = sp.raw_transmittance_pct || [];
    const base = sp.baseline || [];
    const als = sp.als_corrected || [];
    const d2 = sp.second_derivative || [];

    const headers = [
      "Dalga_Sayisi_cm-1",
      "Ham_Absorbans",
      "Ham_Gecirgenlik_%T",
      "Tahmini_Taban_Cizgisi",
      "Taban_Duzeltilmis_ALS",
      "2_Turev",
    ];
    const lines = [headers.join(",")];
    for (let i = 0; i < wns.length; i += 1) {
      lines.push(
        [
          wns[i] ?? "",
          rawAbs[i] ?? "",
          rawT[i] ?? "",
          base[i] ?? "",
          als[i] ?? "",
          d2[i] ?? "",
        ].join(",")
      );
    }
    const blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const baseName = (analysis.file_info?.filename || "ftir_spektrum").replace(/\.[^/.]+$/, "");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${baseName}_islenmis_xy.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(a.href);
  }

  /* ------------------ 1. Regional Peak Deconvolution ------------------ */
  function renderDeconvResults(res) {
    const app = global.LabApp;
    const wrap = el("deconv-results-wrap");
    if (!wrap || !res || !global.LabPlot) return;
    wrap.classList.remove("hidden");

    const pub = Boolean(app?.getFtirPubMode?.());
    const grid = app?.getFtirShowGrid ? app.getFtirShowGrid() : true;
    const pal = global.LabPlot.getPalette(pub);

    el("deconv-r2").textContent = Number(res.r2).toFixed(4);
    el("deconv-nrmse").textContent = `%${Number(res.nrmse_pct).toFixed(2)}`;
    el("deconv-comp-count").textContent = `${res.n_components} Bileşen (${res.profile})`;

    const compPalette = ["#0d9488", "#d97706", "#7c3aed", "#2563eb", "#db2777", "#65a30d"];
    const traces = [
      {
        x: res.x_fit,
        y: res.y_observed,
        type: "scatter",
        mode: "lines",
        name: "Gözlenen (Lokal Tabanlı)",
        line: { color: pal.primaryLine, width: 2.3 },
      },
      {
        x: res.x_fit,
        y: res.y_total_fit,
        type: "scatter",
        mode: "lines",
        name: "Toplam Uyum (Fit)",
        line: { color: pal.peakColor, width: 2.1, dash: "dash" },
      },
      ...(res.components || []).map((c, idx) => ({
        x: res.x_fit,
        y: c.curve,
        type: "scatter",
        mode: "lines",
        name: `B${c.id} (${c.center_cm1} cm⁻¹, %${c.area_pct})`,
        fill: "tozeroy",
        fillcolor: "rgba(13, 148, 136, 0.08)",
        line: { color: compPalette[idx % compPalette.length], width: 1.6 },
      })),
      {
        x: res.x_fit,
        y: res.y_residual,
        type: "scatter",
        mode: "lines",
        name: "Artık (Gözlenen − Fit)",
        yaxis: "y2",
        line: { color: pal.axisColor, width: 1.1, dash: "dot" },
      },
    ];

    global.LabPlot.render("deconv-plot", traces, {
      xTitle: "Dalga Sayısı (cm⁻¹)",
      yTitle: "Şiddet (Bölgesel)",
      reverseX: true,
      showGrid: grid,
      pubMode: pub,
      extraYAxis: { title: "Artık", color: pal.axisColor },
    });

    const tbody = el("deconv-table-body");
    if (tbody) {
      tbody.innerHTML = (res.components || [])
        .map(
          (c) => `
          <tr>
            <td class="mono"><strong>B${c.id}</strong></td>
            <td class="mono"><strong>${c.center_cm1}</strong></td>
            <td class="mono">${c.amplitude.toFixed(4)}</td>
            <td class="mono">${c.fwhm_cm1}</td>
            <td class="mono"><strong>%${c.area_pct.toFixed(2)}</strong></td>
            <td class="mono">${res.profile === "pseudo_voigt" ? `η=${c.eta_lorentz}` : res.profile}</td>
          </tr>
        `
        )
        .join("");
    }
  }

  async function runDeconvolution() {
    const app = global.LabApp;
    const analysis = app?.getLastFtirResult?.();
    if (!analysis) return;

    const errEl = el("deconv-error");
    const btn = el("deconv-run-btn");
    if (errEl) errEl.classList.add("hidden");
    if (btn) btn.disabled = true;

    const payload = {
      wavenumbers: analysis.spectrum.wavenumbers_cm1,
      intensities: analysis.spectrum.als_corrected,
      wn_min: Number(el("deconv-wn-min")?.value || 1550),
      wn_max: Number(el("deconv-wn-max")?.value || 1800),
      n_components: el("deconv-n-comp")?.value || "auto",
      profile: el("deconv-profile")?.value || "gaussian",
    };

    try {
      const resp = await app.fetchWithTimeout(`${app.API_BASE_URL}/analyze/ftir/deconvolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Dekonvolüsyon tamamlanamadı.");
      lastDeconv = data;
      renderDeconvResults(data);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || "Bölgesel ayrıştırma sırasında hata oluştu.";
        errEl.classList.remove("hidden");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function exportDeconvCsv() {
    if (!lastDeconv?.components?.length) return;
    const headers = ["Bilesen", "Merkez_cm-1", "Genlik", "FWHM_cm-1", "Alan", "Alan_%"];
    const rows = lastDeconv.components.map((c) =>
      [c.id, c.center_cm1, c.amplitude, c.fwhm_cm1, c.area, c.area_pct].join(",")
    );
    const blob = new Blob(["\uFEFF" + [headers.join(","), ...rows].join("\r\n")], {
      type: "text/csv;charset=utf-8;",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `ftir_dekonvolusyon_${lastDeconv.window_cm1.join("_")}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(a.href);
  }

  /* ------------------ 2. Band Area Integration & Index Ratio ------------------ */
  function renderBandRatioResults(res, analysis) {
    const app = global.LabApp;
    const wrap = el("ratio-results-wrap");
    if (!wrap || !res || !analysis || !global.LabPlot) return;
    wrap.classList.remove("hidden");

    const pub = Boolean(app?.getFtirPubMode?.());
    const grid = app?.getFtirShowGrid ? app.getFtirShowGrid() : true;
    const pal = global.LabPlot.getPalette(pub);

    el("ratio-val-main").textContent = res.ratio_a_to_b != null ? res.ratio_a_to_b.toFixed(3) : "—";
    el("ratio-peak-height").textContent =
      res.peak_height_ratio != null ? res.peak_height_ratio.toFixed(3) : "—";
    el("ratio-area-a").textContent = `${res.region_a.area.toFixed(3)} (Pik: ${res.region_a.peak_wn_cm1})`;
    el("ratio-area-b").textContent = `${res.region_b.area.toFixed(3)} (Pik: ${res.region_b.peak_wn_cm1})`;

    const ra = res.region_a;
    const rb = res.region_b;
    const traces = [
      {
        x: analysis.spectrum.wavenumbers_cm1,
        y: analysis.spectrum.als_corrected,
        type: "scatter",
        mode: "lines",
        name: "Spektrum (ALS)",
        line: { color: pal.primaryLine, width: 1.9 },
      },
      {
        x: ra.polygon_x,
        y: ra.polygon_y_base,
        type: "scatter",
        mode: "lines",
        name: "Bölge A Taban",
        line: { color: "#0d9488", width: 1, dash: "dot" },
        showlegend: false,
      },
      {
        x: ra.polygon_x,
        y: ra.polygon_y_top,
        type: "scatter",
        mode: "lines",
        name: `Bölge A (${ra.range_cm1[0]}–${ra.range_cm1[1]})`,
        fill: "tonexty",
        fillcolor: "rgba(13, 148, 136, 0.30)",
        line: { color: "#0d9488", width: 1.5 },
      },
      {
        x: rb.polygon_x,
        y: rb.polygon_y_base,
        type: "scatter",
        mode: "lines",
        name: "Bölge B Taban",
        line: { color: "#d97706", width: 1, dash: "dot" },
        showlegend: false,
      },
      {
        x: rb.polygon_x,
        y: rb.polygon_y_top,
        type: "scatter",
        mode: "lines",
        name: `Bölge B (${rb.range_cm1[0]}–${rb.range_cm1[1]})`,
        fill: "tonexty",
        fillcolor: "rgba(217, 119, 6, 0.28)",
        line: { color: "#d97706", width: 1.5 },
      },
    ];

    global.LabPlot.render("ratio-plot", traces, {
      xTitle: "Dalga Sayısı (cm⁻¹)",
      yTitle: "ALS Düzeltilmiş Şiddet",
      reverseX: true,
      showGrid: grid,
      pubMode: pub,
    });
  }

  async function runBandRatio() {
    const app = global.LabApp;
    const analysis = app?.getLastFtirResult?.();
    if (!analysis) return;

    const errEl = el("ratio-error");
    const btn = el("ratio-run-btn");
    if (errEl) errEl.classList.add("hidden");
    if (btn) btn.disabled = true;

    const payload = {
      wavenumbers: analysis.spectrum.wavenumbers_cm1,
      intensities: analysis.spectrum.als_corrected,
      a_min: Number(el("ratio-a-min")?.value || 1680),
      a_max: Number(el("ratio-a-max")?.value || 1780),
      b_min: Number(el("ratio-b-min")?.value || 2800),
      b_max: Number(el("ratio-b-max")?.value || 3000),
    };

    try {
      const resp = await app.fetchWithTimeout(`${app.API_BASE_URL}/analyze/ftir/band-ratio`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "İntegrasyon tamamlanamadı.");
      lastRatio = data;
      renderBandRatioResults(data, analysis);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || "Bant alanı hesabı sırasında hata oluştu.";
        errEl.classList.remove("hidden");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* ------------------ 3. Live A - k*B Spectral Subtraction ------------------ */
  async function fetchSubtractFromServer(files, sheetSelMap, kVal, autoOpt) {
    const app = global.LabApp;
    if (!app || !files || files.length < 2) return null;

    const fd = new FormData();
    fd.append("file_a", files[0]);
    fd.append("file_b", files[1]);
    fd.append("factor_k", String(kVal));
    fd.append("auto_optimize", autoOpt ? "true" : "false");
    if (sheetSelMap?.[0]) fd.append("sheet_a", sheetSelMap[0]);
    if (sheetSelMap?.[1]) fd.append("sheet_b", sheetSelMap[1]);

    const resp = await app.fetchWithTimeout(`${app.API_BASE_URL}/analyze/ftir/subtract`, {
      method: "POST",
      body: fd,
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Çıkarma işlemi başarısız.");
    subtractCache = data;
    return data;
  }

  function renderLocalScaledSubtract(kFactor) {
    if (!subtractCache || !global.LabPlot) return null;
    const k = Number(kFactor);
    const diff = subtractCache.spec_a.map((va, i) => Number(va) - k * Number(subtractCache.spec_b[i] || 0));
    const app = global.LabApp;
    const pub = Boolean(app?.getComparePubMode?.());
    const grid = app?.getCompareShowGrid ? app.getCompareShowGrid() : true;
    const invertY = Boolean(app?.getCompareInvertY?.());
    const pal = global.LabPlot.getPalette(pub);

    const wn = subtractCache.wavenumbers_cm1;
    const zoom = app?.getCompareZoom?.() || "full";
    let xRange = null;
    const minW = Math.min(...wn);
    const maxW = Math.max(...wn);
    if (zoom === "functional") xRange = [Math.min(4000, maxW), 1500];
    if (zoom === "fingerprint") xRange = [1500, minW];

    const traces = [
      {
        x: wn,
        y: subtractCache.spec_a,
        type: "scatter",
        mode: "lines",
        name: `A: ${subtractCache.file_a.filename}`,
        line: { color: pal.seriesColors[0], width: 1.5, dash: "dot" },
        opacity: 0.65,
      },
      {
        x: wn,
        y: subtractCache.spec_b.map((vb) => Number(vb) * k),
        type: "scatter",
        mode: "lines",
        name: `${k.toFixed(2)} × B: ${subtractCache.file_b.filename}`,
        line: { color: pal.seriesColors[1], width: 1.5, dash: "dot" },
        opacity: 0.65,
      },
      {
        x: wn,
        y: diff.map((v) => (v > 0 ? v : 0)),
        type: "scatter",
        mode: "lines",
        name: `Net Pozitif (A − ${k.toFixed(2)}B ≥ 0)`,
        fill: "tozeroy",
        fillcolor: "rgba(16, 185, 129, 0.22)",
        line: { color: "#0d9488", width: pub ? 2.3 : 2.1 },
      },
      {
        x: wn,
        y: diff.map((v) => (v < 0 ? v : 0)),
        type: "scatter",
        mode: "lines",
        name: `Negatif Kalıntı (A − ${k.toFixed(2)}B < 0)`,
        fill: "tozeroy",
        fillcolor: "rgba(239, 68, 68, 0.18)",
        line: { color: "#dc2626", width: 1.8 },
      },
    ];

    global.LabPlot.render("compare-plot", traces, {
      xTitle: "Dalga Sayısı (cm⁻¹)",
      yTitle: `A − ${k.toFixed(2)} · B Fark Absorbansı`,
      reverseX: true,
      xRange,
      invertY,
      showGrid: grid,
      pubMode: pub,
    });
    const badge = el("compare-coord-badge");
    if (badge) {
      badge.textContent = "X: — cm⁻¹  |  Y: —";
      global.LabPlot.attachCoordReadout("compare-plot", badge, "cm⁻¹");
    }
    return diff;
  }

  /* ------------------ 4. Batch PCA (4-50 Samples) ------------------ */
  function setBatchFiles(fileList) {
    const app = global.LabApp;
    const maxFiles = app?.MAX_BATCH_FILES || 50;
    batchFiles = app?.mergeUniqueFilesSorted
      ? app.mergeUniqueFilesSorted([], fileList, maxFiles).files
      : Array.from(fileList || []).slice(0, maxFiles);
    const chips = el("batch-file-chips");
    const label = el("batch-selected-label");
    const btn = el("batch-run-btn");
    const clearBtn = el("batch-clear-btn");
    const err = el("batch-error-banner");
    err?.classList.add("hidden");

    if (!batchFiles.length) {
      if (app?.renderQueueChips) {
        app.renderQueueChips(chips, [], null);
      } else if (chips) {
        chips.classList.add("hidden");
        chips.innerHTML = "";
      }
      if (label) label.textContent = `4 ila ${maxFiles} spektrum seçin (en fazla 30 MB toplam).`;
      if (btn) btn.disabled = true;
      clearBtn?.classList.add("hidden");
      return;
    }
    clearBtn?.classList.remove("hidden");

    if (app?.renderQueueChips) {
      app.renderQueueChips(chips, batchFiles, (removeIdx) => {
        setBatchFiles(batchFiles.filter((_, idx) => idx !== removeIdx));
      });
    } else if (chips) {
      const esc = app?.escapeHtml || ((x) => String(x));
      chips.innerHTML = batchFiles
        .map((f, i) => `<span class="file-chip">${i + 1}. ${esc(f.name)}</span>`)
        .join("");
      chips.classList.remove("hidden");
    }

    const totalKb = batchFiles.reduce((acc, f) => acc + f.size, 0) / 1024;
    if (batchFiles.length < 4) {
      if (label) {
        label.textContent = `PCA için en az 4 dosya gerekir (şu an ${batchFiles.length} seçili • ${totalKb.toFixed(1)} KB).`;
      }
      if (btn) btn.disabled = true;
    } else {
      if (label) label.textContent = `${batchFiles.length} spektrum analiz için hazır (${totalKb.toFixed(1)} KB toplam).`;
      if (btn) btn.disabled = false;
    }
  }

  function addBatchFiles(fileList) {
    const app = global.LabApp;
    const maxFiles = app?.MAX_BATCH_FILES || 50;
    const merged = app?.mergeUniqueFilesSorted
      ? app.mergeUniqueFilesSorted(batchFiles, fileList, maxFiles).files
      : [...batchFiles, ...Array.from(fileList || [])].slice(0, maxFiles);
    setBatchFiles(merged);
    const errMsg = app?.validateUploadSelection?.(merged, maxFiles);
    const err = el("batch-error-banner");
    if (err && errMsg) {
      err.textContent = errMsg;
      err.classList.remove("hidden");
    }
  }

  function renderBatchPcaPlots() {
    if (!lastBatchResult || !global.LabPlot) return;
    const res = lastBatchResult;
    const pal = global.LabPlot.getPalette(pcaPubMode);
    const trClass = global.LabApp?.translateChemClass || ((x) => x || "-");

    // 1. Score Plot (PC1 vs PC2)
    const normals = res.samples.filter((s) => !s.is_outlier);
    const outliers = res.samples.filter((s) => s.is_outlier);
    const scoreTraces = [];
    const byClass = {};
    normals.forEach((s) => {
      const key = trClass(s.predicted_superclass) || "Örnek";
      if (!byClass[key]) byClass[key] = [];
      byClass[key].push(s);
    });
    Object.entries(byClass).forEach(([clsLabel, items], idx) => {
      scoreTraces.push({
        x: items.map((s) => s.pc1),
        y: items.map((s) => s.pc2),
        type: "scatter",
        mode: "markers+text",
        name: clsLabel,
        text: items.map((s) => `#${s.index}`),
        textposition: "top center",
        hovertext: items.map((s) => `${s.filename}<br>PC1: ${s.pc1} | PC2: ${s.pc2}<br>SNR: ${s.snr}`),
        hoverinfo: "text",
        marker: { color: pal.seriesColors[idx % pal.seriesColors.length], size: 11 },
      });
    });
    if (outliers.length) {
      scoreTraces.push({
        x: outliers.map((s) => s.pc1),
        y: outliers.map((s) => s.pc2),
        type: "scatter",
        mode: "markers+text",
        name: "Aykırı Numune",
        text: outliers.map((s) => `★ #${s.index}`),
        textposition: "top center",
        hovertext: outliers.map((s) => `Aykırı: ${s.filename}<br>PC Mesafe: ${s.distance_pc}`),
        hoverinfo: "text",
        marker: { color: "#dc2626", size: 14, symbol: "star" },
      });
    }

    const v1 = res.explained_variance_pct?.[0] ?? 0;
    const v2 = res.explained_variance_pct?.[1] ?? 0;
    global.LabPlot.render("batch-scores-plot", scoreTraces, {
      xTitle: `PC1 (%${v1})`,
      yTitle: `PC2 (%${v2})`,
      showGrid: pcaShowGrid,
      pubMode: pcaPubMode,
    });

    // 2. Loading Plot (PC1 & PC2 loadings across cm^-1)
    const loadTraces = [
      {
        x: res.wavenumbers_cm1,
        y: res.pc1_loading,
        type: "scatter",
        mode: "lines",
        name: `PC1 Yükleme (%${v1})`,
        line: { color: pal.primaryLine, width: 2.0 },
      },
      {
        x: res.wavenumbers_cm1,
        y: res.pc2_loading,
        type: "scatter",
        mode: "lines",
        name: `PC2 Yükleme (%${v2})`,
        line: { color: pal.secondaryLine, width: 1.7, dash: "dash" },
      },
    ];
    global.LabPlot.render("batch-loadings-plot", loadTraces, {
      xTitle: "Dalga Sayısı (cm⁻¹)",
      yTitle: "PCA Yükleme Katsayısı",
      reverseX: true,
      showGrid: pcaShowGrid,
      pubMode: pcaPubMode,
    });
  }

  function renderBatchPcaResults(res) {
    const app = global.LabApp;
    const esc = app?.escapeHtml || ((x) => String(x));
    const trClass = app?.translateChemClass || ((x) => x || "-");
    const section = el("batch-results-section");
    if (!section) return;
    section.classList.remove("hidden");

    const sm = res.summary || {};
    const avgSnr =
      res.samples?.length
        ? (res.samples.reduce((acc, s) => acc + Number(s.snr || 0), 0) / res.samples.length).toFixed(1)
        : "-";
    el("batch-kpi-1").textContent = `${sm.n_samples || res.n_samples} Numune`;
    el("batch-kpi-1-sub").textContent = `${res.shared_range_cm1[0]}–${res.shared_range_cm1[1]} cm⁻¹ ortak`;
    el("batch-kpi-2").textContent = `%${sm.cum_var_2pc_pct ?? 0}`;
    el("batch-kpi-2-sub").textContent = `PC1 %${sm.pc1_var_pct} • PC2 %${sm.pc2_var_pct}`;
    el("batch-kpi-3").textContent = `${sm.n_outliers ?? 0} Aykırı`;
    el("batch-kpi-3-sub").textContent = sm.n_outliers > 0 ? "Spektral sapma tespit edildi" : "Grup içi uyumlu dağılım";
    el("batch-kpi-4").textContent = `SNR ${avgSnr}`;
    el("batch-kpi-4-sub").textContent = "Ortalama sinyal kalitesi";

    renderBatchPcaPlots();

    const tbody = el("batch-table-body");
    if (tbody) {
      tbody.innerHTML = res.samples
        .map(
          (s) => `
          <tr>
            <td class="mono"><strong>#${s.index}</strong></td>
            <td><strong>${esc(s.filename)}</strong></td>
            <td class="mono">${s.pc1.toFixed(3)}</td>
            <td class="mono">${s.pc2.toFixed(3)}</td>
            <td class="mono">${s.snr} (${esc(s.snr_quality)})</td>
            <td><span class="class-pill">${esc(trClass(s.predicted_superclass))}</span></td>
            <td>${s.is_outlier ? '<span class="tag-boundary">Aykırı</span>' : "Normal"}</td>
          </tr>
        `
        )
        .join("");
    }

    const thesisBtn = el("batch-copy-thesis-btn");
    if (thesisBtn) thesisBtn.dataset.defaultLabel = "Tez Özetini Kopyala";
    app?.renderAiSection?.(
      res.ai_interpretation,
      el("batch-ai-content"),
      el("batch-ai-badge"),
      "Yapay zeka yorumu kapatıldı; PCA skor ve yükleme sonuçları gösteriliyor.",
      el("batch-copy-ai-btn"),
      thesisBtn
    );

    section.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function runBatchPca() {
    const app = global.LabApp;
    if (!app || batchFiles.length < 4) return;
    const errEl = el("batch-error-banner");
    const stepEl = el("batch-loading-banner");
    const btn = el("batch-run-btn");
    errEl?.classList.add("hidden");
    const timers = app.startStepper(stepEl);
    if (btn) btn.disabled = true;

    const fd = new FormData();
    batchFiles.forEach((f) => fd.append("files", f));
    fd.append("sample_note", el("batch-sample-note")?.value || "");
    fd.append("audience_mode", app.getSharedAudienceMode?.() || "student");
    fd.append("use_ai", el("batch-use-ai")?.checked ? "true" : "false");
    fd.append("lang", global.LabI18n?.getLang?.() || "tr");

    try {
      const resp = await app.fetchWithTimeout(
        `${app.API_BASE_URL}/analyze/ftir/batch-pca`,
        { method: "POST", body: fd },
        90000,
        { onRetry: (msg) => app.setStepperRetryMessage?.(stepEl, msg) }
      );
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Toplu PCA analizi tamamlanamadı.");
      app.markSystemReady?.();
      lastBatchResult = data;
      renderBatchPcaResults(data);
      if (app.setBatchPcaResult) app.setBatchPcaResult(data);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || "Toplu PCA sırasında hata oluştu.";
        errEl.classList.remove("hidden");
      }
    } finally {
      app.stopStepper(stepEl, timers);
      if (btn) btn.disabled = false;
    }
  }

  function exportBatchPcaCsv() {
    if (!lastBatchResult?.samples?.length) return;
    const headers = ["Sira", "Dosya", "PC1", "PC2", "PC3", "SNR", "Kalite", "Sinif", "Aykiri"];
    const rows = lastBatchResult.samples.map((s) =>
      [
        s.index,
        `"${String(s.filename).replace(/"/g, '""')}"`,
        s.pc1,
        s.pc2,
        s.pc3,
        s.snr,
        s.snr_quality,
        s.predicted_superclass || "-",
        s.is_outlier ? "Evet" : "Hayir",
      ].join(",")
    );
    const blob = new Blob(["\uFEFF" + [headers.join(","), ...rows].join("\r\n")], {
      type: "text/csv;charset=utf-8;",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `ftir_toplu_pca_${lastBatchResult.n_samples}_numune.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(a.href);
  }

  function wireWorkbench() {
    // Processed X-Y CSV export & Save to Custom Library triggers
    el("export-processed-xy-btn")?.addEventListener("click", () => {
      exportProcessedXyCsv(global.LabApp?.getLastFtirResult?.());
    });
    el("save-to-custom-lib-btn")?.addEventListener("click", () => {
      const res = global.LabApp?.getLastFtirResult?.();
      if (res && global.LabCustomLibrary) global.LabCustomLibrary.openDrawer(res);
    });

    // Workbench tabs inside FTIR advanced card (Deconv vs Band Ratio)
    document.querySelectorAll("[data-adv-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.advTab;
        document.querySelectorAll("[data-adv-tab]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        el("adv-pane-deconv")?.classList.toggle("hidden", target !== "deconv");
        el("adv-pane-ratio")?.classList.toggle("hidden", target !== "ratio");
      });
    });

    el("deconv-run-btn")?.addEventListener("click", runDeconvolution);
    el("deconv-csv-btn")?.addEventListener("click", exportDeconvCsv);
    el("ratio-run-btn")?.addEventListener("click", runBandRatio);

    document.querySelectorAll("[data-ratio-tpl]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tpl = RATIO_TEMPLATES[btn.dataset.ratioTpl];
        if (!tpl) return;
        if (el("ratio-a-min")) el("ratio-a-min").value = tpl.aMin;
        if (el("ratio-a-max")) el("ratio-a-max").value = tpl.aMax;
        if (el("ratio-b-min")) el("ratio-b-min").value = tpl.bMin;
        if (el("ratio-b-max")) el("ratio-b-max").value = tpl.bMax;
        runBandRatio();
      });
    });

    // Batch PCA file drop & run
    const bdz = el("batch-drop-zone");
    const bfi = el("batch-file-input");
    if (bdz && bfi) {
      bdz.addEventListener("click", () => bfi.click());
      bdz.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          bfi.click();
        }
      });
      bfi.addEventListener("change", () => {
        if (bfi.files?.length) {
          addBatchFiles(bfi.files);
          bfi.value = "";
        }
      });
      bdz.addEventListener("dragover", (e) => {
        e.preventDefault();
        bdz.classList.add("drag-over");
      });
      bdz.addEventListener("dragleave", () => bdz.classList.remove("drag-over"));
      bdz.addEventListener("drop", (e) => {
        e.preventDefault();
        bdz.classList.remove("drag-over");
        if (e.dataTransfer.files?.length) addBatchFiles(e.dataTransfer.files);
      });
    }

    el("batch-add-btn")?.addEventListener("click", () => bfi?.click());
    el("batch-clear-btn")?.addEventListener("click", () => {
      if (bfi) bfi.value = "";
      setBatchFiles([]);
    });
    el("batch-run-btn")?.addEventListener("click", runBatchPca);
    el("batch-csv-btn")?.addEventListener("click", exportBatchPcaCsv);
    el("batch-print-btn")?.addEventListener("click", () => window.print());
    el("batch-grid-btn")?.addEventListener("click", (e) => {
      pcaShowGrid = !pcaShowGrid;
      e.currentTarget.setAttribute("aria-pressed", pcaShowGrid ? "true" : "false");
      e.currentTarget.classList.toggle("active", pcaShowGrid);
      renderBatchPcaPlots();
    });
    el("batch-pub-btn")?.addEventListener("click", (e) => {
      pcaPubMode = !pcaPubMode;
      e.currentTarget.setAttribute("aria-pressed", pcaPubMode ? "true" : "false");
      e.currentTarget.classList.toggle("active", pcaPubMode);
      renderBatchPcaPlots();
    });
    el("batch-scores-png-btn")?.addEventListener("click", () =>
      global.LabPlot?.downloadImage("batch-scores-plot", "png", "ftir_pca_skorlar")
    );
    el("batch-scores-svg-btn")?.addEventListener("click", () =>
      global.LabPlot?.downloadImage("batch-scores-plot", "svg", "ftir_pca_skorlar")
    );
    el("batch-loadings-png-btn")?.addEventListener("click", () =>
      global.LabPlot?.downloadImage("batch-loadings-plot", "png", "ftir_pca_yuklemeler")
    );
    el("batch-loadings-svg-btn")?.addEventListener("click", () =>
      global.LabPlot?.downloadImage("batch-loadings-plot", "svg", "ftir_pca_yuklemeler")
    );
  }

  document.addEventListener("DOMContentLoaded", wireWorkbench);

  global.LabWorkbench = {
    resetSingleTools: () => {
      lastDeconv = null;
      lastRatio = null;
      el("deconv-results-wrap")?.classList.add("hidden");
      el("ratio-results-wrap")?.classList.add("hidden");
      el("deconv-error")?.classList.add("hidden");
      el("ratio-error")?.classList.add("hidden");
    },
    redrawSingleTools: () => {
      if (lastDeconv) renderDeconvResults(lastDeconv);
      const res = global.LabApp?.getLastFtirResult?.();
      if (lastRatio && res) renderBandRatioResults(lastRatio, res);
    },
    fetchSubtractFromServer,
    renderLocalScaledSubtract,
    clearSubtractCache: () => {
      subtractCache = null;
    },
    getSubtractCache: () => subtractCache,
    getBatchPcaResult: () => lastBatchResult,
    redrawBatchPca: renderBatchPcaPlots,
    setBatchFiles,
  };
})(window);
