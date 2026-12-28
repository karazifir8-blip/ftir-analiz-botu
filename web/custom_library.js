// Tarayıcı içi "Kendi Laboratuvar Kütüphanem" (IndexedDB + 0 MB Sunucu RAM)
(function (global) {
  "use strict";

  const DB_NAME = "ftir_lab_custom_library_v1";
  const STORE_NAME = "spectra";
  const LS_FALLBACK_KEY = "ftir_custom_library_fallback_v1";

  let cachedRecords = [];
  let onLibraryChangeCallback = null;

  function l2Normalize(vec) {
    const arr = (vec || []).map((v) => Number(v) || 0);
    let normSq = 0;
    for (let i = 0; i < arr.length; i += 1) normSq += arr[i] * arr[i];
    const norm = Math.sqrt(normSq);
    if (norm <= 1e-12) return arr.map(() => 0);
    return arr.map((v) => v / norm);
  }

  function dotProduct(a, b) {
    if (!a || !b || a.length !== b.length || a.length === 0) return 0;
    let sum = 0;
    for (let i = 0; i < a.length; i += 1) sum += (Number(a[i]) || 0) * (Number(b[i]) || 0);
    return sum;
  }

  function openDb() {
    return new Promise((resolve, reject) => {
      if (!global.indexedDB) {
        reject(new Error("IndexedDB unavailable"));
        return;
      }
      const req = global.indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = (ev) => {
        const db = ev.target.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: "id" });
        }
      };
      req.onsuccess = (ev) => resolve(ev.target.result);
      req.onerror = () => reject(req.error || new Error("IndexedDB open failed"));
    });
  }

  async function readAllRecords() {
    try {
      const db = await openDb();
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, "readonly");
        const store = tx.objectStore(STORE_NAME);
        const req = store.getAll();
        req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
        req.onerror = () => reject(req.error);
      });
    } catch {
      try {
        const raw = global.localStorage.getItem(LS_FALLBACK_KEY);
        return raw ? JSON.parse(raw) : [];
      } catch {
        return [];
      }
    }
  }

  async function putRecord(record) {
    try {
      const db = await openDb();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, "readwrite");
        tx.objectStore(STORE_NAME).put(record);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch {
      const cur = await readAllRecords();
      const idx = cur.findIndex((r) => r.id === record.id);
      if (idx >= 0) cur[idx] = record;
      else cur.push(record);
      try {
        global.localStorage.setItem(LS_FALLBACK_KEY, JSON.stringify(cur));
      } catch {
        // ignore quota errors
      }
    }
  }

  async function removeRecord(id) {
    try {
      const db = await openDb();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, "readwrite");
        tx.objectStore(STORE_NAME).delete(id);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch {
      const cur = (await readAllRecords()).filter((r) => r.id !== id);
      try {
        global.localStorage.setItem(LS_FALLBACK_KEY, JSON.stringify(cur));
      } catch {
        // ignore
      }
    }
  }

  async function refreshCache() {
    cachedRecords = (await readAllRecords()).sort((a, b) =>
      String(b.created_at || "").localeCompare(String(a.created_at || ""))
    );
    updateBadgeCount();
    renderDrawerList();
    if (typeof onLibraryChangeCallback === "function") onLibraryChangeCallback(cachedRecords);
    return cachedRecords;
  }

  function updateBadgeCount() {
    const badge = document.getElementById("custom-lib-count-badge");
    if (badge) badge.textContent = String(cachedRecords.length);
  }

  async function saveAnalysisRecord(analysis, details) {
    if (!analysis || !analysis.spectrum) {
      throw new Error("Kaydedilecek geçerli bir FTIR analiz sonucu yok.");
    }
    const label = String(details?.name || "").trim() || analysis.file_info?.filename || "Özel Numune";
    const chemClass = String(details?.chemClass || analysis.predictions?.superclass?.predicted || "Organic_Pharma");
    const note = String(details?.note || analysis.sample_note || "").trim();

    const sp = analysis.spectrum;
    const gridWn = sp.grid_wavenumbers_cm1 || [];
    const alsUnit = l2Normalize(sp.als_snv || []);
    const d1Unit = l2Normalize(sp.deriv1_snv || []);
    if (!gridWn.length || !alsUnit.length) {
      throw new Error("Spektrum normalize ızgara verisi eksik.");
    }

    const record = {
      id: `cust_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      label,
      chem_class: chemClass,
      note,
      filename: analysis.file_info?.filename || label,
      technique: "Kullanıcı Laboratuvar Kaydı",
      source: "Özel Kütüphane",
      created_at: new Date().toISOString(),
      grid_wavenumbers_cm1: gridWn,
      als_snv_unit: alsUnit.map((v) => Number(v.toFixed(5))),
      deriv1_snv_unit: d1Unit.map((v) => Number(v.toFixed(5))),
      top_peaks: (analysis.peaks || []).slice(0, 8).map((p) => p.wavenumber_cm1),
    };

    await putRecord(record);
    await refreshCache();
    return record;
  }

  function findMatches(analysis, searchMode = "hybrid", topK = 3) {
    if (!analysis || !analysis.spectrum || !cachedRecords.length) return [];
    const sp = analysis.spectrum;
    const qAls = l2Normalize(sp.als_snv || []);
    const qD1 = sp.deriv1_snv?.length ? l2Normalize(sp.deriv1_snv) : qAls;
    const modeKey = (searchMode || "hybrid").toLowerCase();

    const scored = [];
    for (const rec of cachedRecords) {
      if (!rec.als_snv_unit || rec.als_snv_unit.length !== qAls.length) continue;
      const simAls = dotProduct(qAls, rec.als_snv_unit);
      const hasD1 = rec.deriv1_snv_unit && rec.deriv1_snv_unit.length === qD1.length;
      const simD1 = hasD1 ? dotProduct(qD1, rec.deriv1_snv_unit) : simAls;
      let sim = simAls;
      if (modeKey === "deriv1") sim = simD1;
      else if (modeKey === "hybrid") sim = 0.6 * simAls + 0.4 * simD1;

      scored.push({
        is_custom_library: true,
        custom_record_id: rec.id,
        ref_index: null,
        similarity: Number(sim.toFixed(4)),
        similarity_als_snv: Number(simAls.toFixed(4)),
        similarity_deriv1: Number(simD1.toFixed(4)),
        search_mode: modeKey,
        id: rec.id,
        sample_id: rec.id,
        label: rec.label,
        chem_class: rec.chem_class,
        material_superclass: rec.chem_class,
        source: "Özel Kütüphane",
        technique: rec.technique || "Tarayıcı Kaydı",
        chemical_info: rec.note || `Pik: ${(rec.top_peaks || []).slice(0, 4).join(", ")} cm⁻¹`,
        wavenumbers_cm1: rec.grid_wavenumbers_cm1,
        als_snv_unit: rec.als_snv_unit,
      });
    }

    scored.sort((a, b) => b.similarity - a.similarity);
    return scored.slice(0, topK);
  }

  function getRecordById(recId) {
    return cachedRecords.find((r) => r.id === recId) || null;
  }

  function openDrawer(prefillFromResult) {
    const drawer = document.getElementById("custom-lib-drawer");
    const backdrop = document.getElementById("custom-lib-backdrop");
    if (!drawer) return;

    const savePanel = document.getElementById("custom-save-form-wrap");
    if (prefillFromResult && savePanel) {
      savePanel.classList.remove("hidden");
      const nameInput = document.getElementById("custom-save-name");
      const classSelect = document.getElementById("custom-save-class");
      const noteInput = document.getElementById("custom-save-note");
      if (nameInput) {
        const baseFile = (prefillFromResult.file_info?.filename || "Numune").replace(/\.[^/.]+$/, "");
        nameInput.value = prefillFromResult.sample_note?.trim() || baseFile;
      }
      if (classSelect) {
        const sup = prefillFromResult.predictions?.superclass?.predicted;
        const inorg = prefillFromResult.predictions?.inorganic_5class?.predicted;
        classSelect.value = sup === "Inorganic" && inorg ? inorg : sup || "Organic_Pharma";
      }
      if (noteInput) {
        noteInput.value = prefillFromResult.sample_note || "";
      }
    }

    drawer.classList.remove("hidden");
    backdrop?.classList.remove("hidden");
    drawer.setAttribute("aria-hidden", "false");
  }

  function closeDrawer() {
    const drawer = document.getElementById("custom-lib-drawer");
    const backdrop = document.getElementById("custom-lib-backdrop");
    drawer?.classList.add("hidden");
    backdrop?.classList.add("hidden");
    drawer?.setAttribute("aria-hidden", "true");
  }

  function setDrawerMessage(msg, isErr) {
    const box = document.getElementById("custom-lib-msg");
    if (!box) return;
    if (!msg) {
      box.classList.add("hidden");
      return;
    }
    box.className = `alert ${isErr ? "alert-error" : "alert-ok"}`;
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  function renderDrawerList() {
    const listEl = document.getElementById("custom-lib-list");
    if (!listEl) return;
    const esc = global.LabApp?.escapeHtml || ((x) => String(x || ""));
    const trClass = global.LabApp?.translateChemClass || ((x) => x);

    if (!cachedRecords.length) {
      listEl.innerHTML = `<div class="chat-empty">Tarayıcınızda henüz kayıtlı spektrum yok. Bir FTIR analizi yaptıktan sonra "Kütüphaneme Kaydet" butonuna tıklayabilirsiniz.</div>`;
      return;
    }

    listEl.innerHTML = cachedRecords
      .map((rec) => {
        const dateStr = rec.created_at ? new Date(rec.created_at).toLocaleDateString("tr-TR") : "-";
        const peaksTxt = Array.isArray(rec.top_peaks) && rec.top_peaks.length ? `${rec.top_peaks.slice(0, 4).join(", ")} cm⁻¹` : "-";
        return `
          <div class="custom-lib-item" data-rec-id="${esc(rec.id)}">
            <div class="custom-lib-item-main">
              <div class="custom-lib-item-title">${esc(rec.label)}</div>
              <div class="custom-lib-item-meta">
                <span class="class-pill">${esc(trClass(rec.chem_class))}</span>
                <span class="mono">${esc(dateStr)}</span>
                <span class="mono">${esc(peaksTxt)}</span>
              </div>
              ${rec.note ? `<div class="meta-line">${esc(rec.note)}</div>` : ""}
            </div>
            <button type="button" class="btn btn-outline btn-sm custom-lib-del-btn" data-del-id="${esc(rec.id)}">Sil</button>
          </div>
        `;
      })
      .join("");
  }

  function exportJson() {
    const payload = {
      schema: "ftir_workbench_custom_library_v1",
      exported_at: new Date().toISOString(),
      records: cachedRecords,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8;" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `ozel_ftir_kutuphanem_${cachedRecords.length}_kayit.json`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
  }

  async function importJsonFile(file) {
    if (!file) return;
    try {
      const txt = await file.text();
      const parsed = JSON.parse(txt);
      const list = Array.isArray(parsed) ? parsed : Array.isArray(parsed.records) ? parsed.records : [];
      const existingIds = new Set(cachedRecords.map((r) => r.id));
      let added = 0;
      for (const item of list) {
        if (!item || !Array.isArray(item.als_snv_unit) || !Array.isArray(item.grid_wavenumbers_cm1)) continue;
        const rec = {
          ...item,
          id: item.id && !existingIds.has(item.id) ? item.id : `imp_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          source: "Özel Kütüphane",
        };
        existingIds.add(rec.id);
        await putRecord(rec);
        added += 1;
      }
      await refreshCache();
      setDrawerMessage(`${added} spektrum özel kütüphanenize içe aktarıldı.`, false);
    } catch (err) {
      setDrawerMessage(`Kütüphane dosyası içe aktarılamadı: ${err.message || "Geçersiz dosya biçimi"}`, true);
    }
  }

  function wireDrawer() {
    const openBtn = document.getElementById("open-custom-lib-btn");
    const closeBtn = document.getElementById("close-custom-lib-btn");
    const backdrop = document.getElementById("custom-lib-backdrop");
    const exportBtn = document.getElementById("custom-lib-export-btn");
    const importBtn = document.getElementById("custom-lib-import-btn");
    const importInput = document.getElementById("custom-lib-import-input");
    const listEl = document.getElementById("custom-lib-list");
    const saveSubmitBtn = document.getElementById("custom-save-submit-btn");

    openBtn?.addEventListener("click", () => openDrawer(null));
    closeBtn?.addEventListener("click", closeDrawer);
    backdrop?.addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        const drawer = document.getElementById("custom-lib-drawer");
        if (drawer && !drawer.classList.contains("hidden")) closeDrawer();
      }
    });
    exportBtn?.addEventListener("click", exportJson);
    importBtn?.addEventListener("click", () => importInput?.click());
    importInput?.addEventListener("change", () => {
      if (importInput.files?.[0]) {
        importJsonFile(importInput.files[0]);
        importInput.value = "";
      }
    });

    listEl?.addEventListener("click", async (e) => {
      const delBtn = e.target.closest(".custom-lib-del-btn[data-del-id]");
      if (!delBtn) return;
      await removeRecord(delBtn.dataset.delId);
      await refreshCache();
      setDrawerMessage("Kayıt kütüphaneden silindi.", false);
    });

    saveSubmitBtn?.addEventListener("click", async () => {
      const activeAnalysis = global.LabApp?.getLastFtirResult?.();
      if (!activeAnalysis) return;
      try {
        const rec = await saveAnalysisRecord(activeAnalysis, {
          name: document.getElementById("custom-save-name")?.value,
          chemClass: document.getElementById("custom-save-class")?.value,
          note: document.getElementById("custom-save-note")?.value,
        });
        document.getElementById("custom-save-form-wrap")?.classList.add("hidden");
        setDrawerMessage(`'${rec.label}' yerel kütüphanenize kaydedildi.`, false);
      } catch (err) {
        setDrawerMessage(err.message || "Kayıt eklenemedi.", true);
      }
    });

    refreshCache();
  }

  document.addEventListener("DOMContentLoaded", wireDrawer);

  global.LabCustomLibrary = {
    getRecords: () => cachedRecords,
    saveAnalysisRecord,
    findMatches,
    getRecordById,
    openDrawer,
    closeDrawer,
    refreshCache,
    setOnLibraryChange: (fn) => {
      onLibraryChangeCallback = fn;
    },
  };
})(window);
