(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.AutomationStatus = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const API_ROOT = "https://api.github.com/repos/halukcansarioz/Job-Finder-Radar";
  const WORKFLOWS = Object.freeze({
    scanner: Object.freeze({
      id: 475234114,
      endpoint: API_ROOT + "/actions/workflows/475234114/runs?per_page=1"
    }),
    tests: Object.freeze({
      id: 475398136,
      endpoint: API_ROOT + "/actions/workflows/475398136/runs?per_page=1"
    })
  });
  const EVENT_LABELS = Object.freeze({
    schedule: "Zamanlanmış",
    workflow_dispatch: "Manuel",
    push: "Push",
    pull_request: "Pull request",
    dynamic: "Dağıtım"
  });

  function describeRun(run) {
    if (!run || typeof run !== "object") {
      return { label: "Henüz çalıştırma yok", tone: "muted" };
    }
    if (run.status !== "completed") {
      const labels = {
        queued: "Sırada bekliyor",
        requested: "Başlatma isteği alındı",
        waiting: "Onay bekliyor",
        pending: "Bekliyor",
        in_progress: "Çalışıyor"
      };
      return {
        label: labels[run.status] || "Durum: " + String(run.status || "bilinmiyor"),
        tone: "info"
      };
    }

    const conclusions = {
      success: { label: "Başarılı", tone: "success" },
      failure: { label: "Başarısız", tone: "error" },
      cancelled: { label: "İptal edildi", tone: "warning" },
      timed_out: { label: "Zaman aşımı", tone: "error" },
      action_required: { label: "İşlem gerekiyor", tone: "warning" },
      neutral: { label: "Nötr tamamlandı", tone: "muted" },
      skipped: { label: "Atlandı", tone: "muted" },
      stale: { label: "Güncelliğini yitirdi", tone: "warning" }
    };
    return conclusions[run.conclusion] || {
      label: "Tamamlandı (" + String(run.conclusion || "sonuç bilinmiyor") + ")",
      tone: "muted"
    };
  }

  function formatTimestamp(value, locale = "tr-TR", timeZone = "Europe/Istanbul") {
    if (typeof value !== "string" || !value.trim()) return "Tarih bilgisi yok";
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return "Tarih bilgisi geçersiz";
    return new Intl.DateTimeFormat(locale, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone
    }).format(date);
  }

  function describeEvent(event) {
    return EVENT_LABELS[event] || (event ? String(event) : "Bilinmiyor");
  }

  async function fetchLatestRun(endpoint, fetchImpl) {
    if (typeof fetchImpl !== "function") throw new Error("Fetch API kullanılamıyor.");
    const response = await fetchImpl(endpoint, {
      method: "GET",
      headers: { Accept: "application/vnd.github+json" },
      cache: "no-store"
    });
    if (!response || !response.ok) {
      throw new Error("GitHub Actions verisi alınamadı.");
    }
    const payload = await response.json();
    if (!payload || !Array.isArray(payload.workflow_runs)) {
      throw new Error("GitHub Actions yanıtı beklenen biçimde değil.");
    }
    return payload.workflow_runs[0] || null;
  }

  async function loadLatestRuns(fetchImpl = typeof fetch === "function" ? fetch.bind(root) : null) {
    const entries = Object.entries(WORKFLOWS);
    const values = await Promise.all(entries.map(async ([key, workflow]) => {
      try {
        const run = await fetchLatestRun(workflow.endpoint, fetchImpl);
        return [key, { run, error: null }];
      } catch (_) {
        return [key, { run: null, error: "GitHub Actions API verisine şu anda ulaşılamıyor." }];
      }
    }));
    return Object.fromEntries(values);
  }

  function renderTarget(documentRef, target, result) {
    const statusElement = documentRef.getElementById(target.statusId);
    const metaElement = documentRef.getElementById(target.metaId);
    const linkElement = documentRef.getElementById(target.linkId);
    if (!statusElement || !metaElement || !linkElement) return;

    if (result.error) {
      statusElement.textContent = "Durum alınamadı";
      statusElement.className = "font-semibold text-amber-700";
      metaElement.textContent = result.error;
      linkElement.hidden = true;
      return;
    }

    if (!result.run) {
      statusElement.textContent = "Henüz çalıştırma yok";
      statusElement.className = "font-semibold text-slate-600";
      metaElement.textContent = "GitHub bu workflow için henüz bir çalıştırma kaydı döndürmedi.";
      linkElement.hidden = true;
      return;
    }

    const state = describeRun(result.run);
    const tones = {
      success: "font-semibold text-emerald-700",
      error: "font-semibold text-rose-700",
      warning: "font-semibold text-amber-700",
      info: "font-semibold text-sky-700",
      muted: "font-semibold text-slate-600"
    };
    statusElement.textContent = state.label;
    statusElement.className = tones[state.tone] || tones.muted;

    const timestamp = result.run.run_started_at || result.run.created_at;
    const pieces = [];
    if (timestamp) pieces.push(formatTimestamp(timestamp));
    if (result.run.event) pieces.push(describeEvent(result.run.event));
    if (result.run.run_number != null) pieces.push("#" + String(result.run.run_number));
    metaElement.textContent = pieces.length ? pieces.join(" · ") : "Çalıştırma ayrıntısı bulunamadı.";

    const id = Number(result.run.id);
    if (Number.isSafeInteger(id) && id > 0) {
      linkElement.href = API_ROOT.replace("api.github.com/repos", "github.com") +
        "/actions/runs/" + String(id);
      linkElement.hidden = false;
    } else {
      linkElement.hidden = true;
    }
  }

  function init(documentRef = root.document, fetchImpl = typeof root.fetch === "function" ? root.fetch.bind(root) : null) {
    if (!documentRef) return () => {};
    const button = documentRef.getElementById("btnRefreshActions");
    const targets = {
      scanner: {
        statusId: "scannerWorkflowStatus",
        metaId: "scannerWorkflowMeta",
        linkId: "scannerWorkflowLink"
      },
      tests: {
        statusId: "testsWorkflowStatus",
        metaId: "testsWorkflowMeta",
        linkId: "testsWorkflowLink"
      }
    };

    let active = false;
    async function refresh() {
      if (active) return;
      active = true;
      if (button) {
        button.disabled = true;
        button.textContent = "Kontrol ediliyor…";
      }
      for (const target of Object.values(targets)) {
        const status = documentRef.getElementById(target.statusId);
        if (status) {
          status.textContent = "Kontrol ediliyor…";
          status.className = "font-semibold text-slate-600";
        }
      }
      const results = await loadLatestRuns(fetchImpl);
      for (const key of Object.keys(targets)) {
        renderTarget(documentRef, targets[key], results[key]);
      }
      active = false;
      if (button) {
        button.disabled = false;
        button.textContent = "Durumu Yenile";
      }
      return results;
    }

    if (button) button.addEventListener("click", refresh);
    refresh();
    return refresh;
  }

  return Object.freeze({
    API_ROOT,
    WORKFLOWS,
    describeRun,
    formatTimestamp,
    describeEvent,
    fetchLatestRun,
    loadLatestRuns,
    renderTarget,
    init
  });
});
