// UV-Vis/Tauc + Kinetik/Beer-Lambert, XRD, TGA/DSC ve HPLC/GC (1–50 Çoklu Seri + Plot Studio)
(function (global) {
  "use strict";

  const MAX_BATCH_FILES = global.LabApp?.MAX_BATCH_FILES || 50;

  const MODULES = {
    uvvis: {
      prefix: "uvvis",
      singleEndpoint: "/analyze/uvvis",
      batchEndpoint: "/analyze/uvvis/batch",
      label: "UV-Vis & Tauc",
      xUnit: "nm",
      defaultX: "Dalga Boyu (nm)",
      defaultY: "Absorbans",
      acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx",
      csvSuffix: "uvvis_pikler",
      csvHeaders: ["Dalga Boyu (nm)", "Absorbans", "Gecirgenlik (%T)", "Bagil Guc (%)", "Spektral Bolge"],
      csvRow: (p) => [p.wavelength_nm, p.absorbance, p.transmittance_pct, p.relative_strength_pct, p.region],
    },
    xrd: {
      prefix: "xrd",
      singleEndpoint: "/analyze/xrd",
      batchEndpoint: "/analyze/xrd/batch",
      label: "XRD Difraksiyon",
      xUnit: "°",
      defaultX: "2θ (Derece)",
      defaultY: "Şiddet (a.u.)",
      acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xy,.xye,.dat,.xlsx,.xls,.dx,.jdx",
      csvSuffix: "xrd_pikler",
      csvHeaders: ["2Theta (deg)", "Duzeltilmis Siddet", "Bagil Siddet (%)", "Bragg d (A)", "FWHM (deg)", "Kristalit D (nm)"],
      csvRow: (p) => [p.two_theta_deg, p.intensity_corrected, p.relative_intensity_pct, p.d_spacing_a, p.fwhm_deg, p.crystallite_nm],
    },
    tga: {
      prefix: "tga",
      singleEndpoint: "/analyze/tga",
      batchEndpoint: "/analyze/tga/batch",
      label: "TGA / DSC",
      xUnit: "°C",
      defaultX: "Sıcaklık (°C)",
      defaultY: "Kalan Kütle (%)",
      acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx",
      csvSuffix: "termal_olaylar",
      csvHeadersTga: ["Basamak", "Baslangic (°C)", "Maks. DTG (°C)", "Bitis (°C)", "Kutle Kaybi (%)", "Kalan Kutle (%)", "DTG Pik (%/°C)"],
      csvRowTga: (s) => [s.step_no, s.t_onset_c, s.t_max_dtg_c, s.t_endset_c, s.mass_loss_pct, s.remaining_mass_pct, s.dtg_peak_pct_per_c],
      csvHeadersDsc: ["Pik Sicakligi (°C)", "Termal Olay Yonu", "Siddet", "Bagil Guc (%)"],
      csvRowDsc: (p) => [p.t_peak_c, p.direction, p.intensity, p.rel_strength_pct],
    },
    chromatography: {
      prefix: "chrom",
      singleEndpoint: "/analyze/chromatography",
      batchEndpoint: "/analyze/chromatography/batch",
      label: "HPLC / GC",
      xUnit: "dk",
      defaultX: "Alıkonma Süresi Rt (dk)",
      defaultY: "Dedektör Sinyali (mAU / a.u.)",
      acceptAttr: ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx",
      csvSuffix: "kromatografi_pikler",
      csvHeaders: ["Pik #", "Rt (dk)", "Baslangic", "Bitis", "Yukseklik", "Alan", "Alan (%)", "W0.5", "Plaka (N)", "Rs"],
      csvRow: (p) => [p.peak_no, p.rt_peak, p.rt_start, p.rt_end, p.height, p.area, p.area_pct, p.w05, p.plates_n, p.resolution_prev ?? "-"],
    },
  };

  const SUBTAB_COPY = {
    uvvis: {
      singleTitle: "1. Tekli UV-Vis Spektrumu Yükle (150–1200 nm)",
      singleSub: "λmax soğurma pikleri ve otomatik Tauc Plot optik bant aralığı (Eg) hesaplaması.",
      singleDropTitle: "UV-Vis dosyanızı buraya sürükleyin veya seçin (1 Dosya)",
      singleDropHint: "%T veya Absorbans otomatik algılanır; çoklu dosya bırakırsanız Kinetik / Kalibrasyon sekmesine aktarılır.",
      singleBtn: "UV-Vis & Tauc Analiz Et",
      batchTitle: "1. Çoklu UV-Vis Serisi Yükle (2–50 Dosya)",
      batchSub: "KÖ, KS, 5 dk, 10 dk gibi dosya adları doğal sayısal sırayla dizilir; C/C₀ kinetiği veya Beer–Lambert kalibrasyonu hesaplanır.",
      batchDropTitle: "2 ila 50 UV-Vis spektrumunu buraya sürükleyin veya seçin (üzerine eklenir)",
      batchDropHint: "Ölçümler zaman veya derişim sırasına göre dizilir (maks. 30 MB toplam); her dosyanın Excel sayfası ayrı seçilebilir.",
      batchBtn: "Çoklu UV-Vis Serisini Analiz Et",
    },
    xrd: {
      singleTitle: "1. Tekli Toz XRD Difraktogramı Yükle (2°–150°)",
      singleSub: "Arka plan düzeltmesi, Bragg d-aralığı, Debye–Scherrer kristalit boyutu (nm) ve kristal faz tanıma.",
      singleDropTitle: "XRD verinizi (2θ vs Şiddet) buraya sürükleyin veya seçin (1 Dosya)",
      singleDropHint: "Cu / Co / Mo Kα desteği; 2+ dosya bırakırsanız otomatik Çoklu XRD Karşılaştırmaya aktarılır.",
      singleBtn: "XRD Difraktogramını Analiz Et",
      batchTitle: "1. Çoklu XRD Karşılaştırma (2–50 Dosya)",
      batchSub: "Farklı kalsinasyon sıcaklıkları veya kompozit bileşenlerini yığılmış (Stacked) grafikte kıyaslayın.",
      batchDropTitle: "2 ila 50 XRD difraktogramını buraya sürükleyin veya seçin (üzerine eklenir)",
      batchDropHint: "Yığılmış (Stacked) görünüm varsayılan olarak açılır (maks. 30 MB toplam); tablodan her serinin faz eşleşmesi incelenebilir.",
      batchBtn: "Çoklu XRD Serisini Karşılaştır",
    },
    tga: {
      singleTitle: "1. Tekli Termal Analiz (TGA / DSC) Verisi Yükle",
      singleSub: "TGA kütle kaybı basamakları, otomatik DTG türev eğrisi, termal geçiş referans ipuçları veya DSC faz geçişleri.",
      singleDropTitle: "TGA veya DSC dosyanızı buraya sürükleyin veya seçin (1 Dosya)",
      singleDropHint: "Kelvin veya mg birimleri otomatik °C ve % Kütleye çevrilir; 2+ dosyada Çoklu Termal Karşılaştırmaya aktarılır.",
      singleBtn: "Termal Veriyi Analiz Et",
      batchTitle: "1. Çoklu Termal Karşılaştırma (2–50 Dosya)",
      batchSub: "T₅%, T₅₀%, maks. DTG bozunma sıcaklığı ve son kalıntı (%) değerlerini yan yana kıyaslayın.",
      batchDropTitle: "2 ila 50 TGA/DSC dosyasını buraya sürükleyin veya seçin (üzerine eklenir)",
      batchDropHint: "Tüm seriler aynı °C eksenine normalize edilerek termal kararlılık tablosu üretilir (maks. 30 MB toplam).",
      batchBtn: "Çoklu Termal Seriyi Kıyasla",
    },
    chromatography: {
      singleTitle: "1. Tekli HPLC / GC Kromatogramı Yükle",
      singleSub: "Otomatik taban çizgisi, trapez pik alanı entegrasyonu (% Alan), teorik plaka (N) ve ayırma gücü (Rs).",
      singleDropTitle: "Kromatogram verinizi (Rt vs Sinyal) buraya sürükleyin veya seçin (1 Dosya)",
      singleDropHint: "Çoklu dosya (2–50 enjeksiyon) bırakırsanız otomatik Çoklu Kromatogram & Pik Takibine aktarılır.",
      singleBtn: "Kromatogramı Analiz Et",
      batchTitle: "1. Çoklu Kromatogram & Pik Takibi (2–50 Dosya)",
      batchSub: "Birden fazla enjeksiyonu üst üste çizin ve ortak alıkonma sürelerindeki (Rt ±0.2 dk) alan değişimini izleyin.",
      batchDropTitle: "2 ila 50 kromatogram dosyasını buraya sürükleyin veya seçin (üzerine eklenir)",
      batchDropHint: "Standartlar veya reaksiyon zaman noktaları arasındaki pik alanı (%) değişimleri otomatik tablolanır (maks. 30 MB toplam).",
      batchBtn: "Çoklu Kromatogramları Analiz Et",
    },
  };

  const state = {
    uvvis: {
      subtab: "single",
      files: [],
      sheetSelections: {},
      mode: "single",
      result: null,
      batchResult: null,
      view: "absorbance",
      pubMode: false,
      showGrid: true,
      studio: null,
      kinTab: "deg",
      kinRows: [],
      kinComputed: null,
    },
    xrd: {
      subtab: "single",
      files: [],
      sheetSelections: {},
      mode: "single",
      result: null,
      batchResult: null,
      view: "corrected",
      pubMode: false,
      showGrid: true,
      selectedPhaseId: null,
      selectedSeriesIdx: 0,
      studio: null,
    },
    tga: {
      subtab: "single",
      files: [],
      sheetSelections: {},
      selectedSegment: null,
      mode: "single",
      result: null,
      batchResult: null,
      view: "combined",
      pubMode: false,
      showGrid: true,
      studio: null,
    },
    chromatography: {
      subtab: "single",
      files: [],
      sheetSelections: {},
      mode: "single",
      result: null,
      batchResult: null,
      view: "corrected",
      pubMode: false,
      showGrid: true,
      studio: null,
    },
  };

  function el(id) {
    return document.getElementById(id);
  }

  function esc(val) {
    return global.LabApp?.escapeHtml ? global.LabApp.escapeHtml(val) : String(val ?? "");
  }

  function formatCoordPlaceholder(prefix, suffix) {
    const badge = el(`${prefix}-coord-badge`);
    if (badge) badge.textContent = `X: — ${suffix}  |  Y: —`;
  }

  function linearInterp(xArr, yArr, targetX) {
    if (!xArr?.length || !yArr?.length || xArr.length !== yArr.length) return 0;
    if (targetX <= xArr[0]) return Number(yArr[0]) || 0;
    const last = xArr.length - 1;
    if (targetX >= xArr[last]) return Number(yArr[last]) || 0;
    let lo = 0;
    let hi = last;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xArr[mid] <= targetX) lo = mid;
      else hi = mid;
    }
    const dx = xArr[hi] - xArr[lo];
    if (Math.abs(dx) < 1e-12) return Number(yArr[lo]) || 0;
    const frac = (targetX - xArr[lo]) / dx;
    return Number(yArr[lo]) + frac * (Number(yArr[hi]) - Number(yArr[lo]));
  }

  function ordinaryLeastSquares(pairs) {
    if (!pairs || pairs.length < 2) return null;
    const n = pairs.length;
    let sx = 0;
    let sy = 0;
    for (const [x, y] of pairs) {
      sx += x;
      sy += y;
    }
    const mx = sx / n;
    const my = sy / n;
    let sxx = 0;
    let syy = 0;
    let sxy = 0;
    for (const [x, y] of pairs) {
      const dx = x - mx;
      const dy = y - my;
      sxx += dx * dx;
      syy += dy * dy;
      sxy += dx * dy;
    }
    if (sxx <= 1e-12) return null;
    const slope = sxy / sxx;
    const intercept = my - slope * mx;
    const r2 = syy > 1e-12 ? Math.min(1, Math.max(0, (sxy * sxy) / (sxx * syy))) : 1;
    const xs = pairs.map((p) => p[0]);
    const xMin = Math.min(...xs);
    const xMax = Math.max(...xs);
    return {
      slope,
      intercept,
      r2,
      fitX: [xMin, xMax],
      fitY: [slope * xMin + intercept, slope * xMax + intercept],
    };
  }

  async function inspectBatchExcelSheets(modKey, files) {
    const pfx = MODULES[modKey].prefix;
    const singleWrap = el(`${pfx}-sheet-wrap`);
    const singleSel = el(`${pfx}-sheet-select`);
    const batchWrap = el(`${pfx}-batch-sheets-wrap`);
    state[modKey].sheetSelections = {};

    if (files.length <= 1) {
      if (batchWrap) {
        batchWrap.innerHTML = "";
        batchWrap.classList.add("hidden");
      }
      if (files[0] && global.LabApp?.inspectExcelSheetsForSelect) {
        await global.LabApp.inspectExcelSheetsForSelect(files[0], singleWrap, singleSel);
      }
      return;
    }

    if (singleWrap) singleWrap.classList.add("hidden");
    if (!batchWrap) return;
    batchWrap.innerHTML = "";
    batchWrap.classList.add("hidden");

    const results = await Promise.all(
      files.map(async (f, idx) => {
        const ext = (f.name || "").split(".").pop().toLowerCase();
        if (ext !== "xlsx" && ext !== "xls") return { idx, name: f.name, sheets: [] };
        const fd = new FormData();
        fd.append("file", f);
        try {
          const resp = await global.LabApp.fetchWithTimeout(`${global.LabApp.API_BASE_URL}/inspect-sheets`, { method: "POST", body: fd }, 25000, { noRetry: true });
          if (!resp.ok) return { idx, name: f.name, sheets: [] };
          const d = await resp.json();
          return { idx, name: f.name, sheets: Array.isArray(d.sheets) ? d.sheets : [] };
        } catch {
          return { idx, name: f.name, sheets: [] };
        }
      })
    );
    const multi = results.filter((r) => r.sheets.length >= 2);
    if (!multi.length) return;
    batchWrap.innerHTML = multi
      .map((r) => {
        state[modKey].sheetSelections[r.idx] = r.sheets[0];
        const opts = r.sheets.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
        return `
          <div class="compare-sheet-row">
            <span><strong>#${r.idx + 1} ${esc(r.name)}</strong> Sayfa:</span>
            <select class="mod-batch-sheet-sel" data-mod="${modKey}" data-file-idx="${r.idx}">${opts}</select>
          </div>
        `;
      })
      .join("");
    batchWrap.classList.remove("hidden");
  }

  function switchModuleSubtab(modKey, targetSubtab, options = {}) {
    const st = state[modKey];
    const pfx = MODULES[modKey].prefix;
    const copy = SUBTAB_COPY[modKey];
    const sub = targetSubtab === "batch" ? "batch" : "single";
    st.subtab = sub;

    document.querySelectorAll(`.module-subtabs [data-mod="${modKey}"]`).forEach((btn) => {
      const active = btn.dataset.subtab === sub;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    const fi = el(`${pfx}-file-input`);
    if (fi) {
      fi.multiple = sub === "batch";
    }
    if (copy) {
      const titleEl = el(`${pfx}-upload-title`);
      const subEl = el(`${pfx}-upload-sub`);
      const dTitle = el(`${pfx}-drop-title`);
      const dHint = el(`${pfx}-drop-hint`);
      const btn = el(`${pfx}-analyze-btn`);
      if (titleEl) titleEl.textContent = sub === "batch" ? copy.batchTitle : copy.singleTitle;
      if (subEl) subEl.textContent = sub === "batch" ? copy.batchSub : copy.singleSub;
      if (dTitle) dTitle.textContent = sub === "batch" ? copy.batchDropTitle : copy.singleDropTitle;
      if (dHint) dHint.textContent = sub === "batch" ? copy.batchDropHint : copy.singleDropHint;
      if (btn) btn.textContent = sub === "batch" ? copy.batchBtn : copy.singleBtn;
    }

    if (modKey === "uvvis") {
      el("uvvis-tauc-field-wrap")?.classList.toggle("hidden", sub === "batch");
      el("uvvis-batch-kind-wrap")?.classList.toggle("hidden", sub !== "batch");
    }

    el(`${pfx}-add-btn`)?.classList.toggle("hidden", sub !== "batch");
    el(`${pfx}-clear-btn`)?.classList.toggle("hidden", !st.files.length);

    if (!options.keepRedirectNotice) {
      el(`${pfx}-redirect-notice`)?.classList.add("hidden");
    }

    if (!options.preserveFiles) {
      if (sub === "single" && st.files.length > 1) {
        setModuleFiles(modKey, [st.files[0]], { replace: true });
      } else {
        updateModuleFileUiState(modKey);
      }
    }
  }

  function clearModuleFiles(modKey) {
    const pfx = MODULES[modKey].prefix;
    const st = state[modKey];
    st.files = [];
    st.sheetSelections = {};
    if (modKey === "tga") {
      st.selectedSegment = null;
      el("tga-segment-bar")?.classList.add("hidden");
    }
    const fi = el(`${pfx}-file-input`);
    if (fi) fi.value = "";
    el(`${pfx}-redirect-notice`)?.classList.add("hidden");
    el(`${pfx}-error-banner`)?.classList.add("hidden");
    const batchWrap = el(`${pfx}-batch-sheets-wrap`);
    if (batchWrap) {
      batchWrap.innerHTML = "";
      batchWrap.classList.add("hidden");
    }
    const singleWrap = el(`${pfx}-sheet-wrap`);
    const singleSel = el(`${pfx}-sheet-select`);
    if (singleWrap) singleWrap.classList.add("hidden");
    if (singleSel) singleSel.innerHTML = "";
    updateModuleFileUiState(modKey);
  }

  function removeModuleFileAt(modKey, removeIdx) {
    const st = state[modKey];
    const next = st.files.filter((_, idx) => idx !== removeIdx);
    setModuleFiles(modKey, next, { replace: true });
  }

  function updateModuleFileUiState(modKey) {
    const pfx = MODULES[modKey].prefix;
    const st = state[modKey];
    const app = global.LabApp;
    const sorted = st.files;
    const emptyEl = el(`${pfx}-drop-empty`);
    const cardEl = el(`${pfx}-file-card`);
    const extEl = el(`${pfx}-file-ext`);
    const nameEl = el(`${pfx}-file-name`);
    const subEl = el(`${pfx}-file-sub`);
    const chipsEl = el(`${pfx}-batch-chips`);
    const btn = el(`${pfx}-analyze-btn`);
    const addBtn = el(`${pfx}-add-btn`);
    const clearBtn = el(`${pfx}-clear-btn`);

    if (addBtn) addBtn.classList.toggle("hidden", st.subtab !== "batch");
    if (clearBtn) clearBtn.classList.toggle("hidden", !sorted.length);

    if (!sorted.length) {
      emptyEl?.classList.remove("hidden");
      cardEl?.classList.add("hidden");
      if (app?.renderQueueChips) {
        app.renderQueueChips(chipsEl, [], null);
      } else {
        chipsEl?.classList.add("hidden");
      }
      if (btn) btn.disabled = true;
      return;
    }

    emptyEl?.classList.add("hidden");
    cardEl?.classList.remove("hidden");
    if (sorted.length === 1) {
      const f = sorted[0];
      const extMatch = (f.name || "").match(/\.([^.]+)$/);
      if (extEl) extEl.textContent = extMatch ? extMatch[1].toUpperCase() : "DOSYA";
      if (nameEl) nameEl.textContent = f.name;
      const needMore = st.subtab === "batch";
      if (subEl) {
        subEl.textContent = needMore
          ? `${(f.size / 1024).toFixed(1)} KB • Çoklu analiz için en az 2 dosya seçin`
          : `${(f.size / 1024).toFixed(1)} KB • Tekli analiz hazır`;
      }
      if (st.subtab === "batch" && app?.renderQueueChips) {
        app.renderQueueChips(chipsEl, sorted, (idx) => removeModuleFileAt(modKey, idx));
      } else if (app?.renderQueueChips) {
        app.renderQueueChips(chipsEl, [], null);
      } else {
        chipsEl?.classList.add("hidden");
      }
      if (btn) btn.disabled = needMore;
    } else {
      if (extEl) extEl.textContent = `${sorted.length}x`;
      if (nameEl) nameEl.textContent = `${sorted.length} Seri Seçildi (Doğal Sıra)`;
      const totalKb = sorted.reduce((acc, f) => acc + f.size, 0) / 1024;
      if (subEl) subEl.textContent = `${totalKb.toFixed(1)} KB toplam • Çoklu seri analizi hazır`;
      if (app?.renderQueueChips) {
        app.renderQueueChips(chipsEl, sorted, (idx) => removeModuleFileAt(modKey, idx));
      } else if (chipsEl) {
        chipsEl.innerHTML = sorted
          .map((f, i) => `<span class="file-chip">${i + 1}. ${esc(f.name)}</span>`)
          .join("");
        chipsEl.classList.remove("hidden");
      }
      if (btn) btn.disabled = false;
    }
  }

  function setModuleFiles(modKey, fileList, opts = {}) {
    const pfx = MODULES[modKey].prefix;
    const st = state[modKey];
    const app = global.LabApp;
    const maxFiles = app?.MAX_BATCH_FILES || MAX_BATCH_FILES;
    const incomingArr = Array.from(fileList || []);

    if (!opts.replace && st.subtab === "single" && incomingArr.length >= 2) {
      const merged = app?.mergeUniqueFilesSorted
        ? app.mergeUniqueFilesSorted(st.files, incomingArr, maxFiles).files
        : incomingArr.slice(0, maxFiles);
      st.files = merged;
      switchModuleSubtab(modKey, "batch", { keepRedirectNotice: true, preserveFiles: true });
      const notice = el(`${pfx}-redirect-notice`);
      if (notice) {
        notice.textContent = `${merged.length} dosya algılandı — otomatik olarak çoklu karşılaştırma sekmesine aktarıldı.`;
        notice.classList.remove("hidden");
      }
    } else if (!opts.replace && (st.subtab === "batch" || opts.append)) {
      const merged = app?.mergeUniqueFilesSorted
        ? app.mergeUniqueFilesSorted(st.files, incomingArr, maxFiles).files
        : [...st.files, ...incomingArr].slice(0, maxFiles);
      st.files = merged;
      el(`${pfx}-redirect-notice`)?.classList.add("hidden");
    } else {
      const sorted = app?.mergeUniqueFilesSorted
        ? app.mergeUniqueFilesSorted([], incomingArr, st.subtab === "batch" ? maxFiles : 1).files
        : incomingArr.slice(0, st.subtab === "batch" ? maxFiles : 1);
      st.files = sorted;
      el(`${pfx}-redirect-notice`)?.classList.add("hidden");
    }
    if (modKey === "tga" && !opts.preserveSegment) {
      st.selectedSegment = null;
    }

    el(`${pfx}-error-banner`)?.classList.add("hidden");
    const valErr = app?.validateUploadSelection?.(state[modKey].files, st.subtab === "batch" ? maxFiles : 1);
    if (valErr) {
      const errEl = el(`${pfx}-error-banner`);
      if (errEl) {
        errEl.textContent = valErr;
        errEl.classList.remove("hidden");
      }
    }
    updateModuleFileUiState(modKey);
    inspectBatchExcelSheets(modKey, state[modKey].files);
  }

  function ensureStudio(modKey) {
    const st = state[modKey];
    if (st.studio || !global.LabPlotStudio) return st.studio;
    const cfg = MODULES[modKey];
    const pfx = cfg.prefix;

    st.studio = global.LabPlotStudio.createStudio({
      mountId: `${pfx}-studio-mount`,
      moduleKey: modKey,
      acceptAttr: cfg.acceptAttr,
      defaultXTitle: cfg.defaultX,
      defaultYTitle: cfg.defaultY,
      defaultReverseX: false,
      defaultInvertY: false,
      getActiveViewKey: () => {
        if (modKey === "tga") {
          const isDsc = (st.batchResult?.mode || st.result?.mode) === "dsc";
          return isDsc ? "heat_flow" : "mass_pct";
        }
        return st.view;
      },
      onRenderRequest: () => redrawModulePlot(modKey),
      onSeriesChange: (reason) => {
        if (modKey === "uvvis" && st.mode === "batch") {
          // Sync UV-Vis kinetics order / deletions when user modifies Studio series
          const studioList = st.studio.getSeries();
          const rowByFile = new Map(st.kinRows.map((r) => [r.filename, r]));
          st.kinRows = studioList.map((s, idx) => {
            const old = rowByFile.get(s.filename) || {};
            return {
              ...old,
              index: idx + 1,
              filename: s.filename,
              series_label: s.label,
              studioRef: s,
            };
          });
          if (reason === "delete" || reason === "reorder" || reason === "rename") {
            recomputeUvvisKinetics();
          }
        }
      },
      onAddFiles: async (pickedFiles) => {
        setModuleFiles(modKey, pickedFiles, { append: true });
        await runModuleAnalysis(modKey, true);
      },
      onExportSessionExtra: () => {
        if (modKey === "uvvis" && st.mode === "batch") {
          return {
            kinTab: st.kinTab,
            targetLambda: el("uvvis-kin-lambda")?.value,
            baselineMode: el("uvvis-kin-baseline")?.value,
            refBaselineNm: el("uvvis-kin-ref-nm")?.value,
            kinRows: st.kinRows.map((r) => ({
              filename: r.filename,
              series_label: r.series_label,
              role: r.role,
              value: r.value,
              unit: r.unit,
              included_in_fit: r.included_in_fit,
            })),
          };
        }
        return null;
      },
      onLoadSession: (sess) => {
        st.result = null;
        st.batchResult = null;
        st.mode = sess.series.length > 1 ? "batch" : "single";
        el(`${pfx}-results`)?.classList.remove("hidden");
        el(`${pfx}-meta-summary`).textContent = `${sess.series.length} seri • Kayıtlı grafik oturumundan geri yüklendi`;
        if (modKey === "uvvis" && sess.extraMeta?.kinRows?.length) {
          el("uvvis-kinetics-card")?.classList.remove("hidden");
          if (sess.extraMeta.targetLambda) el("uvvis-kin-lambda").value = sess.extraMeta.targetLambda;
          if (sess.extraMeta.baselineMode) el("uvvis-kin-baseline").value = sess.extraMeta.baselineMode;
          if (sess.extraMeta.refBaselineNm) el("uvvis-kin-ref-nm").value = sess.extraMeta.refBaselineNm;
          const byFile = new Map(sess.series.map((s) => [s.filename, s]));
          st.kinRows = sess.extraMeta.kinRows.map((kr, idx) => ({
            ...kr,
            index: idx + 1,
            studioRef: byFile.get(kr.filename) || sess.series[idx],
          }));
          recomputeUvvisKinetics();
        }
        redrawModulePlot(modKey);
      },
    });
    return st.studio;
  }

  function buildFormPayload(modKey, isBatch) {
    const app = global.LabApp;
    const pfx = MODULES[modKey].prefix;
    const st = state[modKey];
    const fd = new FormData();

    if (isBatch) {
      st.files.forEach((f) => fd.append("files", f));
      const sheetArr = st.files.map((_, idx) => st.sheetSelections[idx] || null);
      if (sheetArr.some(Boolean)) fd.append("sheet_names", JSON.stringify(sheetArr));
    } else {
      fd.append("file", st.files[0]);
      const sheetWrap = el(`${pfx}-sheet-wrap`);
      const sheetSel = el(`${pfx}-sheet-select`);
      if (sheetWrap && !sheetWrap.classList.contains("hidden") && sheetSel?.value) {
        fd.append("sheet_name", sheetSel.value);
      }
    }

    fd.append("sample_note", el(`${pfx}-sample-note`)?.value || "");
    fd.append("audience_mode", app.getSharedAudienceMode());
    fd.append("lang", global.LabI18n?.getLang?.() || "tr");
    fd.append("use_ai", el(`${pfx}-use-ai`)?.checked ? "true" : "false");

    if (modKey === "uvvis") {
      if (isBatch) {
        const kinKind = el("uvvis-batch-analysis-kind")?.value || "degradation";
        fd.append("kinetics_mode", kinKind === "calibration" ? "calibration" : "degradation");
        const targetLam = el("uvvis-upload-target-lambda")?.value?.trim();
        if (targetLam) fd.append("target_wavelength_nm", targetLam);
        const upBase = el("uvvis-upload-baseline")?.value || "none";
        if (upBase === "als") fd.append("use_als_for_kinetics", "true");
      } else {
        fd.append("transition_type", el("uvvis-transition")?.value || "direct");
      }
    } else if (modKey === "xrd") {
      fd.append("anode", el("xrd-anode")?.value || "Cu");
      fd.append("shape_factor_k", el("xrd-k-factor")?.value || "0.9");
      fd.append("peak_sensitivity", el("xrd-sensitivity")?.value || "medium");
    } else if (modKey === "tga") {
      fd.append("mode", el("tga-mode")?.value || "tga");
      if (!isBatch && state.tga.selectedSegment != null) {
        fd.append("ramp_segment", String(state.tga.selectedSegment));
      }
    } else if (modKey === "chromatography") {
      fd.append("peak_sensitivity", el("chrom-sensitivity")?.value || "medium");
    }
    return fd;
  }

  async function runModuleAnalysis(modKey, preserveStudioStyles = false) {
    const app = global.LabApp;
    const cfg = MODULES[modKey];
    const pfx = cfg.prefix;
    const st = state[modKey];
    if (!st.files.length || !app) return;

    const isBatch = st.files.length >= 2;
    const endpoint = isBatch ? cfg.batchEndpoint : cfg.singleEndpoint;
    const errEl = el(`${pfx}-error-banner`);
    const stepEl = el(`${pfx}-loading-banner`);
    const btn = el(`${pfx}-analyze-btn`);
    errEl?.classList.add("hidden");
    const timers = app.startStepper(stepEl);
    if (btn) btn.disabled = true;

    try {
      const resp = await app.fetchWithTimeout(
        `${app.API_BASE_URL}${endpoint}`,
        { method: "POST", body: buildFormPayload(modKey, isBatch) },
        90000,
        { onRetry: (msg) => app.setStepperRetryMessage?.(stepEl, msg) }
      );
      const payload = await resp.json();
      if (!resp.ok) throw new Error(payload.detail || `İşlem başarısız (Kod: ${resp.status})`);
      app.markSystemReady();

      if (isBatch) {
        st.mode = "batch";
        st.batchResult = payload;
        st.result = null;
        renderBatchModuleResult(modKey, payload, preserveStudioStyles);
      } else {
        st.mode = "single";
        st.result = payload;
        st.batchResult = null;
        renderSingleModuleResult(modKey, payload, preserveStudioStyles);
      }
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

  /* ------------------ Populate Studio Series Builders ------------------ */
  function syncStudioFromSingleResult(modKey, data, preserveStyles) {
    const studio = ensureStudio(modKey);
    if (!studio) return;
    const sp = data.spectrum;
    const fn = data.file_info?.filename || "numune";
    let dataByView = {};

    if (modKey === "uvvis") {
      dataByView = {
        absorbance: { x: sp.wavelengths_nm, y: sp.absorbance },
        als_absorbance: { x: sp.wavelengths_nm, y: sp.als_corrected_absorbance || sp.absorbance },
        transmittance: { x: sp.wavelengths_nm, y: sp.transmittance_pct },
        tauc_direct: { x: sp.tauc_hv_ev, y: sp.tauc_direct_y },
        tauc_indirect: { x: sp.tauc_hv_ev, y: sp.tauc_indirect_y },
      };
    } else if (modKey === "xrd") {
      dataByView = {
        corrected: { x: sp.two_theta_deg, y: sp.intensity_corrected },
        raw: { x: sp.two_theta_deg, y: sp.intensity_raw },
      };
    } else if (modKey === "tga") {
      dataByView =
        data.mode === "dsc"
          ? { heat_flow: { x: sp.temperature_c, y: sp.heat_flow } }
          : { mass_pct: { x: sp.temperature_c, y: sp.mass_pct } };
    } else if (modKey === "chromatography") {
      dataByView = {
        corrected: { x: sp.retention_time, y: sp.signal_corrected },
        raw: { x: sp.retention_time, y: sp.signal_raw },
      };
    }

    studio.setSeries([{ filename: fn, dataByView }], preserveStyles);
  }

  function syncStudioFromBatchResult(modKey, data, preserveStyles) {
    const studio = ensureStudio(modKey);
    if (!studio) return;
    const items = (data.series || []).map((s) => {
      const sp = s.spectrum;
      let dataByView = {};
      if (modKey === "uvvis") {
        dataByView = {
          absorbance: { x: sp.wavelengths_nm, y: sp.absorbance },
          als_absorbance: { x: sp.wavelengths_nm, y: sp.als_corrected_absorbance || sp.absorbance },
          transmittance: { x: sp.wavelengths_nm, y: sp.transmittance_pct },
          tauc_direct: { x: sp.tauc_hv_ev, y: sp.tauc_direct_y },
          tauc_indirect: { x: sp.tauc_hv_ev, y: sp.tauc_indirect_y },
        };
      } else if (modKey === "xrd") {
        dataByView = {
          corrected: { x: sp.two_theta_deg, y: sp.intensity_corrected },
          raw: { x: sp.two_theta_deg, y: sp.intensity_raw },
        };
      } else if (modKey === "tga") {
        dataByView =
          data.mode === "dsc"
            ? { heat_flow: { x: sp.temperature_c, y: sp.heat_flow } }
            : { mass_pct: { x: sp.temperature_c, y: sp.mass_pct } };
      } else if (modKey === "chromatography") {
        dataByView = {
          corrected: { x: sp.retention_time, y: sp.signal_corrected },
          raw: { x: sp.retention_time, y: sp.signal_raw },
        };
      }
      return { filename: s.filename, label: s.series_label || undefined, dataByView };
    });
    studio.setSeries(items, preserveStyles);
    if (modKey === "xrd" && !preserveStyles && studio.setStacked) {
      studio.setStacked(true);
    }
  }

  /* ------------------ Unified Plot Renderers (Single & Multi-Series via Studio) ------------------ */
  function renderUvvisPlot() {
    const st = state.uvvis;
    const studio = st.studio;
    if (!studio || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);

    let viewKey = "absorbance";
    let defX = "Dalga Boyu (nm)";
    let defY = "Absorbans";
    let coordUnit = "nm";

    if (st.view === "tauc") {
      const transType = el("uvvis-transition")?.value || "direct";
      viewKey = transType === "direct" ? "tauc_direct" : "tauc_indirect";
      defX = "Foton Enerjisi hν (eV)";
      defY = transType === "direct" ? "(αhν)² (Doğrudan Geçiş)" : "(αhν)¹/² (Dolaylı Geçiş)";
      coordUnit = "eV";
    } else if (st.view === "transmittance") {
      viewKey = "transmittance";
      defY = "Geçirgenlik (%T)";
    }

    const t = (s) => (global.LabI18n?.translateString ? global.LabI18n.translateString(s) : s);
    const { traces, layoutOpts } = studio.buildPlotlyTracesAndLayoutOpts(viewKey, {
      defaultXTitle: t(defX),
      defaultYTitle: t(defY),
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });

    // Peak markers & Tauc tangent overlay for single spectrum
    if (st.mode === "single" && st.result && !studio.getStyle().stacked) {
      const d = st.result;
      if (st.view === "tauc") {
        const transType = el("uvvis-transition")?.value || d.tauc?.transition_type || "direct";
        const fit = transType === "direct" ? d.tauc.direct : d.tauc.indirect;
        if (fit?.fit_x?.length === 2) {
          traces.push({
            x: fit.fit_x,
            y: fit.fit_y,
            type: "scatter",
            mode: "lines+markers",
            name: `${global.LabI18n?.isEn?.() ? "Linear Tangent" : "Doğrusal Teğet"} (Eg = ${fit.eg_ev} eV)`,
            line: { color: pal.peakColor, width: 2.2, dash: "dash" },
            marker: { color: pal.peakColor, size: 7 },
          });
        }
      } else if (d.peaks?.length) {
        const topPks = d.peaks.slice(0, 8);
        traces.push({
          x: topPks.map((p) => p.wavelength_nm),
          y: topPks.map((p) => (st.view === "transmittance" ? p.transmittance_pct : p.absorbance)),
          type: "scatter",
          mode: "markers+text",
          name: global.LabI18n?.isEn?.() ? "λmax Peaks" : "λmax Pikleri",
          text: topPks.map((p) => `${p.wavelength_nm} nm`),
          textposition: st.view === "transmittance" ? "bottom center" : "top center",
          textfont: { size: 10, color: pal.peakTextColor },
          marker: { color: pal.peakColor, size: 7, symbol: "diamond" },
        });
      }
    }

    global.LabPlot.render("uvvis-plot", traces, layoutOpts);
    formatCoordPlaceholder("uvvis", coordUnit);
    global.LabPlot.attachCoordReadout("uvvis-plot", el("uvvis-coord-badge"), coordUnit);
  }

  function renderXrdPlot() {
    const st = state.xrd;
    const studio = st.studio;
    if (!studio || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);

    const viewKey = st.view === "raw" ? "raw" : "corrected";
    const { traces, layoutOpts } = studio.buildPlotlyTracesAndLayoutOpts(viewKey, {
      defaultXTitle: "2θ (Derece)",
      defaultYTitle: "Şiddet (a.u.)",
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });

    const activeSrc =
      st.mode === "batch" && st.batchResult?.series
        ? st.batchResult.series[st.selectedSeriesIdx || 0]
        : st.result;

    if (activeSrc && !studio.getStyle().stacked) {
      if (st.mode === "single" && st.view === "raw" && activeSrc.spectrum?.baseline) {
        traces.push({
          x: activeSrc.spectrum.two_theta_deg,
          y: activeSrc.spectrum.baseline,
          type: "scatter",
          mode: "lines",
          name: "Tahmini Amorf Arka Plan",
          line: { color: pal.secondaryLine, width: 1.5, dash: "dash" },
        });
      }
      if (activeSrc.peaks?.length && (st.mode === "single" || st.batchResult?.series?.length <= 4)) {
        const strong = [...activeSrc.peaks]
          .sort((a, b) => b.relative_intensity_pct - a.relative_intensity_pct)
          .slice(0, 10);
        traces.push({
          x: strong.map((p) => p.two_theta_deg),
          y: strong.map((p) => (st.view === "raw" ? p.intensity : p.intensity_corrected)),
          type: "scatter",
          mode: "markers+text",
          name: global.LabI18n?.isEn?.() ? "Bragg Peaks" : "Bragg Pikleri",
          text: strong.map((p) => `${p.two_theta_deg.toFixed(1)}°`),
          textposition: "top center",
          textfont: { size: 10, color: pal.peakTextColor },
          marker: { color: pal.peakColor, size: 7, symbol: "triangle-up" },
        });
      }

      if (st.selectedPhaseId && Array.isArray(activeSrc.phase_matches)) {
        const selPhase = activeSrc.phase_matches.find((ph) => ph.phase_id === st.selectedPhaseId);
        if (selPhase?.stick_2theta?.length) {
          const allY = traces.flatMap((t) => t.y || []).map((v) => Number(v) || 0);
          const yMaxScale = Math.max(...allY, 1) * 0.85;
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
            name: `${global.LabI18n?.isEn?.() ? "Reference Phase" : "Referans Faz"}: ${selPhase.phase_name}`,
            text: stickText,
            hoverinfo: "text",
            line: { color: pal.secondaryLine, width: 2.2 },
          });
        }
      }
    }

    global.LabPlot.render("xrd-plot", traces, layoutOpts);
    formatCoordPlaceholder("xrd", "°");
    global.LabPlot.attachCoordReadout("xrd-plot", el("xrd-coord-badge"), "°");
  }

  function renderTgaPlot() {
    const st = state.tga;
    const studio = st.studio;
    if (!studio || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);

    const isDsc = (st.batchResult?.mode || st.result?.mode) === "dsc";
    const viewKey = isDsc ? "heat_flow" : "mass_pct";
    const { traces, layoutOpts } = studio.buildPlotlyTracesAndLayoutOpts(viewKey, {
      defaultXTitle: "Sıcaklık (°C)",
      defaultYTitle: isDsc ? "Isı Akışı (mW veya a.u.)" : "Kalan Kütle (%)",
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });

    if (st.mode === "single" && st.result && !studio.getStyle().stacked) {
      const sp = st.result.spectrum;
      if (isDsc && sp.baseline) {
        traces.push({
          x: sp.temperature_c,
          y: sp.baseline,
          type: "scatter",
          mode: "lines",
          name: "Referans Çizgisi",
          line: { color: pal.secondaryLine, width: 1.4, dash: "dash" },
        });
      } else if (!isDsc && sp.dtg_pct_per_c) {
        traces.push({
          x: sp.temperature_c,
          y: sp.dtg_pct_per_c,
          type: "scatter",
          mode: "lines",
          name: "DTG (dm/dT)",
          yaxis: "y2",
          line: { color: pal.peakColor, width: 1.7, dash: "dot" },
        });
        layoutOpts.extraYAxis = { title: "DTG (%/°C)", color: pal.peakColor };
      }
    }

    global.LabPlot.render("tga-plot", traces, layoutOpts);
    formatCoordPlaceholder("tga", "°C");
    global.LabPlot.attachCoordReadout("tga-plot", el("tga-coord-badge"), "°C");
  }

  function renderChromPlot() {
    const st = state.chromatography;
    const studio = st.studio;
    if (!studio || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);

    const viewKey = st.view === "raw" ? "raw" : "corrected";
    const { traces, layoutOpts } = studio.buildPlotlyTracesAndLayoutOpts(viewKey, {
      defaultXTitle: "Alıkonma Süresi Rt (dk)",
      defaultYTitle: "Dedektör Sinyali (mAU / a.u.)",
      showGrid: st.showGrid,
      pubMode: st.pubMode,
    });

    if (st.mode === "single" && st.result && !studio.getStyle().stacked) {
      const d = st.result;
      if (st.view === "raw" && d.spectrum?.baseline) {
        traces.push({
          x: d.spectrum.retention_time,
          y: d.spectrum.baseline,
          type: "scatter",
          mode: "lines",
          name: "Taban Çizgisi",
          line: { color: pal.secondaryLine, width: 1.5, dash: "dash" },
        });
      }
      if (d.peaks?.length) {
        const top = [...d.peaks].sort((a, b) => b.area_pct - a.area_pct).slice(0, 12);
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
    }

    global.LabPlot.render("chrom-plot", traces, layoutOpts);
    formatCoordPlaceholder("chrom", "dk");
    global.LabPlot.attachCoordReadout("chrom-plot", el("chrom-coord-badge"), "dk");
  }

  function redrawModulePlot(modKey) {
    const st = state[modKey];
    if (!st.studio?.getSeries()?.length) return;
    if (modKey === "uvvis") renderUvvisPlot();
    if (modKey === "xrd") renderXrdPlot();
    if (modKey === "tga") renderTgaPlot();
    if (modKey === "chromatography") renderChromPlot();
  }

  /* ------------------ UV-Vis Multi-Series Kinetics & Beer-Lambert ------------------ */
  function initUvvisKineticsPanel(batchPayload) {
    const st = state.uvvis;
    const card = el("uvvis-kinetics-card");
    if (!card) return;
    card.classList.remove("hidden");

    const kin = batchPayload.kinetics;
    const lambdaInp = el("uvvis-kin-lambda");
    const baseSel = el("uvvis-kin-baseline");
    const refWrap = el("uvvis-kin-ref-wrap");
    const refInp = el("uvvis-kin-ref-nm");

    if (lambdaInp) lambdaInp.value = kin.target_wavelength_nm ?? "";
    if (baseSel) {
      baseSel.value = kin.use_als_for_kinetics ? "als" : kin.ref_baseline_nm != null ? "ref" : "none";
      refWrap?.classList.toggle("hidden", baseSel.value !== "ref");
    }
    if (refInp && kin.ref_baseline_nm != null) refInp.value = kin.ref_baseline_nm;

    const studioSeries = st.studio?.getSeries() || [];
    const studioByFile = new Map(studioSeries.map((s) => [s.filename, s]));
    st.kinRows = (kin.points || []).map((pt, idx) => ({
      index: idx + 1,
      filename: pt.filename,
      series_label: studioByFile.get(pt.filename)?.label || pt.series_label,
      role: pt.role,
      value: pt.value,
      unit: pt.unit || "",
      included_in_fit: Boolean(pt.included_in_fit),
      studioRef: studioByFile.get(pt.filename) || studioSeries[idx],
    }));

    recomputeUvvisKinetics();
  }

  function recomputeUvvisKinetics() {
    const st = state.uvvis;
    if (!st.kinRows.length) return;

    const targetNm = Number(el("uvvis-kin-lambda")?.value || 550);
    const baseMode = el("uvvis-kin-baseline")?.value || "none";
    const refNm = Number(el("uvvis-kin-ref-nm")?.value || 800);

    const aVals = st.kinRows.map((row) => {
      const ser = row.studioRef;
      if (!ser?.dataByView) return 0;
      const viewPts = baseMode === "als" ? ser.dataByView.als_absorbance || ser.dataByView.absorbance : ser.dataByView.absorbance;
      let a = linearInterp(viewPts.x, viewPts.y, targetNm);
      if (baseMode === "ref") {
        const rawPts = ser.dataByView.absorbance;
        a -= linearInterp(rawPts.x, rawPts.y, refNm);
      }
      return a;
    });

    // Reference C0 (A0): earliest zero_control -> else earliest included positive -> else #0
    let c0Idx = st.kinRows.findIndex((r) => r.role === "zero_control" || (r.value !== null && Math.abs(Number(r.value)) < 1e-12));
    if (c0Idx < 0) {
      c0Idx = st.kinRows.findIndex((r, idx) => r.role !== "pre_control" && aVals[idx] > 1e-6);
    }
    if (c0Idx < 0) c0Idx = 0;
    const a0 = Math.max(aVals[c0Idx], 1e-8);

    const computed = st.kinRows.map((row, idx) => {
      const a = aVals[idx];
      const cc0 = Math.max(0, a / a0);
      const rem = (1.0 - cc0) * 100.0;
      const lnVal = a > 1e-6 && a0 > 1e-6 ? Math.log(a0 / a) : null;
      return {
        ...row,
        absorbance: a,
        c_over_c0: cc0,
        removal_pct: rem,
        ln_c0_over_c: lnVal,
      };
    });

    const degPairs = computed
      .filter((p) => p.included_in_fit && p.value !== null && p.value !== "" && Number.isFinite(Number(p.value)) && p.ln_c0_over_c !== null)
      .map((p) => [Number(p.value), p.ln_c0_over_c]);
    const degFit = ordinaryLeastSquares(degPairs);

    const calPairs = computed
      .filter((p) => p.included_in_fit && p.value !== null && p.value !== "" && Number.isFinite(Number(p.value)))
      .map((p) => [Number(p.value), p.absorbance]);
    const calFit = ordinaryLeastSquares(calPairs);

    const maxRem = Math.max(
      ...computed.filter((p) => p.included_in_fit).map((p) => p.removal_pct),
      0
    );

    st.kinComputed = { targetNm, points: computed, degFit, calFit, maxRem };

    // KPI badges
    el("kin-kpi-k").textContent = degFit ? `${degFit.slope.toFixed(5)} dk⁻¹` : "-";
    el("kin-kpi-r2").textContent = degFit ? degFit.r2.toFixed(4) : "-";
    el("kin-kpi-t12").textContent = degFit && degFit.slope > 1e-8 ? `${(Math.log(2) / degFit.slope).toFixed(2)} dk` : "-";
    el("kin-kpi-rem").textContent = computed.some((p) => p.included_in_fit) ? `%${maxRem.toFixed(1)}` : "-";
    el("cal-kpi-summary").textContent = calFit ? `m=${calFit.slope.toFixed(5)} • R²=${calFit.r2.toFixed(4)}` : "-";

    // Scattering / baseline guidance when pseudo-first-order R² is low on raw absorbance
    let hintEl = el("uvvis-kin-scatter-hint");
    const kpiRow = el("uvvis-kin-kpis");
    if (!hintEl && kpiRow && kpiRow.parentNode) {
      hintEl = document.createElement("div");
      hintEl.id = "uvvis-kin-scatter-hint";
      hintEl.className = "alert alert-info hidden";
      hintEl.style.marginTop = "8px";
      kpiRow.parentNode.insertBefore(hintEl, kpiRow.nextSibling);
    }
    const blMode = el("uvvis-kin-baseline")?.value || "none";
    if (hintEl) {
      if (degFit && degFit.r2 < 0.8 && blMode === "none") {
        hintEl.textContent =
          "İpucu: 1. derece uyum düşük (R² < 0.80). Numunede ışık saçılması veya bulanıklık varsa Taban Düzeltme (800 nm Referans veya ALS) seçip 'Tablo & Fiti Güncelle' butonuna basın.";
        hintEl.classList.remove("hidden");
      } else {
        hintEl.classList.add("hidden");
      }
    }

    renderUvvisKinTable(computed);
    renderUvvisKineticsPlot();
    updateBeerLambertPrediction();
  }

  function renderUvvisKinTable(points) {
    const body = el("uvvis-kin-table-body");
    if (!body) return;
    body.innerHTML = points
      .map(
        (p, idx) => `
        <tr>
          <td class="mono">${idx + 1}</td>
          <td><strong>${esc(p.series_label)}</strong><div class="meta-line">${p.role === "pre_control" ? "KÖ (Kontrol Öncesi)" : p.role === "zero_control" ? "t=0 / KS" : esc(p.unit || "Nokta")}</div></td>
          <td><input type="number" step="any" class="kin-val-inp" data-kidx="${idx}" value="${p.value ?? ""}" placeholder="Değer" /></td>
          <td class="mono">${p.absorbance.toFixed(4)}</td>
          <td class="mono"><strong>${p.c_over_c0.toFixed(4)}</strong></td>
          <td class="mono">%${p.removal_pct.toFixed(1)}</td>
          <td class="mono">${p.ln_c0_over_c != null ? p.ln_c0_over_c.toFixed(4) : "—"}</td>
          <td><input type="checkbox" class="kin-inc-chk" data-kidx="${idx}" ${p.included_in_fit ? "checked" : ""} /></td>
        </tr>
      `
      )
      .join("");
  }

  function renderUvvisKineticsPlot() {
    const st = state.uvvis;
    const kc = st.kinComputed;
    if (!kc || !global.LabPlot) return;
    const pal = global.LabPlot.getPalette(st.pubMode);
    const pts = kc.points.filter((p) => p.included_in_fit && p.value !== null && Number.isFinite(Number(p.value)));

    el("uvvis-beer-calc-box")?.classList.toggle("hidden", st.kinTab !== "beer");

    if (st.kinTab === "first") {
      const validPts = pts.filter((p) => p.ln_c0_over_c !== null);
      const traces = [
        {
          x: validPts.map((p) => Number(p.value)),
          y: validPts.map((p) => p.ln_c0_over_c),
          type: "scatter",
          mode: "markers+text",
          name: "Deneysel ln(C₀/C)",
          text: validPts.map((p) => p.series_label),
          textposition: "top center",
          marker: { color: pal.primaryLine, size: 9 },
        },
      ];
      if (kc.degFit) {
        traces.push({
          x: kc.degFit.fitX,
          y: kc.degFit.fitY,
          type: "scatter",
          mode: "lines",
          name: `Lineer Fit (k = ${kc.degFit.slope.toFixed(5)}, R² = ${kc.degFit.r2.toFixed(4)})`,
          line: { color: pal.peakColor, width: 2.2, dash: "dash" },
        });
      }
      global.LabPlot.render("uvvis-kinetics-plot", traces, {
        xTitle: "Süre (dk)",
        yTitle: "ln(C₀ / C)",
        showGrid: st.showGrid,
        pubMode: st.pubMode,
      });
    } else if (st.kinTab === "beer") {
      const traces = [
        {
          x: pts.map((p) => Number(p.value)),
          y: pts.map((p) => p.absorbance),
          type: "scatter",
          mode: "markers+text",
          name: "Kalibrasyon Standartları",
          text: pts.map((p) => p.series_label),
          textposition: "top center",
          marker: { color: pal.primaryLine, size: 9 },
        },
      ];
      if (kc.calFit) {
        traces.push({
          x: kc.calFit.fitX,
          y: kc.calFit.fitY,
          type: "scatter",
          mode: "lines",
          name: `y = ${kc.calFit.slope.toFixed(4)}x + ${kc.calFit.intercept.toFixed(4)} (R²=${kc.calFit.r2.toFixed(4)})`,
          line: { color: pal.secondaryLine, width: 2.2, dash: "dash" },
        });
      }
      global.LabPlot.render("uvvis-kinetics-plot", traces, {
        xTitle: "Derişim (C)",
        yTitle: `Absorbans (${kc.targetNm} nm)`,
        showGrid: st.showGrid,
        pubMode: st.pubMode,
      });
    } else {
      const traces = [
        {
          x: pts.map((p) => Number(p.value)),
          y: pts.map((p) => p.c_over_c0),
          type: "scatter",
          mode: "lines+markers",
          name: "C / C₀",
          line: { color: pal.primaryLine, width: 2.3 },
          marker: { size: 8 },
        },
        {
          x: pts.map((p) => Number(p.value)),
          y: pts.map((p) => p.removal_pct),
          type: "scatter",
          mode: "lines+markers",
          name: "% Giderim",
          yaxis: "y2",
          line: { color: pal.secondaryLine, width: 2.0, dash: "dot" },
          marker: { size: 7, symbol: "diamond" },
        },
      ];
      global.LabPlot.render("uvvis-kinetics-plot", traces, {
        xTitle: "Süre (dk)",
        yTitle: "C / C₀",
        showGrid: st.showGrid,
        pubMode: st.pubMode,
        extraYAxis: { title: "Giderim (%)", color: pal.secondaryLine },
      });
    }
  }

  function updateBeerLambertPrediction() {
    const out = el("cal-predicted-conc");
    const inp = el("cal-unknown-abs");
    if (!out || !inp) return;
    const fit = state.uvvis.kinComputed?.calFit;
    const raw = inp.value.trim();
    if (!raw || !fit || Math.abs(fit.slope) < 1e-12) {
      out.textContent = "-";
      return;
    }
    const cVal = (Number(raw) - fit.intercept) / fit.slope;
    out.textContent = Number.isFinite(cVal) ? `${cVal.toFixed(4)}` : "-";
  }

  /* ------------------ Shared Table Helpers ------------------ */
  function renderXrdPhasesTable(data) {
    const tbody = el("xrd-phases-body");
    if (!tbody) return;
    const matches = data?.phase_matches || [];
    if (!matches.length) {
      tbody.innerHTML = `<tr><td colspan="7">±0.04 Å d-toleransı içinde eşleşen aday kristal faz bulunamadı.</td></tr>`;
      return;
    }
    tbody.innerHTML = matches
      .map((ph, idx) => {
        const isActive = state.xrd.selectedPhaseId === ph.phase_id;
        return `
          <tr class="${isActive ? "peak-row-active" : ""}">
            <td class="mono"><strong>${idx + 1}</strong></td>
            <td><strong>${esc(ph.phase_name)}</strong><div class="meta-line">${esc(ph.reference_code)}</div></td>
            <td><span class="hint-cat-pill">${esc(ph.category || "İnorganik")}</span></td>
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

  function renderTgaThermalHints(tgaData) {
    const card = el("tga-hints-card");
    const body = el("tga-hints-body");
    const disc = el("tga-hints-disclaimer");
    const badge = el("tga-hints-count-badge");
    if (!card || !body) return;
    const hints = tgaData?.thermal_hints;
    const cands = hints?.candidate_materials || [];
    if (!hints || !cands.length) {
      card.classList.add("hidden");
      body.innerHTML = "";
      return;
    }
    if (disc && hints.disclaimer) disc.textContent = hints.disclaimer;
    if (badge && hints.n_reference_materials) {
      badge.textContent = `${hints.n_reference_materials} Referans Madde Taranır`;
    }
    body.innerHTML = cands
      .map((c) => {
        const resTxt = c.expected_residue_pct ? ` • Beklenen kalıntı: %${c.expected_residue_pct[0]}–${c.expected_residue_pct[1]}` : "";
        const bullets = (c.highlights || []).map((h) => `<li>${esc(h)}</li>`).join("");
        return `
          <div class="hint-card-item">
            <div class="hint-card-head">
              <div>
                <strong>${esc(c.material)}</strong>
                <div class="meta-line mono">Uyum: ${c.match_score}${resTxt}</div>
              </div>
              <span class="hint-cat-pill">${esc(c.category)}</span>
            </div>
            ${bullets ? `<ul class="hint-bullets">${bullets}</ul>` : ""}
          </div>
        `;
      })
      .join("");
    card.classList.remove("hidden");
  }

  function renderXrdSingleDetails(xrdData) {
    if (!xrdData) return;
    el("xrd-table-body").innerHTML = xrdData.peaks?.length
      ? xrdData.peaks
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
    renderXrdPhasesTable(xrdData);
  }

  /* ------------------ Single Result Renderer ------------------ */
  function renderSingleModuleResult(modKey, data, preserveStudioStyles) {
    const app = global.LabApp;
    const pfx = MODULES[modKey].prefix;
    el(`${pfx}-results`).classList.remove("hidden");
    const fi = data.file_info;
    const sheetPart = fi.sheet_name ? ` • Sekme: ${fi.sheet_name}` : "";

    syncStudioFromSingleResult(modKey, data, preserveStudioStyles);

    if (modKey === "uvvis") {
      el("uvvis-kinetics-card")?.classList.add("hidden");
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
      el("xrd-batch-card")?.classList.add("hidden");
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
      renderXrdSingleDetails(data);
    } else if (modKey === "tga") {
      el("tga-batch-card")?.classList.add("hidden");
      const sm = data.summary;
      const segs = Array.isArray(data.segments) ? data.segments : [];
      const segBar = el("tga-segment-bar");
      const segSel = el("tga-segment-select");
      let segPart = "";
      if (segBar && segSel) {
        if (segs.length >= 2) {
          segSel.innerHTML = segs
            .map(
              (sg) =>
                `<option value="${sg.index}">${esc(sg.label)} (${sg.t_start_c} → ${sg.t_end_c} °C, ${sg.n_points} nokta)</option>`
            )
            .join("");
          segSel.value = String(data.active_segment || 1);
          state.tga.selectedSegment = data.active_segment || 1;
          segBar.classList.remove("hidden");
          const activeObj = segs.find((s) => s.index === (data.active_segment || 1));
          if (activeObj) segPart = ` • Segment: ${activeObj.label}`;
        } else {
          segBar.classList.add("hidden");
          segSel.innerHTML = "";
        }
      }
      const driftPart = fi.drift_note ? ` • ${fi.drift_note}` : "";
      el("tga-meta-summary").textContent =
        `${fi.filename} • ${fi.n_points} nokta (${fi.temp_range_c[0]}–${fi.temp_range_c[1]} °C)${sheetPart}${segPart} • Mod: ${data.mode.toUpperCase()}${driftPart}`;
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
      renderTgaThermalHints(data);
    } else if (modKey === "chromatography") {
      el("chrom-batch-card")?.classList.add("hidden");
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

    global.LabI18n?.applyToDom?.(el(`${pfx}-results`));
    el(`${pfx}-results`).scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ------------------ Batch Multi-Series Result Renderer ------------------ */
  function renderBatchModuleResult(modKey, data, preserveStudioStyles) {
    const app = global.LabApp;
    const pfx = MODULES[modKey].prefix;
    el(`${pfx}-results`).classList.remove("hidden");

    syncStudioFromBatchResult(modKey, data, preserveStudioStyles);
    const refSer = data.series?.[0];

    if (modKey === "uvvis") {
      const sm = data.summary;
      el("uvvis-meta-summary").textContent =
        `${data.n_series} UV-Vis serisi (doğal sıra) • Ortak aralık: ${data.shared_range_nm[0]}–${data.shared_range_nm[1]} nm`;
      el("uvvis-kpi-1").textContent = refSer?.summary?.eg_selected_ev != null ? `${refSer.summary.eg_selected_ev} eV` : "-";
      el("uvvis-kpi-1-sub").textContent = `${refSer?.filename || "İlk seri"} Tauc Eg`;
      el("uvvis-kpi-2").textContent = sm.target_wavelength_nm != null ? `${sm.target_wavelength_nm} nm` : "-";
      el("uvvis-kpi-2-sub").textContent = `C₀ Abs: ${sm.c0_absorbance ?? "-"}`;
      el("uvvis-kpi-3").textContent = sm.max_removal_pct != null ? `%${sm.max_removal_pct}` : `${data.n_series} Seri`;
      el("uvvis-kpi-3-sub").textContent = "Maks. Bozunma / Giderim";
      el("uvvis-kpi-4").textContent = sm.rate_constant_k != null ? `k = ${sm.rate_constant_k}` : "-";
      el("uvvis-kpi-4-sub").textContent = sm.kinetics_r2 != null ? `R² = ${sm.kinetics_r2}` : "Kinetik Fit";
      renderUvvisPlot();
      const uvKinKind = el("uvvis-batch-analysis-kind")?.value || "degradation";
      if (uvKinKind === "compare") {
        el("uvvis-kinetics-card")?.classList.add("hidden");
        state.uvvis.kinComputed = null;
      } else {
        state.uvvis.kinTab = uvKinKind === "calibration" ? "beer" : "deg";
        document.querySelectorAll("[data-kin-tab]").forEach((b) => {
          b.classList.toggle("active", b.dataset.kinTab === state.uvvis.kinTab);
        });
        initUvvisKineticsPanel(data);
      }
      el("uvvis-table-body").innerHTML = refSer?.peaks?.length
        ? refSer.peaks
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
        : `<tr><td colspan="5">Pik bulunamadı.</td></tr>`;
    } else if (modKey === "xrd") {
      const sm = data.summary;
      state.xrd.selectedSeriesIdx = 0;
      state.xrd.selectedPhaseId = refSer?.phase_matches?.[0]?.phase_id || null;
      el("xrd-meta-summary").textContent = `${data.n_series} XRD difraktogramı • Anod: ${sm.anode} Kα (λ = ${data.wavelength_angstrom} Å)`;
      el("xrd-kpi-1").textContent = sm.mean_crystallite_across_series_nm != null ? `${sm.mean_crystallite_across_series_nm} nm` : "-";
      el("xrd-kpi-1-sub").textContent = "Seriler Ort. Kristalit D";
      el("xrd-kpi-2").textContent = sm.mean_crystallinity_pct != null ? `%${sm.mean_crystallinity_pct}` : "-";
      el("xrd-kpi-2-sub").textContent = "Ort. Kristallik İndeksi";
      el("xrd-kpi-3").textContent = `${data.n_series} Seri`;
      el("xrd-kpi-3-sub").textContent = sm.primary_phase_candidate || "Çoklu Faz Analizi";
      el("xrd-kpi-4").textContent = `${sm.anode} Kα`;
      el("xrd-kpi-4-sub").textContent = `λ = ${data.wavelength_angstrom} Å`;
      renderXrdPlot();
      renderXrdSingleDetails(refSer);

      el("xrd-batch-card")?.classList.remove("hidden");
      el("xrd-batch-table-body").innerHTML = (data.comparison_table || [])
        .map(
          (row, idx) => `
          <tr class="${idx === 0 ? "peak-row-active" : ""}">
            <td class="mono">${row.index}</td>
            <td><strong>${esc(row.filename)}</strong></td>
            <td class="mono">${row.strongest_2theta ?? "-"}°</td>
            <td class="mono">${row.d_spacing_a ?? "-"} Å</td>
            <td class="mono"><strong>${row.mean_crystallite_nm ?? "-"} nm</strong></td>
            <td class="mono">%${row.crystallinity_index_pct ?? "-"}</td>
            <td>${esc(row.top_phase_match || "-")} ${row.top_phase_score != null ? `(%${row.top_phase_score})` : ""}</td>
            <td class="no-print"><button type="button" class="chip-btn xrd-inspect-series-btn" data-ser-idx="${idx}">Pikleri Aç</button></td>
          </tr>
        `
        )
        .join("");
    } else if (modKey === "tga") {
      el("tga-hints-card")?.classList.add("hidden");
      el("tga-segment-bar")?.classList.add("hidden");
      el("tga-meta-summary").textContent = `${data.n_series} termogram • Mod: ${data.mode.toUpperCase()}`;
      el("tga-kpi-1").textContent = `${data.n_series} Seri`;
      el("tga-kpi-1-sub").textContent = `${data.mode.toUpperCase()} Çoklu Kıyas`;
      el("tga-kpi-2").textContent = refSer?.summary?.total_mass_loss_pct != null ? `%${refSer.summary.total_mass_loss_pct}` : "-";
      el("tga-kpi-2-sub").textContent = `${refSer?.filename || ""} Kaybı`;
      el("tga-kpi-3").textContent = data.summary.first_sample_t5_c != null ? `${data.summary.first_sample_t5_c} °C` : "-";
      el("tga-kpi-3-sub").textContent = "İlk Numune T₅%";
      el("tga-kpi-4").textContent = data.summary.last_sample_residue_pct != null ? `%${data.summary.last_sample_residue_pct}` : "-";
      el("tga-kpi-4-sub").textContent = "Son Numune Kalıntı";
      renderTgaPlot();

      el("tga-batch-card")?.classList.remove("hidden");
      if (data.mode === "tga") {
        el("tga-batch-table-head").innerHTML = `<tr><th>#</th><th>Dosya</th><th>T₅% (°C)</th><th>T₅₀% (°C)</th><th>Maks. DTG (°C)</th><th>Toplam Kayıp (%)</th><th>Kalıntı (%)</th></tr>`;
        el("tga-batch-table-body").innerHTML = (data.comparison_table || [])
          .map(
            (r) => `<tr>
              <td class="mono">${r.index}</td>
              <td><strong>${esc(r.filename)}</strong></td>
              <td class="mono">${r.t_5pct_c ?? "—"}</td>
              <td class="mono">${r.t_50pct_c ?? "—"}</td>
              <td class="mono">${r.t_max_dtg_c ?? "—"}</td>
              <td class="mono">%${r.total_loss_pct}</td>
              <td class="mono">%${r.residue_pct}</td>
            </tr>`
          )
          .join("");
      } else {
        el("tga-batch-table-head").innerHTML = `<tr><th>#</th><th>Dosya</th><th>Olay Sayısı</th><th>Baskın Pik (°C)</th><th>Yön</th></tr>`;
        el("tga-batch-table-body").innerHTML = (data.comparison_table || [])
          .map(
            (r) => `<tr>
              <td class="mono">${r.index}</td>
              <td><strong>${esc(r.filename)}</strong></td>
              <td class="mono">${r.n_peaks}</td>
              <td class="mono">${r.dominant_peak_c ?? "—"}</td>
              <td>${esc(r.dominant_direction || "—")}</td>
            </tr>`
          )
          .join("");
      }
      el("tga-table-head").innerHTML = `<tr><th>Basamak / Pik</th><th>Değer 1</th><th>Değer 2</th><th>Değer 3</th></tr>`;
      el("tga-table-body").innerHTML = `<tr><td colspan="4">Çoklu seri özetleri yukarıdaki Termal Kararlılık tablosunda sunulmuştur.</td></tr>`;
    } else if (modKey === "chromatography") {
      el("chrom-meta-summary").textContent = `${data.n_series} kromatogram • Ortak alıkonma takibi (±0.2 dk)`;
      el("chrom-kpi-1").textContent = `${data.n_series} Seri`;
      el("chrom-kpi-1-sub").textContent = "Çoklu Enjeksiyon";
      el("chrom-kpi-2").textContent = `${data.summary.n_tracked_rt_windows || 0} Pencere`;
      el("chrom-kpi-2-sub").textContent = "İzlenen Ortak Pik";
      el("chrom-kpi-3").textContent = data.summary.first_dominant_rt != null ? `${data.summary.first_dominant_rt} dk` : "-";
      el("chrom-kpi-3-sub").textContent = "İlk Seri Ana Pik";
      el("chrom-kpi-4").textContent = refSer?.summary?.mean_plates_n != null ? refSer.summary.mean_plates_n.toLocaleString("tr-TR") : "-";
      el("chrom-kpi-4-sub").textContent = "İlk Seri Plaka (N)";
      renderChromPlot();

      el("chrom-batch-card")?.classList.remove("hidden");
      const seriesHeaders = (data.series || []).map((s, i) => `<th>#${i + 1} ${esc(s.series_label || s.filename)} (% Alan)</th>`).join("");
      el("chrom-batch-tracking-head").innerHTML = `<tr><th>Ort. Rt (dk)</th>${seriesHeaders}</tr>`;
      el("chrom-batch-tracking-body").innerHTML = (data.common_peak_tracking || []).length
        ? data.common_peak_tracking
            .map((row) => {
              const cells = (row.samples || [])
                .map((sp) => `<td class="mono">${sp.area_pct > 0 ? `%${sp.area_pct.toFixed(1)} (${sp.area.toFixed(1)})` : "—"}</td>`)
                .join("");
              return `<tr><td class="mono"><strong>${row.rt_center.toFixed(2)} dk</strong></td>${cells}</tr>`;
            })
            .join("")
        : `<tr><td colspan="${(data.series?.length || 1) + 1}">Ortak alıkonma penceresi bulunamadı.</td></tr>`;

      el("chrom-table-body").innerHTML = (data.comparison_table || [])
        .map(
          (r) => `<tr>
            <td class="mono"><strong>#${r.index}</strong></td>
            <td class="mono">${r.dominant_rt ?? "-"}</td>
            <td>${esc(r.filename)}</td>
            <td class="mono">${r.total_area}</td>
            <td class="mono">%${r.dominant_area_pct ?? "-"}</td>
            <td class="mono">—</td>
            <td class="mono">${r.mean_plates_n ?? "-"}</td>
            <td class="mono">${r.min_adjacent_rs ?? "-"}</td>
          </tr>`
        )
        .join("");
    }

    const aiKey = modKey === "chromatography" ? "chrom" : modKey;
    const thesisBtn = el(`${aiKey}-copy-thesis-btn`);
    if (thesisBtn) thesisBtn.dataset.defaultLabel = "Tez Özetini Kopyala";
    app.renderAiSection(
      data.ai_interpretation,
      el(`${aiKey}-ai-content`),
      el(`${aiKey}-ai-badge`),
      "Yapay zeka yorumu kapatıldı; çoklu seri sayısal özetleri gösteriliyor.",
      el(`${aiKey}-copy-ai-btn`),
      thesisBtn
    );

    global.LabI18n?.applyToDom?.(el(`${pfx}-results`));
    el(`${pfx}-results`).scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ------------------ CSV Exports ------------------ */
  function downloadCsvRows(headers, rows, filename) {
    const csvCell = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
    const csv = "\uFEFF" + [headers.map(csvCell).join(","), ...rows.map((r) => r.map(csvCell).join(","))].join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
  }

  function exportCsvForModule(modKey) {
    const st = state[modKey];
    const data = st.result;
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
    const baseName = (data.file_info?.filename || modKey).replace(/\.[^/.]+$/, "");
    downloadCsvRows(headers, items.map(rowFn), `${baseName}_${cfg.csvSuffix}.csv`);
  }

  /* ------------------ Module Event Wiring ------------------ */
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
        if (fi.files?.length) {
          setModuleFiles(modKey, fi.files);
          fi.value = "";
        }
      });
      dz.addEventListener("dragover", (e) => {
        e.preventDefault();
        dz.classList.add("drag-over");
      });
      dz.addEventListener("dragleave", () => dz.classList.remove("drag-over"));
      dz.addEventListener("drop", (e) => {
        e.preventDefault();
        dz.classList.remove("drag-over");
        if (e.dataTransfer.files?.length) setModuleFiles(modKey, e.dataTransfer.files);
      });
    }

    el(`${idPrefix}-single-clear-btn`)?.addEventListener("click", (e) => {
      e.stopPropagation();
      clearModuleFiles(modKey);
    });
    el(`${idPrefix}-clear-btn`)?.addEventListener("click", () => clearModuleFiles(modKey));
    el(`${idPrefix}-add-btn`)?.addEventListener("click", () => fi?.click());

    el(`${idPrefix}-batch-sheets-wrap`)?.addEventListener("change", (e) => {
      const sel = e.target.closest(".mod-batch-sheet-sel");
      if (!sel) return;
      state[modKey].sheetSelections[Number(sel.dataset.fileIdx)] = sel.value;
    });

    analyzeBtn?.addEventListener("click", () => runModuleAnalysis(modKey, false));
    el(`${idPrefix}-csv-btn`)?.addEventListener("click", () => exportCsvForModule(modKey));
    el(`${idPrefix}-print-btn`)?.addEventListener("click", () => window.print());

    el(`${idPrefix}-pub-btn`)?.addEventListener("click", (e) => {
      state[modKey].pubMode = !state[modKey].pubMode;
      e.currentTarget.setAttribute("aria-pressed", state[modKey].pubMode ? "true" : "false");
      e.currentTarget.classList.toggle("active", state[modKey].pubMode);
      redrawModulePlot(modKey);
    });
    el(`${idPrefix}-grid-btn`)?.addEventListener("click", (e) => {
      state[modKey].showGrid = !state[modKey].showGrid;
      e.currentTarget.setAttribute("aria-pressed", state[modKey].showGrid ? "true" : "false");
      e.currentTarget.classList.toggle("active", state[modKey].showGrid);
      redrawModulePlot(modKey);
    });
    el(`${idPrefix}-png-btn`)?.addEventListener("click", () => {
      global.LabPlot?.downloadImage(`${idPrefix}-plot`, "png", `${idPrefix}_grafik`);
    });
    el(`${idPrefix}-svg-btn`)?.addEventListener("click", () => {
      global.LabPlot?.downloadImage(`${idPrefix}-plot`, "svg", `${idPrefix}_grafik`);
    });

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
        const src =
          state.xrd.mode === "batch" && state.xrd.batchResult?.series
            ? state.xrd.batchResult.series[state.xrd.selectedSeriesIdx || 0]
            : state.xrd.result;
        if (!btn || !src) return;
        const pid = btn.dataset.phaseId;
        state.xrd.selectedPhaseId = state.xrd.selectedPhaseId === pid ? null : pid;
        renderXrdPhasesTable(src);
        renderXrdPlot();
      });
      el("xrd-batch-table-body")?.addEventListener("click", (e) => {
        const btn = e.target.closest(".xrd-inspect-series-btn[data-ser-idx]");
        if (!btn || !state.xrd.batchResult?.series) return;
        const idx = Number(btn.dataset.serIdx);
        state.xrd.selectedSeriesIdx = idx;
        const ser = state.xrd.batchResult.series[idx];
        state.xrd.selectedPhaseId = ser?.phase_matches?.[0]?.phase_id || null;
        document.querySelectorAll("#xrd-batch-table-body tr").forEach((tr, rIdx) => {
          tr.classList.toggle("peak-row-active", rIdx === idx);
        });
        renderXrdSingleDetails(ser);
        renderXrdPlot();
      });
      el("xrd-batch-csv-btn")?.addEventListener("click", () => {
        const rows = state.xrd.batchResult?.comparison_table || [];
        if (!rows.length) return;
        downloadCsvRows(
          ["Sira", "Dosya", "En Guclu 2Theta", "Bragg d (A)", "Kristalit D (nm)", "Kristallik (%)", "Aday Faz", "Faz Skoru (%)"],
          rows.map((r) => [r.index, r.filename, r.strongest_2theta, r.d_spacing_a, r.mean_crystallite_nm, r.crystallinity_index_pct, r.top_phase_match || "-", r.top_phase_score ?? "-"]),
          "xrd_coklu_seri_karsilastirma.csv"
        );
      });
    }

    if (modKey === "tga") {
      el("tga-segment-select")?.addEventListener("change", () => {
        const val = Number(el("tga-segment-select").value);
        if (Number.isInteger(val) && val >= 1) {
          state.tga.selectedSegment = val;
          runModuleAnalysis("tga", true);
        }
      });
      el("tga-batch-csv-btn")?.addEventListener("click", () => {
        const b = state.tga.batchResult;
        if (!b?.comparison_table?.length) return;
        if (b.mode === "tga") {
          downloadCsvRows(
            ["Sira", "Dosya", "T5% (°C)", "T50% (°C)", "Maks DTG (°C)", "Toplam Kayip (%)", "Kalinti (%)"],
            b.comparison_table.map((r) => [r.index, r.filename, r.t_5pct_c ?? "-", r.t_50pct_c ?? "-", r.t_max_dtg_c ?? "-", r.total_loss_pct, r.residue_pct]),
            "tga_termal_kararlilik.csv"
          );
        } else {
          downloadCsvRows(
            ["Sira", "Dosya", "Olay Sayisi", "Baskin Pik (°C)", "Yon"],
            b.comparison_table.map((r) => [r.index, r.filename, r.n_peaks, r.dominant_peak_c ?? "-", r.dominant_direction || "-"]),
            "dsc_coklu_karsilastirma.csv"
          );
        }
      });
    }

    if (modKey === "chromatography") {
      el("chrom-batch-csv-btn")?.addEventListener("click", () => {
        const b = state.chromatography.batchResult;
        if (!b?.common_peak_tracking?.length) return;
        const headers = ["Ort. Rt (dk)", ...(b.series || []).map((s) => `${s.series_label} (% Alan)`)];
        const rows = b.common_peak_tracking.map((row) => [
          row.rt_center,
          ...(row.samples || []).map((sp) => sp.area_pct),
        ]);
        downloadCsvRows(headers, rows, "hplc_gc_pik_takibi.csv");
      });
    }
  }

  function wireUvvisKineticsUi() {
    document.querySelectorAll("[data-kin-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-kin-tab]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.uvvis.kinTab = btn.dataset.kinTab;
        renderUvvisKineticsPlot();
      });
    });

    el("uvvis-kin-baseline")?.addEventListener("change", () => {
      const m = el("uvvis-kin-baseline").value;
      el("uvvis-kin-ref-wrap")?.classList.toggle("hidden", m !== "ref");
      recomputeUvvisKinetics();
    });
    el("uvvis-kin-recalc-btn")?.addEventListener("click", recomputeUvvisKinetics);
    el("uvvis-kin-lambda")?.addEventListener("change", recomputeUvvisKinetics);
    el("uvvis-kin-ref-nm")?.addEventListener("change", recomputeUvvisKinetics);
    el("cal-unknown-abs")?.addEventListener("input", updateBeerLambertPrediction);

    el("uvvis-kin-table-body")?.addEventListener("input", (e) => {
      const inp = e.target.closest(".kin-val-inp[data-kidx]");
      if (!inp) return;
      const idx = Number(inp.dataset.kidx);
      if (state.uvvis.kinRows[idx]) {
        const val = inp.value.trim();
        state.uvvis.kinRows[idx].value = val === "" ? null : Number(val);
        recomputeUvvisKinetics();
      }
    });
    el("uvvis-kin-table-body")?.addEventListener("change", (e) => {
      const chk = e.target.closest(".kin-inc-chk[data-kidx]");
      if (!chk) return;
      const idx = Number(chk.dataset.kidx);
      if (state.uvvis.kinRows[idx]) {
        state.uvvis.kinRows[idx].included_in_fit = Boolean(chk.checked);
        recomputeUvvisKinetics();
      }
    });

    el("uvvis-kin-csv-btn")?.addEventListener("click", () => {
      const kc = state.uvvis.kinComputed;
      if (!kc?.points?.length) return;
      downloadCsvRows(
        ["Sira", "Seri", "Sure / C", "A(lambda)", "C/C0", "Giderim (%)", "ln(C0/C)", "Dahil"],
        kc.points.map((p, idx) => [
          idx + 1,
          p.series_label,
          p.value ?? "",
          p.absorbance.toFixed(5),
          p.c_over_c0.toFixed(4),
          p.removal_pct.toFixed(2),
          p.ln_c0_over_c != null ? p.ln_c0_over_c.toFixed(5) : "",
          p.included_in_fit ? "Evet" : "Hayir",
        ]),
        `uvvis_kinetik_${kc.targetNm}nm.csv`
      );
    });
  }

  function init() {
    document.querySelectorAll(".module-subtabs .tab-btn[data-mod][data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchModuleSubtab(btn.dataset.mod, btn.dataset.subtab);
      });
    });
    ["uvvis", "xrd", "tga", "chromatography"].forEach((k) => {
      switchModuleSubtab(k, "single", { preserveFiles: true });
    });

    wireModule("uvvis", "uvvis");
    wireModule("xrd", "xrd");
    wireModule("tga", "tga");
    wireModule("chromatography", "chrom");
    wireUvvisKineticsUi();

    // 1-Click Universal Sample Data buttons for UV-Vis (Single + 4-pt Kinetics), XRD, TGA, HPLC
    const sampleBtnMap = [
      {
        btnId: "uvvis-try-sample-btn",
        modKey: "uvvis",
        loadFiles: async () => {
          if (state.uvvis.subtab === "batch") {
            const names = ["0_min.csv", "15_min.csv", "30_min.csv", "60_min.csv"];
            const arr = [];
            for (const nm of names) {
              const r = await fetch(`samples/demo_uvvis_kinetics/${nm}`);
              if (!r.ok) throw new Error(`Missing sample: ${nm}`);
              arr.push(new File([await r.blob()], nm, { type: "text/csv" }));
            }
            return arr;
          }
          const r = await fetch("samples/demo_uvvis_zno_tauc.csv");
          if (!r.ok) throw new Error("Missing UV-Vis sample");
          return [new File([await r.blob()], "demo_uvvis_zno_tauc.csv", { type: "text/csv" })];
        },
      },
      {
        btnId: "xrd-try-sample-btn",
        modKey: "xrd",
        loadFiles: async () => {
          const r = await fetch("samples/demo_xrd_quartz.xy");
          if (!r.ok) throw new Error("Missing XRD sample");
          return [new File([await r.blob()], "demo_xrd_quartz.xy", { type: "text/plain" })];
        },
      },
      {
        btnId: "tga-try-sample-btn",
        modKey: "tga",
        loadFiles: async () => {
          const r = await fetch("samples/demo_tga_polymer_caco3.csv");
          if (!r.ok) throw new Error("Missing TGA sample");
          return [new File([await r.blob()], "demo_tga_polymer_caco3.csv", { type: "text/csv" })];
        },
      },
      {
        btnId: "chrom-try-sample-btn",
        modKey: "chromatography",
        loadFiles: async () => {
          const r = await fetch("samples/demo_hplc_mixture.csv");
          if (!r.ok) throw new Error("Missing HPLC sample");
          return [new File([await r.blob()], "demo_hplc_mixture.csv", { type: "text/csv" })];
        },
      },
    ];

    sampleBtnMap.forEach(({ btnId, modKey, loadFiles }) => {
      el(btnId)?.addEventListener("click", async () => {
        const pfx = MODULES[modKey].prefix;
        const errEl = el(`${pfx}-error-banner`);
        try {
          const files = await loadFiles();
          if (el(`${pfx}-use-ai`)) el(`${pfx}-use-ai`).checked = false;
          setModuleFiles(modKey, files, { replace: true });
          await runModuleAnalysis(modKey, false);
          global.LabI18n?.applyToDom?.(el(`module-${modKey}`));
        } catch (err) {
          if (errEl) {
            errEl.textContent = err.message || "Sample load failed.";
            errEl.classList.remove("hidden");
          }
        }
      });
    });

    el("uvvis-transition")?.addEventListener("change", () => {
      const st = state.uvvis;
      if (st.result) {
        const isDir = el("uvvis-transition").value === "direct";
        const egVal = isDir ? st.result.summary.eg_direct_ev : st.result.summary.eg_indirect_ev;
        const r2Val = isDir ? st.result.tauc.direct.r2 : st.result.tauc.indirect.r2;
        el("uvvis-kpi-1").textContent = egVal != null ? `${egVal} eV` : "Belirgin Kenar Yok";
        el("uvvis-kpi-1-sub").textContent = isDir ? "Doğrudan Geçiş (n=2)" : "Dolaylı Geçiş (n=0.5)";
        el("uvvis-kpi-4").textContent = r2Val != null ? `R² = ${r2Val}` : "-";
        renderUvvisPlot();
      } else if (st.batchResult) {
        renderUvvisPlot();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", init);

  global.LabAnalytical = {
    getResult: (modKey) => state[modKey]?.batchResult || state[modKey]?.result || null,
    syncSubtabUI: (modKey) => {
      if (state[modKey]) {
        switchModuleSubtab(modKey, state[modKey].subtab || "single", { preserveFiles: true, keepRedirectNotice: true });
      }
    },
    redrawAll: () => ["uvvis", "xrd", "tga", "chromatography"].forEach((k) => {
      redrawModulePlot(k);
      if (k === "uvvis" && state.uvvis.kinComputed) renderUvvisKineticsPlot();
    }),
  };
})(window);
