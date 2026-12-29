// Evrensel Çoklu Seri Yöneticisi & OriginLab Tipi Grafik Stüdyosu (window.LabPlotStudio)
(function (global) {
  "use strict";

  const PALETTES = {
    time_gradient: ["#0f172a", "#0f5298", "#0d9488", "#d97706", "#dc2626"],
    viridis: ["#440154", "#3b528b", "#21918c", "#5ec962", "#f59e0b"],
    grayscale: ["#020617", "#334155", "#64748b", "#94a3b8", "#475569"],
    high_contrast: ["#0f5298", "#dc2626", "#059669", "#d97706", "#7c3aed", "#db2777", "#0891b2", "#4f46e5"],
  };

  function stripExtension(name) {
    return String(name || "Seri").replace(/\.[^/.]+$/, "").trim() || "Seri";
  }

  function naturalSortKey(filename) {
    const stem = stripExtension(filename).toLowerCase();
    if (/(?:^|[\s_\-.])k[oö](?:$|[\s_\-.])/.test(stem)) {
      return [0, -2.0, stem];
    }
    if (/(?:^|[\s_\-.])ks(?:$|[\s_\-.])/.test(stem)) {
      return [0, -1.0, stem];
    }
    const tokens = stem
      .split(/(\d+(?:[.,]\d+)?)/)
      .filter(Boolean)
      .map((part) => {
        if (/^\d+(?:[.,]\d+)?$/.test(part)) {
          const n = Number(part.replace(",", "."));
          if (Number.isFinite(n)) return [0, n];
        }
        return [1, part];
      });
    return [1, 0.0, tokens];
  }

  function compareNaturalKeys(aName, bName) {
    const ka = naturalSortKey(aName);
    const kb = naturalSortKey(bName);
    if (ka[0] !== kb[0]) return ka[0] - kb[0];
    if (ka[1] !== kb[1]) return ka[1] - kb[1];
    if (ka[0] === 0) return String(ka[2]).localeCompare(String(kb[2]), "tr");
    const ta = ka[2];
    const tb = kb[2];
    const len = Math.min(ta.length, tb.length);
    for (let i = 0; i < len; i += 1) {
      const [paType, paVal] = ta[i];
      const [pbType, pbVal] = tb[i];
      if (paType !== pbType) return paType - pbType;
      if (paType === 0 && paVal !== pbVal) return paVal - pbVal;
      if (paType === 1 && paVal !== pbVal) return String(paVal).localeCompare(String(pbVal), "tr");
    }
    return ta.length - tb.length;
  }

  function naturalSortFiles(fileList) {
    return Array.from(fileList || []).sort((fa, fb) => compareNaturalKeys(fa.name, fb.name));
  }

  function hexToRgb(hex) {
    const h = hex.replace("#", "");
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }

  function rgbToHex(r, g, b) {
    const c = (v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0");
    return `#${c(r)}${c(g)}${c(b)}`;
  }

  function samplePalette(paletteKey, idx, total) {
    const stops = PALETTES[paletteKey] || PALETTES.high_contrast;
    if (paletteKey === "high_contrast" || paletteKey === "grayscale") {
      return stops[idx % stops.length];
    }
    if (total <= 1) return stops[0];
    const t = idx / Math.max(total - 1, 1);
    const scaled = t * (stops.length - 1);
    const lo = Math.floor(scaled);
    const hi = Math.min(stops.length - 1, lo + 1);
    const frac = scaled - lo;
    const [r1, g1, b1] = hexToRgb(stops[lo]);
    const [r2, g2, b2] = hexToRgb(stops[hi]);
    return rgbToHex(r1 + (r2 - r1) * frac, g1 + (g2 - g1) * frac, b1 + (b2 - b1) * frac);
  }

  function buildStudioMarkup(instId, defaultX, defaultY, acceptAttr, allowReverseX, allowInvertY) {
    const esc = global.LabApp?.escapeHtml || ((x) => String(x || ""));
    return `
      <div class="studio-shell no-print" id="${instId}-shell">
        <div class="studio-top-bar">
          <div class="studio-top-left">
            <button type="button" class="chip-btn chip-btn-accent studio-add-btn" id="${instId}-add-btn">+ Seri Ekle</button>
            <input type="file" id="${instId}-add-input" multiple accept="${esc(acceptAttr)}" hidden />
            <div class="studio-layout-pills">
              <button type="button" class="chip-btn active" data-studio-layout="overlay">Üst Üste</button>
              <button type="button" class="chip-btn" data-studio-layout="stacked">Yığılmış (Stacked)</button>
            </div>
            <label class="studio-offset-wrap hidden" id="${instId}-offset-wrap">
              <span>Y-Ofset:</span>
              <input type="range" id="${instId}-offset-slider" min="0.2" max="2.5" step="0.1" value="1.1" />
              <span class="mono" id="${instId}-offset-val">1.1x</span>
            </label>
          </div>
          <div class="studio-top-right">
            <button type="button" class="chip-btn" id="${instId}-export-xy-btn">İşlenmiş X–Y CSV</button>
            <button type="button" class="chip-btn" id="${instId}-save-json-btn">Oturumu Kaydet (.json)</button>
            <button type="button" class="chip-btn" id="${instId}-load-json-btn">Oturum Yükle (.json)</button>
            <input type="file" id="${instId}-load-json-input" accept=".json" hidden />
          </div>
        </div>

        <details class="secondary-details studio-details" open>
          <summary>Seri Düzenleyici &amp; OriginLab Grafik Stüdyosu</summary>
          <div class="studio-grid">
            <div class="studio-panel">
              <div class="studio-panel-head">
                <strong>Seriler (<span id="${instId}-count">0</span>)</strong>
                <div class="studio-palette-row">
                  <span class="meta-line">1-Tık Palet:</span>
                  <button type="button" class="chip-btn" data-studio-pal="time_gradient">Zaman Gradyanı</button>
                  <button type="button" class="chip-btn" data-studio-pal="viridis">Viridis</button>
                  <button type="button" class="chip-btn" data-studio-pal="grayscale">Makale Siyah-Gri</button>
                  <button type="button" class="chip-btn" data-studio-pal="high_contrast">Yüksek Kontrast</button>
                </div>
              </div>
              <div class="table-wrap studio-table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Seri / Lejant Adı</th>
                      <th>Renk</th>
                      <th>Çizgi Stili</th>
                      <th>Kalınlık</th>
                      <th>Sıra / Görünürlük</th>
                    </tr>
                  </thead>
                  <tbody id="${instId}-series-body"></tbody>
                </table>
              </div>
            </div>

            <div class="studio-panel studio-customizer">
              <div class="studio-panel-head"><strong>Eksen &amp; Görünüm Özelleştirici</strong></div>
              <div class="studio-cust-grid">
                <div class="field-group">
                  <label for="${instId}-title">Grafik Ana Başlığı</label>
                  <input id="${instId}-title" type="text" placeholder="Örn: Numune Karşılaştırma Grafiği" />
                </div>
                <div class="field-group">
                  <label for="${instId}-xtitle">X Ekseni Başlığı</label>
                  <input id="${instId}-xtitle" type="text" value="" placeholder="${esc(defaultX)}" />
                </div>
                <div class="field-group">
                  <label for="${instId}-ytitle">Y Ekseni Başlığı</label>
                  <input id="${instId}-ytitle" type="text" value="" placeholder="${esc(defaultY)}" />
                </div>
                <div class="field-group">
                  <label for="${instId}-fontsize">Yazı Boyutu (pt)</label>
                  <input id="${instId}-fontsize" type="number" min="9" max="20" value="12" />
                </div>
                <div class="field-group">
                  <label for="${instId}-legendpos">Lejant Konumu</label>
                  <select id="${instId}-legendpos">
                    <option value="outside-top" selected>Grafik Dışı (Üst)</option>
                    <option value="inside-tr">Sağ Üst İç</option>
                    <option value="hidden">Gizli</option>
                  </select>
                </div>
                <div class="field-group">
                  <label>X Sınırı (Min – Max)</label>
                  <div class="bounds-pair">
                    <input id="${instId}-xmin" type="number" step="any" placeholder="Oto" />
                    <input id="${instId}-xmax" type="number" step="any" placeholder="Oto" />
                  </div>
                </div>
                <div class="field-group">
                  <label>Y Sınırı (Min – Max)</label>
                  <div class="bounds-pair">
                    <input id="${instId}-ymin" type="number" step="any" placeholder="Oto" />
                    <input id="${instId}-ymax" type="number" step="any" placeholder="Oto" />
                  </div>
                </div>
                <div class="studio-cust-toggles">
                  ${
                    allowReverseX
                      ? `<label class="checkbox-label"><input type="checkbox" id="${instId}-revx" checked /><span>X Ekseni Ters</span></label>`
                      : ""
                  }
                  ${
                    allowInvertY
                      ? `<label class="checkbox-label"><input type="checkbox" id="${instId}-invy" /><span>Y Ekseni Ters (Baş Aşağı)</span></label>`
                      : ""
                  }
                  <button type="button" class="btn btn-outline btn-sm" id="${instId}-reset-style-btn">Stili Sıfırla</button>
                </div>
              </div>
            </div>
          </div>
        </details>
      </div>
    `;
  }

  function createStudio(config) {
    const {
      mountId,
      moduleKey,
      acceptAttr = ".txt,.csv,.tsv,.asc,.dpt,.xlsx,.xls,.dx,.jdx",
      defaultXTitle = "X",
      defaultYTitle = "Y",
      defaultReverseX = false,
      defaultInvertY = false,
      getActiveViewKey,
      onRenderRequest,
      onSeriesChange,
      onAddFiles,
      onExportSessionExtra,
      onLoadSession,
    } = config;

    const instId = `studio-${moduleKey}`;
    const state = {
      series: [],
      style: {
        title: "",
        xTitle: defaultXTitle,
        yTitle: defaultYTitle,
        fontSize: 12,
        xMin: "",
        xMax: "",
        yMin: "",
        yMax: "",
        reverseX: defaultReverseX,
        invertY: defaultInvertY,
        legendPos: "outside-top",
        stacked: false,
        yOffsetRatio: 1.1,
      },
      paletteKey: "high_contrast",
    };

    const el = (sfx) => document.getElementById(`${instId}-${sfx}`);

    function ensureMounted() {
      const mount = document.getElementById(mountId);
      if (!mount) return false;
      if (!document.getElementById(`${instId}-shell`)) {
        mount.innerHTML = buildStudioMarkup(
          instId,
          defaultXTitle,
          defaultYTitle,
          acceptAttr,
          defaultReverseX,
          true
        );
        wireEvents();
      }
      return true;
    }

    function syncInputsFromStyle() {
      if (!ensureMounted()) return;
      if (el("title")) el("title").value = state.style.title || "";
      if (el("xtitle")) el("xtitle").value = state.style.xTitle || "";
      if (el("ytitle")) el("ytitle").value = state.style.yTitle || "";
      if (el("fontsize")) el("fontsize").value = String(state.style.fontSize || 12);
      if (el("legendpos")) el("legendpos").value = state.style.legendPos || "outside-top";
      if (el("xmin")) el("xmin").value = state.style.xMin ?? "";
      if (el("xmax")) el("xmax").value = state.style.xMax ?? "";
      if (el("ymin")) el("ymin").value = state.style.yMin ?? "";
      if (el("ymax")) el("ymax").value = state.style.yMax ?? "";
      if (el("revx")) el("revx").checked = Boolean(state.style.reverseX);
      if (el("invy")) el("invy").checked = Boolean(state.style.invertY);
      if (el("offset-slider")) el("offset-slider").value = String(state.style.yOffsetRatio || 1.1);
      if (el("offset-val")) el("offset-val").textContent = `${Number(state.style.yOffsetRatio || 1.1).toFixed(1)}x`;
      el("offset-wrap")?.classList.toggle("hidden", !state.style.stacked || state.series.length < 2);
      document.querySelectorAll(`#${instId}-shell [data-studio-layout]`).forEach((b) => {
        b.classList.toggle("active", b.dataset.studioLayout === (state.style.stacked ? "stacked" : "overlay"));
      });
    }

    function renderSeriesTable() {
      if (!ensureMounted()) return;
      const body = el("series-body");
      const cnt = el("count");
      if (cnt) cnt.textContent = String(state.series.length);
      if (!body) return;
      const esc = global.LabApp?.escapeHtml || ((x) => String(x || ""));

      if (!state.series.length) {
        body.innerHTML = `<tr><td colspan="6">Henüz yüklü seri yok.</td></tr>`;
        return;
      }

      body.innerHTML = state.series
        .map(
          (s, idx) => `
          <tr class="${s.visible ? "" : "series-row-hidden"}">
            <td class="mono">${idx + 1}</td>
            <td>
              <input type="text" class="studio-name-inp" data-s-idx="${idx}" value="${esc(s.label)}" maxlength="120" />
            </td>
            <td>
              <input type="color" class="studio-color-inp" data-s-idx="${idx}" value="${esc(s.color)}" title="Eğri rengi" />
            </td>
            <td>
              <select class="studio-dash-sel" data-s-idx="${idx}">
                <option value="solid" ${s.dash === "solid" ? "selected" : ""}>Düz</option>
                <option value="dash" ${s.dash === "dash" ? "selected" : ""}>Kesikli</option>
                <option value="dot" ${s.dash === "dot" ? "selected" : ""}>Noktalı</option>
              </select>
            </td>
            <td>
              <select class="studio-width-sel" data-s-idx="${idx}">
                ${[1.5, 2.0, 2.5, 3.0, 3.5]
                  .map((w) => `<option value="${w}" ${Math.abs(s.width - w) < 0.05 ? "selected" : ""}>${w.toFixed(1)} px</option>`)
                  .join("")}
              </select>
            </td>
            <td class="studio-row-actions">
              <button type="button" class="chip-btn" data-act="up" data-s-idx="${idx}" ${idx === 0 ? "disabled" : ""} title="Yukarı taşı">&uarr;</button>
              <button type="button" class="chip-btn" data-act="down" data-s-idx="${idx}" ${idx === state.series.length - 1 ? "disabled" : ""} title="Aşağı taşı">&darr;</button>
              <button type="button" class="chip-btn ${s.visible ? "active" : ""}" data-act="vis" data-s-idx="${idx}" title="Göster / Gizle">${s.visible ? "Gizle" : "Göster"}</button>
              <button type="button" class="chip-btn" data-act="del" data-s-idx="${idx}" ${state.series.length <= 1 ? "disabled" : ""} title="Seriyi sil">Sil</button>
            </td>
          </tr>
        `
        )
        .join("");

      el("offset-wrap")?.classList.toggle("hidden", !state.style.stacked || state.series.length < 2);
    }

    function wireEvents() {
      el("add-btn")?.addEventListener("click", () => el("add-input")?.click());
      el("add-input")?.addEventListener("change", async () => {
        const picked = Array.from(el("add-input").files || []);
        el("add-input").value = "";
        if (picked.length && typeof onAddFiles === "function") {
          await onAddFiles(picked);
        }
      });

      el("export-xy-btn")?.addEventListener("click", exportMultiSeriesCsv);
      el("save-json-btn")?.addEventListener("click", downloadSessionJson);
      el("load-json-btn")?.addEventListener("click", () => el("load-json-input")?.click());
      el("load-json-input")?.addEventListener("change", async () => {
        const f = el("load-json-input").files?.[0];
        el("load-json-input").value = "";
        if (!f) return;
        try {
          const parsed = JSON.parse(await f.text());
          if (!parsed || !Array.isArray(parsed.series) || parsed.series.length === 0) {
            throw new Error("Geçerli bir stüdyo oturum dosyası (.json) değil.");
          }
          state.series = parsed.series;
          state.style = { ...state.style, ...(parsed.style || {}) };
          syncInputsFromStyle();
          renderSeriesTable();
          if (typeof onLoadSession === "function") {
            onLoadSession(parsed);
          } else {
            onRenderRequest?.();
          }
        } catch (err) {
          alert(err.message || "Oturum dosyası yüklenemedi.");
        }
      });

      document.querySelectorAll(`#${instId}-shell [data-studio-layout]`).forEach((btn) => {
        btn.addEventListener("click", () => {
          state.style.stacked = btn.dataset.studioLayout === "stacked";
          syncInputsFromStyle();
          onRenderRequest?.();
        });
      });

      el("offset-slider")?.addEventListener("input", () => {
        state.style.yOffsetRatio = Number(el("offset-slider").value || 1.1);
        if (el("offset-val")) el("offset-val").textContent = `${state.style.yOffsetRatio.toFixed(1)}x`;
        if (state.style.stacked) onRenderRequest?.();
      });

      document.querySelectorAll(`#${instId}-shell [data-studio-pal]`).forEach((btn) => {
        btn.addEventListener("click", () => {
          applyPalette(btn.dataset.studioPal);
        });
      });

      const body = el("series-body");
      body?.addEventListener("input", (e) => {
        const idx = Number(e.target.dataset.sIdx);
        if (!Number.isInteger(idx) || !state.series[idx]) return;
        if (e.target.classList.contains("studio-name-inp")) {
          state.series[idx].label = e.target.value;
          onSeriesChange?.("rename", idx);
          onRenderRequest?.();
        } else if (e.target.classList.contains("studio-color-inp")) {
          state.series[idx].color = e.target.value;
          onRenderRequest?.();
        }
      });
      body?.addEventListener("change", (e) => {
        const idx = Number(e.target.dataset.sIdx);
        if (!Number.isInteger(idx) || !state.series[idx]) return;
        if (e.target.classList.contains("studio-dash-sel")) {
          state.series[idx].dash = e.target.value;
          onRenderRequest?.();
        } else if (e.target.classList.contains("studio-width-sel")) {
          state.series[idx].width = Number(e.target.value || 2.0);
          onRenderRequest?.();
        }
      });
      body?.addEventListener("click", (e) => {
        const btn = e.target.closest("button[data-act]");
        if (!btn) return;
        const idx = Number(btn.dataset.sIdx);
        const act = btn.dataset.act;
        if (act === "up" && idx > 0) {
          const [item] = state.series.splice(idx, 1);
          state.series.splice(idx - 1, 0, item);
          renderSeriesTable();
          onSeriesChange?.("reorder", idx - 1);
          onRenderRequest?.();
        } else if (act === "down" && idx < state.series.length - 1) {
          const [item] = state.series.splice(idx, 1);
          state.series.splice(idx + 1, 0, item);
          renderSeriesTable();
          onSeriesChange?.("reorder", idx + 1);
          onRenderRequest?.();
        } else if (act === "vis") {
          state.series[idx].visible = !state.series[idx].visible;
          renderSeriesTable();
          onRenderRequest?.();
        } else if (act === "del" && state.series.length > 1) {
          state.series.splice(idx, 1);
          renderSeriesTable();
          onSeriesChange?.("delete", idx);
          onRenderRequest?.();
        }
      });

      const bindStyle = (sfx, key, parseFn) => {
        el(sfx)?.addEventListener("input", () => {
          state.style[key] = parseFn ? parseFn(el(sfx)) : el(sfx).value;
          onRenderRequest?.();
        });
      };
      bindStyle("title", "title");
      bindStyle("xtitle", "xTitle");
      bindStyle("ytitle", "yTitle");
      bindStyle("fontsize", "fontSize", (node) => Math.max(9, Math.min(20, Number(node.value || 12))));
      bindStyle("xmin", "xMin");
      bindStyle("xmax", "xMax");
      bindStyle("ymin", "yMin");
      bindStyle("ymax", "yMax");
      el("legendpos")?.addEventListener("change", () => {
        state.style.legendPos = el("legendpos").value;
        onRenderRequest?.();
      });
      el("revx")?.addEventListener("change", () => {
        state.style.reverseX = Boolean(el("revx").checked);
        onRenderRequest?.();
      });
      el("invy")?.addEventListener("change", () => {
        state.style.invertY = Boolean(el("invy").checked);
        onRenderRequest?.();
      });
      el("reset-style-btn")?.addEventListener("click", () => {
        state.style.title = "";
        state.style.xTitle = defaultXTitle;
        state.style.yTitle = defaultYTitle;
        state.style.fontSize = 12;
        state.style.xMin = "";
        state.style.xMax = "";
        state.style.yMin = "";
        state.style.yMax = "";
        state.style.reverseX = defaultReverseX;
        state.style.invertY = defaultInvertY;
        state.style.legendPos = "outside-top";
        state.style.stacked = false;
        state.style.yOffsetRatio = 1.1;
        syncInputsFromStyle();
        onRenderRequest?.();
      });
    }

    function applyPalette(paletteKey) {
      state.paletteKey = paletteKey;
      const total = Math.max(state.series.length, 1);
      state.series.forEach((s, i) => {
        s.color = samplePalette(paletteKey, i, total);
      });
      renderSeriesTable();
      onRenderRequest?.();
    }

    function setSeries(newSeriesItems, preserveCustomStyles = true) {
      ensureMounted();
      const prevByFile = new Map();
      if (preserveCustomStyles) {
        state.series.forEach((s) => prevByFile.set(s.filename, s));
      }
      const total = Math.max(newSeriesItems.length, 1);
      state.series = newSeriesItems.map((item, idx) => {
        const old = prevByFile.get(item.filename);
        return {
          id: item.id || `${item.filename}_${idx}`,
          filename: item.filename,
          label: old ? old.label : item.label || stripExtension(item.filename),
          color: old ? old.color : item.color || samplePalette(state.paletteKey, idx, total),
          dash: old ? old.dash : item.dash || "solid",
          width: old ? old.width : item.width || 2.1,
          visible: old ? old.visible : true,
          activeViewKey: item.activeViewKey || Object.keys(item.dataByView || {})[0] || "default",
          dataByView: item.dataByView || {},
          extra: item.extra || {},
        };
      });
      syncInputsFromStyle();
      renderSeriesTable();
    }

    function buildPlotlyTracesAndLayoutOpts(viewKey, overrides = {}) {
      const visibleList = state.series.filter((s) => s.visible);
      let stepOffset = 0;
      if (state.style.stacked && visibleList.length > 1) {
        const spans = visibleList.map((s) => {
          const pts = s.dataByView?.[viewKey] || s.dataByView?.[s.activeViewKey];
          if (!pts?.y?.length) return 0;
          return Math.max(...pts.y) - Math.min(...pts.y);
        });
        const maxSpan = Math.max(...spans, 1e-4);
        stepOffset = maxSpan * Number(state.style.yOffsetRatio || 1.1);
      }

      const traces = visibleList.map((s, idx) => {
        const pts = s.dataByView?.[viewKey] || s.dataByView?.[s.activeViewKey] || { x: [], y: [] };
        const offset = state.style.stacked && visibleList.length > 1 ? idx * stepOffset : 0;
        return {
          x: pts.x,
          y: offset !== 0 ? pts.y.map((v) => Number(v) + offset) : pts.y,
          type: "scatter",
          mode: "lines",
          name: s.label,
          line: {
            color: s.color,
            width: Number(s.width || 2.1),
            dash: s.dash || "solid",
          },
        };
      });

      const xMinNum = state.style.xMin !== "" && state.style.xMin !== null ? Number(state.style.xMin) : null;
      const xMaxNum = state.style.xMax !== "" && state.style.xMax !== null ? Number(state.style.xMax) : null;
      let xRange = overrides.xRange || null;
      if (!xRange && xMinNum !== null && xMaxNum !== null && Number.isFinite(xMinNum) && Number.isFinite(xMaxNum)) {
        xRange = state.style.reverseX ? [Math.max(xMinNum, xMaxNum), Math.min(xMinNum, xMaxNum)] : [Math.min(xMinNum, xMaxNum), Math.max(xMinNum, xMaxNum)];
      }

      const yMinNum = state.style.yMin !== "" && state.style.yMin !== null ? Number(state.style.yMin) : null;
      const yMaxNum = state.style.yMax !== "" && state.style.yMax !== null ? Number(state.style.yMax) : null;
      let yRange = null;
      if (yMinNum !== null && yMaxNum !== null && Number.isFinite(yMinNum) && Number.isFinite(yMaxNum)) {
        yRange = [Math.min(yMinNum, yMaxNum), Math.max(yMinNum, yMaxNum)];
      }

      const tFn = (s) => (global.LabI18n?.translateString ? global.LabI18n.translateString(s) : s);
      const rawDefX = overrides.defaultXTitle || defaultXTitle;
      const rawDefY = overrides.defaultYTitle || defaultYTitle;
      const resolvedX = tFn(rawDefX);
      const resolvedY = tFn(rawDefY);
      if (el("xtitle")) el("xtitle").placeholder = resolvedX;
      if (el("ytitle")) el("ytitle").placeholder = resolvedY;

      const userX = state.style.xTitle && state.style.xTitle !== defaultXTitle ? state.style.xTitle : "";
      const userY = state.style.yTitle && state.style.yTitle !== defaultYTitle ? state.style.yTitle : "";
      const finalY = userY || resolvedY;
      const stackedSuffix = global.LabI18n?.isEn?.() ? " (Stacked)" : " (Yığılmış)";

      return {
        traces,
        layoutOpts: {
          title: state.style.title || "",
          xTitle: userX || resolvedX,
          yTitle:
            state.style.stacked && visibleList.length > 1
              ? `${finalY}${stackedSuffix}`
              : finalY,
          fontSize: Number(state.style.fontSize || 12),
          reverseX: state.style.reverseX,
          invertY: state.style.invertY || Boolean(overrides.invertY),
          xRange,
          yRange,
          legendPos: state.style.legendPos,
          showLegend: overrides.showLegend !== undefined ? overrides.showLegend : true,
          showGrid: overrides.showGrid !== undefined ? overrides.showGrid : true,
          pubMode: Boolean(overrides.pubMode),
          shapes: overrides.shapes || [],
          annotations: overrides.annotations || [],
          topMargin: overrides.topMargin || 28,
        },
      };
    }

    function exportMultiSeriesCsv(activeViewKey) {
      const visibleList = state.series.filter((s) => s.visible);
      if (!visibleList.length) return;
      const viewKey =
        typeof activeViewKey === "string"
          ? activeViewKey
          : typeof getActiveViewKey === "function"
            ? getActiveViewKey()
            : visibleList[0].activeViewKey;
      const refPts = visibleList[0].dataByView?.[viewKey] || { x: [], y: [] };
      const maxLen = Math.max(...visibleList.map((s) => (s.dataByView?.[viewKey]?.x || []).length), refPts.x.length);
      const csvCell = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;

      const headers = [state.style.xTitle || "X"];
      visibleList.forEach((s) => headers.push(s.label));
      const rows = [];
      for (let i = 0; i < maxLen; i += 1) {
        const line = [refPts.x[i] ?? ""];
        visibleList.forEach((s) => {
          line.push(s.dataByView?.[viewKey]?.y?.[i] ?? "");
        });
        rows.push(line.map(csvCell).join(","));
      }
      const csv = "\uFEFF" + [headers.map(csvCell).join(","), ...rows].join("\r\n");
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${moduleKey}_coklu_seri_xy.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    }

    function downloadSessionJson() {
      if (!state.series.length) return;
      const payload = {
        version: "v5-studio",
        moduleKey,
        savedAt: new Date().toISOString(),
        style: state.style,
        series: state.series,
        extraMeta: typeof onExportSessionExtra === "function" ? onExportSessionExtra() : null,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${moduleKey}_grafik_oturumu.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    }

    function setStyleYTitle(txt) {
      if (!txt) return;
      state.style.yTitle = txt;
      if (el("ytitle")) el("ytitle").value = txt;
    }

    function setStyleXTitle(txt) {
      if (!txt) return;
      state.style.xTitle = txt;
      if (el("xtitle")) el("xtitle").value = txt;
    }

    function setStacked(flag) {
      state.style.stacked = Boolean(flag);
      syncInputsFromStyle();
    }

    return {
      setSeries,
      getSeries: () => state.series,
      getStyle: () => state.style,
      setStyleYTitle,
      setStyleXTitle,
      setStacked,
      applyPalette,
      syncInputsFromStyle,
      renderSeriesTable,
      buildPlotlyTracesAndLayoutOpts,
      exportMultiSeriesCsv,
    };
  }

  global.LabPlotStudio = {
    createStudio,
    naturalSortFiles,
    compareNaturalKeys,
    stripExtension,
    samplePalette,
  };
})(window);
