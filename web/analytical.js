// UV-Vis/Tauc, XRD, TGA/DSC ve HPLC/GC analiz modülleri denetleyicisi
(function (global) {
  "use strict";

  const MODULES = {
    uvvis: {
      prefix: "uvvis",
      endpoint: "/analyze/uvvis",
      label: "UV-Vis & Tauc",
      xUnit: "nm",
      csvSuffix: "uvvis_pikler",
      csvHeaders: ["Dalga Boyu (nm)", "Absorbans", "Gecirgenlik (%T)", "Bagil Guc (%)", "Spektral Bolge"],
      csvRow: (p) => [p.wavelength_nm, p.absorbance, p.transmittance_pct, p.relative_strength_pct, p.region],
    },
    xrd: {
      prefix: "xrd",
      endpoint: "/analyze/xrd",
      label: "XRD Difraksiyon",
      xUnit: "°",
      csvSuffix: "xrd_pikler",
      csvHeaders: ["2Theta (deg)", "Duzeltilmis Siddet", "Bagil Siddet (%)", "Bragg d (A)", "FWHM (deg)", "Kristalit D (nm)"],
      csvRow: (p) => [p.two_theta_deg, p.intensity_corrected, p.relative_intensity_pct, p.d_spacing_a, p.fwhm_deg, p.crystallite_nm],
    },
    tga: {
      prefix: "tga",
      endpoint: "/analyze/tga",
      label: "TGA / DSC",
      xUnit: "°C",
      csvSuffix: "termal_olaylar",
      csvHeadersTga: ["Basamak", "Baslangic (°C)", "Maks. DTG (°C)", "Bitis (°C)", "Kutle Kaybi (%)", "Kalan Kutle (%)", "DTG Pik (%/°C)"],
      csvRowTga: (s) => [s.step_no, s.t_onset_c, s.t_max_dtg_c, s.t_endset_c, s.mass_loss_pct, s.remaining_mass_pct, s.dtg_peak_pct_per_c],
      csvHeadersDsc: ["Pik Sicakligi (°C)", "Termal Olay Yonu", "Siddet", "Bagil Guc (%)"],
      csvRowDsc: (p) => [p.t_peak_c, p.direction, p.intensity, p.rel_strength_pct],
    },
    chromatography: {
      prefix: "chrom",
      endpoint: "/analyze/chromatography",
      label: "HPLC / GC",
      xUnit: "dk",
      csvSuffix: "kromatografi_pikler",
      csvHeaders: ["Pik #", "Rt (dk)", "Baslangic", "Bitis", "Yukseklik", "Alan", "Alan (%)", "W0.5", "Plaka (N)", "Rs"],
      csvRow: (p) => [p.peak_no, p.rt_peak, p.rt_start, p.rt_end, p.height, p.area, p.area_pct, p.w05, p.plates_n, p.resolution_prev ?? "-"],
    },
  };

  const state = {
    uvvis: { file: null, result: null, view: "absorbance", pubMode: false, showGrid: true },
    xrd: { file: null, result: null, view: "corrected", pubMode: false, showGrid: true, selectedPhaseId: null },
    tga: { file: null, result: null, view: "combined", pubMode: false, showGrid: true },
    chromatography: { file: null, result: null, view: "corrected", pubMode: false, showGrid: true },
  };

  function el(id) {
    return document.getElementById(id);
  }

  function formatCoordPlaceholder(prefix, suffix) {
    const badge = el(`${prefix}-coord-badge`);
    if (badge) badge.textContent = `X: — ${suffix}  |  Y: —`;
  }

  function setModuleFile(modKey, file) {
    const pfx = MODULES[modKey].prefix;
    state[modKey].file = file;
    const extMatch = (file.name || "").match(/\.([^.]+)$/);
    const ext = extMatch ? extMatch[1].toUpperCase() : "DOSYA";
    const extEl = el(`${pfx}-file-ext`);
    const nameEl = el(`${pfx}-file-name`);
    const subEl = el(`${pfx}-file-sub`);
    const emptyEl = el(`${pfx}-drop-empty`);
    const cardEl = el(`${pfx}-file-card`);
    const btn = el(`${pfx}-analyze-btn`);
    const err = el(`${pfx}-error-banner`);

    if (extEl) extEl.textContent = ext;
    if (nameEl) nameEl.textContent = file.name;
    if (subEl) subEl.textContent = `${(file.size / 1024).toFixed(1)} KB • Analiz için hazır`;
    if (emptyEl) emptyEl.classList.add("hidden");
    if (cardEl) cardEl.classList.remove("hidden");
    if (btn) btn.disabled = false;
    if (err) err.classList.add("hidden");

    if (global.LabApp && typeof global.LabApp.inspectExcelSheetsForSelect === "function") {
      global.LabApp.inspectExcelSheetsForSelect(
        file,
        el(`${pfx}-sheet-wrap`),
        el(`${pfx}-sheet-select`)
      );
    }
  }

  function buildFormPayload(modKey) {
    const app = global.LabApp;
    const pfx = MODULES[modKey].prefix;
    const st = state[modKey];
    const fd = new FormData();
    fd.append("file", st.file);
    fd.append("sample_note", el(`${pfx}-sample-note`)?.value || "");
    fd.append("audience_mode", app.getSharedAudienceMode());
    fd.append("use_ai", el(`${pfx}-use-ai`)?.checked ? "true" : "false");

    const sheetWrap = el(`${pfx}-sheet-wrap`);
    const sheetSel = el(`${pfx}-sheet-select`);
    if (sheetWrap && !sheetWrap.classList.contains("hidden") && sheetSel && sheetSel.value) {
      fd.append("sheet_name", sheetSel.value);
    }

    if (modKey === "uvvis") {
      fd.append("transition_type", el("uvvis-transition")?.value || "direct");
    } else if (modKey === "xrd") {
      fd.append("anode", el("xrd-anode")?.value || "Cu");
      fd.append("shape_factor_k", el("xrd-k-factor")?.value || "0.9");
      fd.append("peak_sensitivity", el("xrd-sensitivity")?.value || "medium");
    } else if (modKey === "tga") {
      fd.append("mode", el("tga-mode")?.value || "tga");
    } else if (modKey === "chromatography") {
      fd.append("peak_sensitivity", el("chrom-sensitivity")?.value || "medium");
    }
    return fd;
  }

  async function runModuleAnalysis(modKey) {
    const app = global.LabApp;
    const cfg = MODULES[modKey];
    const pfx = cfg.prefix;
    const st = state[modKey];
    if (!st.file || !app) return;

    const errEl = el(`${pfx}-error-banner`);
    const stepEl = el(`${pfx}-loading-banner`);
    const btn = el(`${pfx}-analyze-btn`);
    if (errEl) errEl.classList.add("hidden");
    const timers = app.startStepper(stepEl);
    if (btn) btn.disabled = true;

    try {
      const resp = await app.fetchWithTimeout(`${app.API_BASE_URL}${cfg.endpoint}`, {
        method: "POST",
        body: buildFormPayload(modKey),
      });
      const payload = await resp.json();
      if (!resp.ok) {
        throw new Error(payload.detail || `İşlem başarısız (Kod: ${resp.status})`);
      }
      app.markSystemReady();
      st.result = payload;
      renderModuleResult(modKey, payload);
      app.setModuleResult(modKey, payload);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || "Analiz sırasında beklenmeyen bir hata oluştu.";
        errEl.classList.remove("hidden");
      }
    } finally {
      app.stopStepper(stepEl, timers);
      if (btn) btn.disabled = false;
    }
  }

  /* ------------------ Plot Renderers ------------------ */
  function renderUvvisPlot() {
    const st = state.uvvis;
    const data = st.result;
    if (!data || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);
    const sp = data.spectrum;
    const plotId = "uvvis-plot";

    let traces = [];
    let xTitle = "Dalga Boyu (nm)";
    let yTitle = "Absorbans";
    let coordUnit = "nm";

    if (st.view === "tauc") {
      const transType = el("uvvis-transition")?.value || data.tauc?.transition_type || "direct";
      const isDirect = transType === "direct";
      const yTauc = isDirect ? sp.tauc_direct_y : sp.tauc_indirect_y;
      const fit = isDirect ? data.tauc.direct : data.tauc.indirect;
      xTitle = "Foton Enerjisi hν (eV)";
      yTitle = isDirect ? "(αhν)² (Doğrudan Geçiş)" : "(αhν)¹/² (Dolaylı Geçiş)";
      coordUnit = "eV";

      traces.push({
        x: sp.tauc_hv_ev,
        y: yTauc,
        type: "scatter",
        mode: "lines",
        name: "Tauc Eğrisi",
        line: { color: pal.primaryLine, width: st.pubMode ? 2.3 : 2.1 },
      });
      if (fit && fit.fit_x && fit.fit_x.length === 2) {
        traces.push({
          x: fit.fit_x,
          y: fit.fit_y,
          type: "scatter",
          mode: "lines+markers",
          name: `Doğrusal Teğet (Eg = ${fit.eg_ev} eV)`,
          line: { color: pal.peakColor, width: 2.2, dash: "dash" },
          marker: { color: pal.peakColor, size: 7 },
        });
      }
    } else if (st.view === "transmittance") {
      yTitle = "Geçirgenlik (%T)";
      traces.push({
        x: sp.wavelengths_nm,
        y: sp.transmittance_pct,
        type: "scatter",
        mode: "lines",
        name: "% Geçirgenlik",
        line: { color: pal.primaryLine, width: st.pubMode ? 2.3 : 2.1 },
      });
      if (data.peaks?.length) {
        traces.push({
          x: data.peaks.slice(0, 8).map((p) => p.wavelength_nm),
          y: data.peaks.slice(0, 8).map((p) => p.transmittance_pct),
          type: "scatter",
          mode: "markers+text",
          name: "Pikler",
          text: data.peaks.slice(0, 8).map((p) => `${p.wavelength_nm}`),
          textposition: "bottom center",
          textfont: { size: 10, color: pal.peakTextColor },
          marker: { color: pal.peakColor, size: 7, symbol: "diamond" },
        });
      }
    } else {
      traces.push({
        x: sp.wavelengths_nm,
        y: sp.absorbance,
        type: "scatter",
        mode: "lines",
        name: "UV-Vis Absorbans",
        line: { color: pal.primaryLine, width: st.pubMode ? 2.3 : 2.1 },
      });
      if (data.peaks?.length) {
        const topPks = data.peaks.slice(0, 8);
        traces.push({
          x: topPks.map((p) => p.wavelength_nm),
          y: topPks.map((p) => p.absorbance),
          type: "scatter",
          mode: "markers+text",
          name: "λmax Pikleri",
          text: topPks.map((p) => `${p.wavelength_nm} nm`),
          textposition: "top center",
          textfont: { size: 10.5, color: pal.peakTextColor },
          marker: { color: pal.peakColor, size: 7, symbol: "diamond" },
        });
      }
    }

    global.LabPlot.render(plotId, traces, {
      xTitle,
      yTitle,
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });
    formatCoordPlaceholder("uvvis", coordUnit);
    global.LabPlot.attachCoordReadout(plotId, el("uvvis-coord-badge"), coordUnit);
  }

  function renderXrdPlot() {
    const st = state.xrd;
    const data = st.result;
    if (!data || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);
    const sp = data.spectrum;
    const plotId = "xrd-plot";

    const yCurve = st.view === "raw" ? sp.intensity_raw : sp.intensity_corrected;
    const traces = [
      {
        x: sp.two_theta_deg,
        y: yCurve,
        type: "scatter",
        mode: "lines",
        name: st.view === "raw" ? "Ham Difraktogram" : "Arka Plan Düzeltilmiş Şiddet",
        line: { color: pal.primaryLine, width: st.pubMode ? 2.2 : 2.0 },
      },
    ];
    if (st.view === "raw") {
      traces.push({
        x: sp.two_theta_deg,
        y: sp.baseline,
        type: "scatter",
        mode: "lines",
        name: "Tahmini Amorf Arka Plan",
        line: { color: pal.secondaryLine, width: 1.5, dash: "dash" },
      });
    }
    if (data.peaks?.length) {
      const strong = [...data.peaks]
        .sort((a, b) => b.relative_intensity_pct - a.relative_intensity_pct)
        .slice(0, 12);
      traces.push({
        x: strong.map((p) => p.two_theta_deg),
        y: strong.map((p) => (st.view === "raw" ? p.intensity : p.intensity_corrected)),
        type: "scatter",
        mode: "markers+text",
        name: "Bragg Pikleri",
        text: strong.map((p) => `${p.two_theta_deg.toFixed(1)}°`),
        textposition: "top center",
        textfont: { size: 10, color: pal.peakTextColor },
        marker: { color: pal.peakColor, size: 7, symbol: "triangle-up" },
      });
    }

    if (st.selectedPhaseId && Array.isArray(data.phase_matches)) {
      const selPhase = data.phase_matches.find((ph) => ph.phase_id === st.selectedPhaseId);
      if (selPhase && Array.isArray(selPhase.stick_2theta) && selPhase.stick_2theta.length) {
        const yMaxScale = Math.max(...yCurve.map((v) => Number(v) || 0), 1) * 0.85;
        const stickX = [];
        const stickY = [];
        const stickText = [];
        for (let i = 0; i < selPhase.stick_2theta.length; i += 1) {
          const tt = selPhase.stick_2theta[i];
          const relI = Number(selPhase.stick_intensity[i] || 0);
          const hkl = selPhase.stick_hkl?.[i] || "";
          stickX.push(tt, tt, null);
          stickY.push(0, (relI / 100.0) * yMaxScale, null);
          stickText.push("", `${selPhase.phase_name} ${hkl} (${tt}° / %${relI})`, "");
        }
        traces.push({
          x: stickX,
          y: stickY,
          type: "scatter",
          mode: "lines",
          name: `Referans Faz: ${selPhase.phase_name}`,
          text: stickText,
          hoverinfo: "text",
          line: { color: pal.secondaryLine, width: 2.2, dash: "solid" },
        });
      }
    }

    global.LabPlot.render(plotId, traces, {
      xTitle: "2θ (Derece)",
      yTitle: "Şiddet (a.u.)",
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });
    formatCoordPlaceholder("xrd", "°");
    global.LabPlot.attachCoordReadout(plotId, el("xrd-coord-badge"), "°");
  }

  function renderTgaPlot() {
    const st = state.tga;
    const data = st.result;
    if (!data || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);
    const sp = data.spectrum;
    const plotId = "tga-plot";

    if (data.mode === "dsc") {
      const traces = [
        {
          x: sp.temperature_c,
          y: sp.heat_flow,
          type: "scatter",
          mode: "lines",
          name: "DSC Isı Akışı",
          line: { color: pal.primaryLine, width: st.pubMode ? 2.3 : 2.1 },
        },
        {
          x: sp.temperature_c,
          y: sp.baseline,
          type: "scatter",
          mode: "lines",
          name: "Referans Çizgisi",
          line: { color: pal.secondaryLine, width: 1.4, dash: "dash" },
        },
      ];
      global.LabPlot.render(plotId, traces, {
        xTitle: "Sıcaklık (°C)",
        yTitle: "Isı Akışı (mW veya a.u.)",
        showGrid: st.showGrid,
        pubMode: st.pubMode,
      });
    } else {
      const traces = [
        {
          x: sp.temperature_c,
          y: sp.mass_pct,
          type: "scatter",
          mode: "lines",
          name: "TGA Kütle (%)",
          line: { color: pal.primaryLine, width: st.pubMode ? 2.3 : 2.1 },
        },
        {
          x: sp.temperature_c,
          y: sp.dtg_pct_per_c,
          type: "scatter",
          mode: "lines",
          name: "DTG (dm/dT)",
          yaxis: "y2",
          line: { color: pal.peakColor, width: 1.7, dash: "dot" },
        },
      ];
      global.LabPlot.render(plotId, traces, {
        xTitle: "Sıcaklık (°C)",
        yTitle: "Kalan Kütle (%)",
        showGrid: st.showGrid,
        pubMode: st.pubMode,
        extraYAxis: { title: "DTG (%/°C)", color: pal.peakColor },
      });
    }
    formatCoordPlaceholder("tga", "°C");
    global.LabPlot.attachCoordReadout(plotId, el("tga-coord-badge"), "°C");
  }

  function renderChromPlot() {
    const st = state.chromatography;
    const data = st.result;
    if (!data || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);
    const sp = data.spectrum;
    const plotId = "chrom-plot";

    const yCurve = st.view === "raw" ? sp.signal_raw : sp.signal_corrected;
    const traces = [
      {
        x: sp.retention_time,
        y: yCurve,
        type: "scatter",
        mode: "lines",
        name: st.view === "raw" ? "Ham Kromatogram" : "Taban Düzeltilmiş Sinyal",
        fill: st.view === "corrected" ? "tozeroy" : "none",
        fillcolor: st.pubMode ? "rgba(15, 23, 42, 0.08)" : "rgba(14, 165, 233, 0.12)",
        line: { color: pal.primaryLine, width: st.pubMode ? 2.2 : 2.0 },
      },
    ];
    if (st.view === "raw") {
      traces.push({
        x: sp.retention_time,
        y: sp.baseline,
        type: "scatter",
        mode: "lines",
        name: "Taban Çizgisi",
        line: { color: pal.secondaryLine, width: 1.5, dash: "dash" },
      });
    }
    if (data.peaks?.length) {
      const top = [...data.peaks].sort((a, b) => b.area_pct - a.area_pct).slice(0, 12);
      traces.push({
        x: top.map((p) => p.rt_peak),
        y: top.map((p) => p.height),
        type: "scatter",
        mode: "markers+text",
        name: "Kromatografik Pikler",
        text: top.map((p) => `Rt ${p.rt_peak} (%${p.area_pct})`),
        textposition: "top center",
        textfont: { size: 10, color: pal.peakTextColor },
        marker: { color: pal.peakColor, size: 7, symbol: "diamond" },
      });
    }

    global.LabPlot.render(plotId, traces, {
      xTitle: "Alıkonma Süresi Rt (dk)",
      yTitle: "Dedektör Sinyali (mAU / a.u.)",
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });
    formatCoordPlaceholder("chrom", "dk");
    global.LabPlot.attachCoordReadout(plotId, el("chrom-coord-badge"), "dk");
  }

  function renderXrdPhasesTable(data, esc) {
    const tbody = el("xrd-phases-body");
    if (!tbody) return;
    const matches = data.phase_matches || [];
    if (!matches.length) {
      tbody.innerHTML = `<tr><td colspan="6">±0.04 Å d-toleransı içinde eşleşen aday kristal faz bulunamadı.</td></tr>`;
      return;
    }
    tbody.innerHTML = matches
      .map((ph, idx) => {
        const isActive = state.xrd.selectedPhaseId === ph.phase_id;
        return `
          <tr class="${isActive ? "peak-row-active" : ""}">
            <td class="mono"><strong>${idx + 1}</strong></td>
            <td><strong>${esc(ph.phase_name)}</strong><div class="meta-line">${esc(ph.reference_code)}</div></td>
            <td>${esc(ph.crystal_system)}</td>
            <td class="mono"><strong>%${ph.score.toFixed(1)}</strong></td>
            <td class="mono">${ph.matched_peaks}/${ph.total_ref_peaks} (Δd=${ph.mean_abs_delta_d_a} Å)</td>
            <td class="no-print">
              <button type="button" class="chip-btn xrd-stick-btn ${isActive ? "active" : ""}" data-phase-id="${esc(ph.phase_id)}">
                ${isActive ? "Çubukları Gizle" : "Çubuk Diyagramını Göster"}
              </button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  /* ------------------ Result Section Renderers ------------------ */
  function renderModuleResult(modKey, data) {
    const app = global.LabApp;
    const pfx = MODULES[modKey].prefix;
    const esc = app.escapeHtml;
    el(`${pfx}-results`).classList.remove("hidden");
    const fi = data.file_info;
    const sheetPart = fi.sheet_name ? ` • Sekme: ${fi.sheet_name}` : "";

    if (modKey === "uvvis") {
      const sm = data.summary;
      el("uvvis-meta-summary").textContent =
        `${fi.filename} • ${fi.n_points} nokta (${fi.range_nm[0]}–${fi.range_nm[1]} nm)${sheetPart} • ` +
        `Y: ${fi.y_unit_detected}${fi.converted_to_absorbance ? " → Absorbans" : ""}`;
      el("uvvis-kpi-1").textContent = sm.eg_selected_ev != null ? `${sm.eg_selected_ev} eV` : "Belirgin Kenar Yok";
      el("uvvis-kpi-1-sub").textContent = data.tauc.transition_type === "direct" ? "Doğrudan Geçiş (n=2)" : "Dolaylı Geçiş (n=0.5)";
      el("uvvis-kpi-2").textContent = sm.lambda_max_nm != null ? `${sm.lambda_max_nm} nm` : "-";
      el("uvvis-kpi-2-sub").textContent = sm.max_absorbance != null ? `Maks. Abs: ${sm.max_absorbance}` : "-";
      el("uvvis-kpi-3").textContent = `${sm.n_peaks} Pik`;
      el("uvvis-kpi-3-sub").textContent = sm.eg_indirect_ev != null ? `Dolaylı Eg: ${sm.eg_indirect_ev} eV` : "Soğurma bantları";
      el("uvvis-kpi-4").textContent = sm.r2_selected != null ? `R² = ${sm.r2_selected}` : "-";
      el("uvvis-kpi-4-sub").textContent = sm.eg_direct_ev != null ? `Doğrudan Eg: ${sm.eg_direct_ev} eV` : "Doğrusal Tauc uyumu";

      renderUvvisPlot();
      el("uvvis-table-body").innerHTML = data.peaks.length
        ? data.peaks
            .map(
              (p) => `<tr>
                <td class="mono"><strong>${p.wavelength_nm}</strong></td>
                <td class="mono">${p.absorbance.toFixed(4)}</td>
                <td class="mono">%${p.transmittance_pct.toFixed(1)}</td>
                <td class="mono">%${p.relative_strength_pct.toFixed(1)}</td>
                <td>${esc(p.region)}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="5">Belirgin UV-Vis piki tespit edilemedi.</td></tr>`;
    } else if (modKey === "xrd") {
      const sm = data.summary;
      el("xrd-meta-summary").textContent =
        `${fi.filename} • ${fi.n_points} nokta (${fi.range_two_theta[0]}°–${fi.range_two_theta[1]}°)${sheetPart} • Anod: ${sm.anode} Kα (λ = ${sm.wavelength_angstrom} Å)`;
      el("xrd-kpi-1").textContent = sm.mean_crystallite_nm != null ? `${sm.mean_crystallite_nm} nm` : "-";
      el("xrd-kpi-1-sub").textContent = `Scherrer K = ${fi.shape_factor_k}`;
      el("xrd-kpi-2").textContent = `%${sm.crystallinity_index_pct}`;
      el("xrd-kpi-2-sub").textContent = "Tahmini Kristallik İndeksi";
      el("xrd-kpi-3").textContent = sm.strongest_peak_2theta != null ? `${sm.strongest_peak_2theta}°` : "-";
      el("xrd-kpi-3-sub").textContent = `${sm.n_peaks} Bragg Piki`;
      el("xrd-kpi-4").textContent = `${sm.anode} Kα`;
      el("xrd-kpi-4-sub").textContent = `λ = ${sm.wavelength_angstrom} Å`;

      state.xrd.selectedPhaseId = data.phase_matches?.[0]?.phase_id || null;
      renderXrdPlot();
      renderXrdPhasesTable(data, esc);
      el("xrd-table-body").innerHTML = data.peaks.length
        ? data.peaks
            .map(
              (p) => `<tr>
                <td class="mono"><strong>${p.two_theta_deg.toFixed(2)}°</strong></td>
                <td class="mono">${p.intensity_corrected.toFixed(1)}</td>
                <td class="mono">%${p.relative_intensity_pct.toFixed(1)}</td>
                <td class="mono">${p.d_spacing_a.toFixed(4)} Å</td>
                <td class="mono">${p.fwhm_deg.toFixed(3)}°</td>
                <td class="mono"><strong>${p.crystallite_nm.toFixed(1)} nm</strong></td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="6">Belirgin XRD piki tespit edilemedi.</td></tr>`;
    } else if (modKey === "tga") {
      const sm = data.summary;
      el("tga-meta-summary").textContent =
        `${fi.filename} • ${fi.n_points} nokta (${fi.temp_range_c[0]}–${fi.temp_range_c[1]} °C)${sheetPart} • Mod: ${data.mode.toUpperCase()}`;

      if (data.mode === "dsc") {
        el("tga-kpi-1").textContent = `${sm.n_peaks} Olay`;
        el("tga-kpi-1-sub").textContent = "Endo / Ekzotermik Pik";
        el("tga-kpi-2").textContent = sm.dominant_peak_c != null ? `${sm.dominant_peak_c} °C` : "-";
        el("tga-kpi-2-sub").textContent = sm.dominant_direction || "-";
        el("tga-kpi-3").textContent = `${fi.temp_range_c[0]}–${fi.temp_range_c[1]} °C`;
        el("tga-kpi-3-sub").textContent = "Ölçüm Aralığı";
        el("tga-kpi-4").textContent = fi.kelvin_converted ? "K → °C Çevrildi" : "°C (Doğal)";
        el("tga-kpi-4-sub").textContent = "Sıcaklık Ekseni";
        el("tga-table-head").innerHTML = `<tr><th>Pik Sıcaklığı (°C)</th><th>Termal Olay Yönü</th><th>Şiddet</th><th>Bağıl Güç</th></tr>`;
        el("tga-table-body").innerHTML = data.peaks.length
          ? data.peaks
              .map(
                (p) => `<tr>
                  <td class="mono"><strong>${p.t_peak_c} °C</strong></td>
                  <td>${esc(p.direction)}</td>
                  <td class="mono">${p.intensity.toFixed(4)}</td>
                  <td class="mono">%${p.rel_strength_pct.toFixed(1)}</td>
                </tr>`
              )
              .join("")
          : `<tr><td colspan="4">Belirgin DSC piki tespit edilemedi.</td></tr>`;
      } else {
        el("tga-kpi-1").textContent = `%${sm.total_mass_loss_pct}`;
        el("tga-kpi-1-sub").textContent = "Toplam Kütle Kaybı";
        el("tga-kpi-2").textContent = `%${sm.residue_pct}`;
        el("tga-kpi-2-sub").textContent = "Son Kalıntı / Kül";
        el("tga-kpi-3").textContent = sm.max_dtg_temp_c != null ? `${sm.max_dtg_temp_c} °C` : "-";
        el("tga-kpi-3-sub").textContent = sm.max_dtg_rate_pct_per_c != null ? `DTG Hızı: ${sm.max_dtg_rate_pct_per_c} %/°C` : "-";
        el("tga-kpi-4").textContent = `${sm.n_steps} Basamak`;
        el("tga-kpi-4-sub").textContent = fi.converted_to_pct ? "mg → % Normalize Edildi" : "% Kütle";
        el("tga-table-head").innerHTML = `<tr><th>Basamak</th><th>Başlangıç (°C)</th><th>Maks. DTG (°C)</th><th>Bitiş (°C)</th><th>Kütle Kaybı</th><th>Kalan Kütle</th></tr>`;
        el("tga-table-body").innerHTML = data.steps.length
          ? data.steps
              .map(
                (s) => `<tr>
                  <td class="mono"><strong>#${s.step_no}</strong></td>
                  <td class="mono">${s.t_onset_c} °C</td>
                  <td class="mono"><strong>${s.t_max_dtg_c} °C</strong></td>
                  <td class="mono">${s.t_endset_c} °C</td>
                  <td class="mono">%${s.mass_loss_pct.toFixed(2)}</td>
                  <td class="mono">%${s.remaining_mass_pct.toFixed(2)}</td>
                </tr>`
              )
              .join("")
          : `<tr><td colspan="6">Belirgin bozunma basamağı tespit edilemedi.</td></tr>`;
      }
      renderTgaPlot();
    } else if (modKey === "chromatography") {
      const sm = data.summary;
      el("chrom-meta-summary").textContent =
        `${fi.filename} • ${fi.n_points} nokta (Rt: ${fi.rt_range[0]}–${fi.rt_range[1]})${sheetPart}`;
      el("chrom-kpi-1").textContent = sm.dominant_rt != null ? `${sm.dominant_rt} dk` : "-";
      el("chrom-kpi-1-sub").textContent = sm.dominant_area_pct != null ? `Ana Pik Alanı: %${sm.dominant_area_pct}` : "-";
      el("chrom-kpi-2").textContent = `${sm.n_peaks} Pik`;
      el("chrom-kpi-2-sub").textContent = `Toplam Alan: ${sm.total_area}`;
      el("chrom-kpi-3").textContent = sm.mean_plates_n != null ? sm.mean_plates_n.toLocaleString("tr-TR") : "-";
      el("chrom-kpi-3-sub").textContent = "Ort. Teorik Plaka (N)";
      el("chrom-kpi-4").textContent = sm.min_adjacent_rs != null ? `Rs = ${sm.min_adjacent_rs}` : "Tek Pik";
      el("chrom-kpi-4-sub").textContent = "Min. Komşu Ayırma Gücü";

      renderChromPlot();
      el("chrom-table-body").innerHTML = data.peaks.length
        ? data.peaks
            .map(
              (p) => `<tr>
                <td class="mono"><strong>#${p.peak_no}</strong></td>
                <td class="mono"><strong>${p.rt_peak}</strong></td>
                <td class="mono">${p.rt_start}–${p.rt_end}</td>
                <td class="mono">${p.height.toFixed(3)}</td>
                <td class="mono"><strong>%${p.area_pct.toFixed(2)}</strong></td>
                <td class="mono">${p.w05.toFixed(3)}</td>
                <td class="mono">${p.plates_n.toLocaleString("tr-TR")}</td>
                <td class="mono">${p.resolution_prev ?? "—"}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="8">Kromatogramda pik tespit edilemedi.</td></tr>`;
    }

    const aiKey = modKey === "chromatography" ? "chrom" : modKey;
    const thesisBtn = el(`${aiKey}-copy-thesis-btn`);
    if (thesisBtn) thesisBtn.dataset.defaultLabel = "Tez Özetini Kopyala";
    app.renderAiSection(
      data.ai_interpretation,
      el(`${aiKey}-ai-content`),
      el(`${aiKey}-ai-badge`),
      "Yapay zeka yorumu kapatıldı; yalnızca sayısal analiz bulguları gösteriliyor.",
      el(`${aiKey}-copy-ai-btn`),
      thesisBtn
    );

    el(`${pfx}-results`).scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function exportCsvForModule(modKey) {
    const data = state[modKey].result;
    const cfg = MODULES[modKey];
    if (!data) return;

    let headers, items, rowFn;
    if (modKey === "tga") {
      if (data.mode === "dsc") {
        headers = cfg.csvHeadersDsc;
        items = data.peaks || [];
        rowFn = cfg.csvRowDsc;
      } else {
        headers = cfg.csvHeadersTga;
        items = data.steps || [];
        rowFn = cfg.csvRowTga;
      }
    } else {
      headers = cfg.csvHeaders;
      items = data.peaks || [];
      rowFn = cfg.csvRow;
    }
    if (!items.length) return;

    const csvCell = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
    const rows = items.map((item) => rowFn(item).map(csvCell).join(","));
    const csvContent = "\uFEFF" + [headers.map(csvCell).join(","), ...rows].join("\r\n");
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const baseName = (data.file_info?.filename || modKey).replace(/\.[^/.]+$/, "");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${baseName}_${cfg.csvSuffix}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
  }

  function wireModule(modKey, idPrefix) {
    const dz = el(`${idPrefix}-drop-zone`);
    const fi = el(`${idPrefix}-file-input`);
    const analyzeBtn = el(`${idPrefix}-analyze-btn`);

    if (dz && fi) {
      dz.addEventListener("click", () => fi.click());
      dz.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          fi.click();
        }
      });
      fi.addEventListener("change", () => {
        if (fi.files && fi.files[0]) setModuleFile(modKey, fi.files[0]);
      });
      dz.addEventListener("dragover", (e) => {
        e.preventDefault();
        dz.classList.add("drag-over");
      });
      dz.addEventListener("dragleave", () => dz.classList.remove("drag-over"));
      dz.addEventListener("drop", (e) => {
        e.preventDefault();
        dz.classList.remove("drag-over");
        if (e.dataTransfer.files && e.dataTransfer.files[0]) setModuleFile(modKey, e.dataTransfer.files[0]);
      });
    }

    if (analyzeBtn) {
      analyzeBtn.addEventListener("click", () => runModuleAnalysis(modKey));
    }

    const csvBtn = el(`${idPrefix}-csv-btn`);
    if (csvBtn) csvBtn.addEventListener("click", () => exportCsvForModule(modKey));

    const printBtn = el(`${idPrefix}-print-btn`);
    if (printBtn) printBtn.addEventListener("click", () => window.print());

    const pubBtn = el(`${idPrefix}-pub-btn`);
    if (pubBtn) {
      pubBtn.addEventListener("click", () => {
        state[modKey].pubMode = !state[modKey].pubMode;
        pubBtn.setAttribute("aria-pressed", state[modKey].pubMode ? "true" : "false");
        pubBtn.classList.toggle("active", state[modKey].pubMode);
        redrawModulePlot(modKey);
      });
    }

    const gridBtn = el(`${idPrefix}-grid-btn`);
    if (gridBtn) {
      gridBtn.addEventListener("click", () => {
        state[modKey].showGrid = !state[modKey].showGrid;
        gridBtn.setAttribute("aria-pressed", state[modKey].showGrid ? "true" : "false");
        gridBtn.classList.toggle("active", state[modKey].showGrid);
        redrawModulePlot(modKey);
      });
    }

    const pngBtn = el(`${idPrefix}-png-btn`);
    if (pngBtn) {
      pngBtn.addEventListener("click", () => {
        global.LabPlot?.downloadImage(`${idPrefix}-plot`, "png", `${idPrefix}_grafik`);
      });
    }

    const svgBtn = el(`${idPrefix}-svg-btn`);
    if (svgBtn) {
      svgBtn.addEventListener("click", () => {
        global.LabPlot?.downloadImage(`${idPrefix}-plot`, "svg", `${idPrefix}_grafik`);
      });
    }

    document.querySelectorAll(`[data-${idPrefix}-view]`).forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(`[data-${idPrefix}-view]`).forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state[modKey].view = btn.dataset[`${idPrefix}View`];
        redrawModulePlot(modKey);
      });
    });

    if (modKey === "xrd") {
      el("xrd-phases-body")?.addEventListener("click", (e) => {
        const btn = e.target.closest(".xrd-stick-btn[data-phase-id]");
        if (!btn || !state.xrd.result) return;
        const pid = btn.dataset.phaseId;
        state.xrd.selectedPhaseId = state.xrd.selectedPhaseId === pid ? null : pid;
        renderXrdPhasesTable(state.xrd.result, global.LabApp?.escapeHtml || ((x) => String(x)));
        renderXrdPlot();
      });
    }
  }

  function redrawModulePlot(modKey) {
    if (!state[modKey].result) return;
    if (modKey === "uvvis") renderUvvisPlot();
    if (modKey === "xrd") renderXrdPlot();
    if (modKey === "tga") renderTgaPlot();
    if (modKey === "chromatography") renderChromPlot();
  }

  function init() {
    wireModule("uvvis", "uvvis");
    wireModule("xrd", "xrd");
    wireModule("tga", "tga");
    wireModule("chromatography", "chrom");

    // Re-render Tauc curve immediately when user switches Direct/Indirect after an analysis
    const transSel = el("uvvis-transition");
    if (transSel) {
      transSel.addEventListener("change", () => {
        if (state.uvvis.result) {
          const isDir = transSel.value === "direct";
          const egVal = isDir ? state.uvvis.result.summary.eg_direct_ev : state.uvvis.result.summary.eg_indirect_ev;
          const r2Val = isDir ? state.uvvis.result.tauc.direct.r2 : state.uvvis.result.tauc.indirect.r2;
          el("uvvis-kpi-1").textContent = egVal != null ? `${egVal} eV` : "Belirgin Kenar Yok";
          el("uvvis-kpi-1-sub").textContent = isDir ? "Doğrudan Geçiş (n=2)" : "Dolaylı Geçiş (n=0.5)";
          el("uvvis-kpi-4").textContent = r2Val != null ? `R² = ${r2Val}` : "-";
          renderUvvisPlot();
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", init);

  global.LabAnalytical = {
    getResult: (modKey) => state[modKey]?.result || null,
    redrawAll: () => ["uvvis", "xrd", "tga", "chromatography"].forEach(redrawModulePlot),
  };
})(window);
