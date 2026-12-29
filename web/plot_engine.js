// Ortak yayın kalitesinde bilimsel grafik motoru (window.LabPlot)
(function (global) {
  "use strict";

  function isDarkTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function getPalette(pubMode) {
    if (pubMode) {
      return {
        paperBg: "#ffffff",
        plotBg: "#ffffff",
        axisColor: "#000000",
        fontColor: "#000000",
        gridColor: "#e2e8f0",
        spikeColor: "#475569",
        primaryLine: "#0f172a",
        secondaryLine: "#1e40af",
        accentLine: "#0f766e",
        peakColor: "#b91c1c",
        peakTextColor: "#991b1b",
        regionLabelColor: "#1e293b",
        seriesColors: ["#0f172a", "#1d4ed8", "#0f766e", "#b45309"],
      };
    }

    const dark = isDarkTheme();
    return {
      paperBg: dark ? "#11192a" : "#ffffff",
      plotBg: dark ? "#0f172a" : "#ffffff",
      axisColor: dark ? "#64748b" : "#334155",
      fontColor: dark ? "#e2e8f0" : "#0f172a",
      gridColor: dark ? "#1e293b" : "#e2e8f0",
      spikeColor: dark ? "#94a3b8" : "#64748b",
      primaryLine: dark ? "#38bdf8" : "#0f5298",
      secondaryLine: dark ? "#2dd4bf" : "#0d9488",
      accentLine: dark ? "#fbbf24" : "#d97706",
      peakColor: dark ? "#fb7185" : "#dc2626",
      peakTextColor: dark ? "#fda4af" : "#b91c1c",
      regionLabelColor: dark ? "#cbd5e1" : "#334155",
      seriesColors: dark
        ? ["#38bdf8", "#2dd4bf", "#fbbf24", "#c084fc"]
        : ["#0f5298", "#0d9488", "#d97706", "#7c3aed"],
    };
  }

  function buildLayout(opts) {
    const {
      title = "",
      xTitle = "X",
      yTitle = "Y",
      fontSize = null,
      reverseX = false,
      xRange = null,
      yRange = null,
      invertY = false,
      showGrid = true,
      pubMode = false,
      topMargin = 28,
      shapes = [],
      annotations = [],
      showLegend = true,
      legendPos = "outside-top",
      extraYAxis = null,
    } = opts || {};

    const pal = getPalette(pubMode);
    const gridOn = pubMode ? false : Boolean(showGrid);
    const baseFont = Number(fontSize) > 0 ? Number(fontSize) : pubMode ? 13 : 12;
    const axisFont = baseFont + 1;
    const effectiveTop = Math.max(topMargin, title ? 50 : 28) + (legendPos === "outside-top" && showLegend ? 16 : 0);

    const xaxis = {
      title: { text: xTitle, font: { size: axisFont, color: pal.fontColor } },
      showline: true,
      linewidth: 1.6,
      linecolor: pal.axisColor,
      mirror: "ticks",
      ticks: "outside",
      ticklen: 6,
      tickwidth: 1.2,
      tickcolor: pal.axisColor,
      minor: { ticks: "outside", ticklen: 3, tickcolor: pal.axisColor, showgrid: false },
      showgrid: gridOn,
      gridcolor: pal.gridColor,
      zeroline: false,
      showspikes: true,
      spikemode: "across",
      spikesnap: "cursor",
      spikedash: "dot",
      spikethickness: 1.2,
      spikecolor: pal.spikeColor,
    };

    if (xRange && Array.isArray(xRange) && xRange.length === 2) {
      xaxis.autorange = false;
      xaxis.range = xRange;
    } else if (reverseX) {
      xaxis.autorange = "reversed";
    } else {
      xaxis.autorange = true;
    }

    const yaxis = {
      title: { text: yTitle, font: { size: axisFont, color: pal.fontColor } },
      showline: true,
      linewidth: 1.6,
      linecolor: pal.axisColor,
      mirror: extraYAxis ? false : "ticks",
      ticks: "outside",
      ticklen: 6,
      tickwidth: 1.2,
      tickcolor: pal.axisColor,
      minor: { ticks: "outside", ticklen: 3, tickcolor: pal.axisColor, showgrid: false },
      showgrid: gridOn,
      gridcolor: pal.gridColor,
      zeroline: false,
      showspikes: true,
      spikemode: "across",
      spikesnap: "cursor",
      spikedash: "dot",
      spikethickness: 1.2,
      spikecolor: pal.spikeColor,
    };

    if (yRange && Array.isArray(yRange) && yRange.length === 2) {
      yaxis.autorange = false;
      yaxis.range = invertY ? [yRange[1], yRange[0]] : [yRange[0], yRange[1]];
    } else {
      yaxis.autorange = invertY ? "reversed" : true;
    }

    let legendCfg = { orientation: "h", y: 1.09, x: 0 };
    if (legendPos === "inside-tr") {
      legendCfg = {
        orientation: "v",
        x: 0.98,
        y: 0.98,
        xanchor: "right",
        yanchor: "top",
        bgcolor: pubMode ? "rgba(255,255,255,0.88)" : isDarkTheme() ? "rgba(15,23,42,0.82)" : "rgba(255,255,255,0.85)",
        bordercolor: pal.axisColor,
        borderwidth: 1,
      };
    }

    const layout = {
      margin: { t: effectiveTop, r: extraYAxis ? 68 : 24, b: 58, l: 70 },
      font: {
        color: pal.fontColor,
        family: pubMode ? "Arial, Helvetica, sans-serif" : "Inter, sans-serif",
        size: baseFont,
      },
      xaxis,
      yaxis,
      shapes: shapes || [],
      annotations: annotations || [],
      showlegend: Boolean(showLegend) && legendPos !== "hidden",
      legend: legendCfg,
      hovermode: "closest",
      paper_bgcolor: pal.paperBg,
      plot_bgcolor: pal.plotBg,
    };

    if (title) {
      layout.title = {
        text: title,
        font: { size: axisFont + 2, color: pal.fontColor },
        x: 0.5,
        y: 0.98,
      };
    }

    if (extraYAxis) {
      layout.yaxis2 = {
        title: { text: extraYAxis.title || "", font: { size: baseFont + 1, color: extraYAxis.color || pal.secondaryLine } },
        overlaying: "y",
        side: "right",
        showline: true,
        linewidth: 1.6,
        linecolor: pal.axisColor,
        ticks: "outside",
        ticklen: 6,
        tickcolor: pal.axisColor,
        showgrid: false,
        zeroline: false,
      };
    }

    return layout;
  }

  function render(plotId, traces, layoutOpts) {
    if (typeof global.Plotly === "undefined") return;
    const layout = buildLayout(layoutOpts);
    return global.Plotly.newPlot(plotId, traces, layout, {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
    });
  }

  function attachCoordReadout(plotId, badgeEl, unitSuffix) {
    const el = document.getElementById(plotId);
    if (!el || !badgeEl || typeof el.on !== "function") return;
    const suffix = unitSuffix ? ` ${unitSuffix}` : "";
    if (typeof el.removeAllListeners === "function") {
      el.removeAllListeners("plotly_hover");
      el.removeAllListeners("plotly_unhover");
    }
    el.on("plotly_hover", (ev) => {
      if (!ev || !ev.points || ev.points.length === 0) return;
      const pt = ev.points[0];
      const xVal = Number(pt.x);
      const yVal = Number(pt.y);
      if (Number.isFinite(xVal) && Number.isFinite(yVal)) {
        badgeEl.textContent = `X: ${xVal.toFixed(2)}${suffix}  |  Y: ${yVal.toFixed(4)}`;
      }
    });
    el.on("plotly_unhover", () => {
      badgeEl.textContent = `X: —${suffix}  |  Y: —`;
    });
  }

  function attachClickPin(plotId, onPointClick) {
    const el = document.getElementById(plotId);
    if (!el || typeof el.on !== "function") return;
    if (typeof el.removeAllListeners === "function") {
      el.removeAllListeners("plotly_click");
    }
    el.on("plotly_click", (ev) => {
      if (!ev || !ev.points || ev.points.length === 0) return;
      const pt = ev.points[0];
      const xVal = Number(pt.x);
      const yVal = Number(pt.y);
      if (Number.isFinite(xVal) && Number.isFinite(yVal) && typeof onPointClick === "function") {
        onPointClick(xVal, yVal);
      }
    });
  }

  function normalizePeakMax(arr) {
    const clean = (arr || []).map((v) => Math.max(0, Number(v) || 0));
    const mx = Math.max(...clean, 1e-9);
    return clean.map((v) => v / mx);
  }

  function renderMirrorPlot(plotId, opts) {
    if (typeof global.Plotly === "undefined") return;
    const {
      userWn,
      userY,
      userLabel = "Yüklenen Numune",
      refWn,
      refY,
      refLabel = "Referans",
      mode = "mirror", // "mirror" | "overlay"
      pubMode = false,
      showGrid = true,
    } = opts || {};

    const pal = getPalette(pubMode);
    const uNorm = normalizePeakMax(userY);
    const rNorm = normalizePeakMax(refY);
    const rPlot = mode === "mirror" ? rNorm.map((v) => -v) : rNorm;

    const isEn = Boolean(global.LabI18n?.isEn?.());
    const traces = [
      {
        x: userWn,
        y: uNorm,
        type: "scatter",
        mode: "lines",
        name: `${userLabel} (${isEn ? "Top" : "Üst"})`,
        line: { color: pal.primaryLine, width: pubMode ? 2.3 : 2.1 },
      },
      {
        x: refWn,
        y: rPlot,
        type: "scatter",
        mode: "lines",
        name: `${refLabel} (${mode === "mirror" ? (isEn ? "Mirror" : "Ayna") : (isEn ? "Reference" : "Referans")})`,
        line: { color: pal.peakColor, width: pubMode ? 2.1 : 1.9, dash: mode === "overlay" ? "dash" : "solid" },
      },
    ];

    const shapes =
      mode === "mirror"
        ? [
            {
              type: "line",
              xref: "paper",
              yref: "y",
              x0: 0,
              x1: 1,
              y0: 0,
              y1: 0,
              line: { color: pal.axisColor, width: 1.2 },
            },
          ]
        : [];

    const layout = buildLayout({
      xTitle: isEn ? "Wavenumber (cm⁻¹)" : "Dalga Sayısı (cm⁻¹)",
      yTitle:
        mode === "mirror"
          ? isEn
            ? "Normalized Intensity (Top: Sample | Bottom: Reference)"
            : "Normalize Şiddet (Üst: Numune | Alt: Referans)"
          : isEn
            ? "Normalized Intensity (0–1)"
            : "Normalize Şiddet (0–1)",
      reverseX: true,
      invertY: false,
      showGrid,
      pubMode,
      shapes,
      topMargin: 32,
    });

    return global.Plotly.newPlot(plotId, traces, layout, {
      responsive: true,
      displaylogo: false,
    });
  }

  function downloadImage(plotId, format, filename) {
    if (typeof global.Plotly === "undefined") return;
    const isSvg = format === "svg";
    global.Plotly.downloadImage(plotId, {
      format: isSvg ? "svg" : "png",
      width: 1400,
      height: 700,
      scale: isSvg ? 1 : 3,
      filename: filename || "spektrum_grafik",
    });
  }

  global.LabPlot = {
    getPalette,
    buildLayout,
    render,
    attachCoordReadout,
    attachClickPin,
    renderMirrorPlot,
    downloadImage,
  };
})(window);
