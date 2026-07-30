const projectForm = document.querySelector("#project-form");
const projectList = document.querySelector("#project-list");
const refreshProjectsButton = document.querySelector("#refresh-projects");
const workspacePanel = document.querySelector("#workspace-panel");
const activeProjectTitle = document.querySelector("#active-project-title");
const activeProjectMeta = document.querySelector("#active-project-meta");
const deleteProjectButton = document.querySelector("#delete-project");
const sourceForm = document.querySelector("#source-form");
const sourceFiles = document.querySelector("#source-files");
const sourceRole = document.querySelector("#source-role");
const sourceKind = document.querySelector("#source-kind");
const sourceList = document.querySelector("#source-list");
const jobForm = document.querySelector("#job-form");
const modeSelect = document.querySelector("#mode");
const apiKeyInput = document.querySelector("#api-key");
const confirmNoPhi = document.querySelector("#confirm-no-phi");
const failOnWarning = document.querySelector("#fail-on-warning");
const startJobButton = document.querySelector("#start-job");
const cancelJobButton = document.querySelector("#cancel-job");
const jobPanel = document.querySelector("#job-panel");
const downloadsPanel = document.querySelector("#downloads-panel");
const progress = document.querySelector("#progress");
const progressLabel = document.querySelector("#progress-label");
const statusPill = document.querySelector("#status-pill");
const jobIdLabel = document.querySelector("#job-id");
const metricsPanel = document.querySelector("#metrics");
const qualityResult = document.querySelector("#quality-result");
const errorBox = document.querySelector("#error-box");
const downloads = document.querySelector("#downloads");
const healthLabel = document.querySelector("#health");
const offlineBanner = document.querySelector("#offline-banner");
const installButton = document.querySelector("#install-button");

let activeProjectId = null;
let activeJobId = null;
let pollTimer = null;
let deferredInstallPrompt = null;

function setHidden(element, hidden) {
  element.classList.toggle("hidden", hidden);
}

function showError(message) {
  errorBox.textContent = message;
  setHidden(jobPanel, false);
  setHidden(errorBox, false);
}

function clearError() {
  errorBox.textContent = "";
  setHidden(errorBox, true);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    cache: "no-store",
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options.headers || {}),
    },
  });

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail = typeof payload === "object" ? payload.detail : payload;
    throw new Error(detail || `HTTP ${response.status}`);
  }

  return payload;
}

function updateConnectivity() {
  setHidden(offlineBanner, navigator.onLine);
}

window.addEventListener("online", updateConnectivity);
window.addEventListener("offline", updateConnectivity);
updateConnectivity();

async function checkHealth() {
  try {
    const data = await api("/api/health");
    healthLabel.textContent =
      `Backend v${data.version} • ${data.max_sources} nguồn • ${data.max_project_mb} MB/project`;
  } catch (error) {
    healthLabel.textContent = `Backend lỗi: ${error.message}`;
  }
}

function projectCard(project) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "project-card";
  button.classList.toggle("active", project.project_id === activeProjectId);

  const title = document.createElement("strong");
  title.textContent = project.title;
  const meta = document.createElement("span");
  meta.className = "muted";
  meta.textContent = `${project.status} • ${project.retention_policy}`;
  button.append(title, meta);
  button.addEventListener("click", () => openProject(project.project_id));
  return button;
}

async function loadProjects() {
  try {
    const projects = await api("/api/projects");
    projectList.replaceChildren();

    if (projects.length === 0) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Chưa có dự án.";
      projectList.append(empty);
      return;
    }

    projects.forEach((project) => projectList.append(projectCard(project)));
  } catch (error) {
    showError(error.message);
  }
}

function sourceCard(source) {
  const card = document.createElement("div");
  card.className = "source-card";

  const info = document.createElement("div");
  const name = document.createElement("strong");
  name.textContent = source.original_name;
  const meta = document.createElement("span");
  meta.className = "muted";
  meta.textContent =
    `${source.role} • ${source.source_kind} • ${source.status} • ` +
    `${(source.size_bytes / 1024 / 1024).toFixed(2)} MB`;
  info.append(name, meta);

  const actions = document.createElement("div");
  actions.className = "source-actions";

  if (source.role !== "primary") {
    const primaryButton = document.createElement("button");
    primaryButton.type = "button";
    primaryButton.className = "secondary";
    primaryButton.textContent = "Đặt nguồn chính";
    primaryButton.addEventListener("click", async () => {
      await updateSource(source.source_id, { role: "primary" });
    });
    actions.append(primaryButton);
  }

  const enabledButton = document.createElement("button");
  enabledButton.type = "button";
  enabledButton.className = "secondary";
  enabledButton.textContent = source.enabled ? "Tắt" : "Bật";
  enabledButton.addEventListener("click", async () => {
    await updateSource(source.source_id, { enabled: !source.enabled });
  });
  actions.append(enabledButton);

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "danger";
  deleteButton.textContent = "Xóa";
  deleteButton.addEventListener("click", async () => {
    if (!window.confirm(`Xóa nguồn ${source.original_name}?`)) {
      return;
    }

    try {
      await api(`/api/projects/${activeProjectId}/sources/${source.source_id}`, {
        method: "DELETE",
      });
      await openProject(activeProjectId);
    } catch (error) {
      showError(error.message);
    }
  });
  actions.append(deleteButton);
  card.append(info, actions);
  return card;
}

async function updateSource(sourceId, payload) {
  try {
    await api(`/api/projects/${activeProjectId}/sources/${sourceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    await openProject(activeProjectId);
  } catch (error) {
    showError(error.message);
  }
}

function renderJobHistory(jobs) {
  const active = jobs.find((job) => ["queued", "running"].includes(job.status));

  if (active) {
    activeJobId = active.job_id;
    renderJob(active);
    startPolling(active.job_id);
    return;
  }

  if (jobs.length > 0) {
    renderJob(jobs[0]);
  }
}

async function openProject(projectId) {
  try {
    clearError();
    const detail = await api(`/api/projects/${projectId}`);
    activeProjectId = projectId;
    activeProjectTitle.textContent = detail.project.title;
    activeProjectMeta.textContent =
      `${detail.project.topic} • ${detail.project.status} • ` +
      `${detail.sources.length}/5 nguồn • review v${detail.project.active_review_version}`;
    sourceList.replaceChildren();

    if (detail.sources.length === 0) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "Chưa có nguồn. Hãy tải ít nhất một tài liệu.";
      sourceList.append(empty);
    } else {
      detail.sources.forEach((source) => sourceList.append(sourceCard(source)));
    }

    setHidden(workspacePanel, false);
    renderJobHistory(detail.jobs);
    await loadProjects();
  } catch (error) {
    showError(error.message);
  }
}

projectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  const formData = new FormData(projectForm);
  const payload = Object.fromEntries(formData.entries());
  payload.language = "vi";

  try {
    const project = await api("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await loadProjects();
    await openProject(project.project_id);
  } catch (error) {
    showError(error.message);
  }
});

refreshProjectsButton.addEventListener("click", loadProjects);

deleteProjectButton.addEventListener("click", async () => {
  if (!activeProjectId || !window.confirm("Xóa toàn bộ dự án và artifact local?")) {
    return;
  }

  try {
    await api(`/api/projects/${activeProjectId}`, { method: "DELETE" });
    activeProjectId = null;
    activeJobId = null;
    setHidden(workspacePanel, true);
    setHidden(jobPanel, true);
    setHidden(downloadsPanel, true);
    await loadProjects();
  } catch (error) {
    showError(error.message);
  }
});

sourceForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  if (!activeProjectId) {
    showError("Hãy tạo hoặc mở dự án trước.");
    return;
  }

  const files = Array.from(sourceFiles.files || []);

  if (files.length === 0) {
    showError("Hãy chọn ít nhất một nguồn.");
    return;
  }

  const uploadButton = document.querySelector("#upload-sources");
  uploadButton.disabled = true;
  clearError();

  try {
    for (let index = 0; index < files.length; index += 1) {
      uploadButton.textContent = `Đang tải ${index + 1}/${files.length}...`;
      const body = new FormData();
      body.set("file", files[index]);
      body.set(
        "role",
        index === 0 ? sourceRole.value : "supplemental",
      );
      body.set("source_kind", sourceKind.value);
      await api(`/api/projects/${activeProjectId}/sources`, {
        method: "POST",
        body,
      });
    }

    sourceFiles.value = "";
    await openProject(activeProjectId);
  } catch (error) {
    showError(error.message);
  } finally {
    uploadButton.disabled = false;
    uploadButton.textContent = "Tải nguồn lên dự án";
  }
});

function renderMetrics(data) {
  const metrics = data.metrics || {};

  if (Object.keys(metrics).length === 0) {
    setHidden(metricsPanel, true);
    return;
  }

  const items = [
    ["Nguồn", metrics.sources ?? "—"],
    ["Trang", metrics.pages ?? "—"],
    ["Claims", metrics.claims ?? "—"],
    [
      "Truy vết",
      metrics.source_coverage_ratio == null
        ? "—"
        : `${Math.round(metrics.source_coverage_ratio * 100)}%`,
    ],
    ["Cache intake", metrics.intake_cache_hits ?? "—"],
    ["Cache summary", metrics.summary_cache_hits ?? "—"],
  ];

  metricsPanel.replaceChildren();
  items.forEach(([label, value]) => {
    const item = document.createElement("div");
    item.className = "metric";
    const strong = document.createElement("strong");
    strong.textContent = value;
    const span = document.createElement("span");
    span.textContent = label;
    item.append(strong, span);
    metricsPanel.append(item);
  });
  setHidden(metricsPanel, false);
}

function renderDownloads(downloadMap) {
  const labels = {
    combined_report: "Combined inspection report",
    source_page_map: "Source page map",
    review_spec: "ReviewSpec JSON",
    quality_report: "Quality report",
    docx: "Medical Review DOCX",
  };
  downloads.replaceChildren();

  Object.entries(downloadMap || {}).forEach(([name, href]) => {
    const link = document.createElement("a");
    link.href = href;
    link.download = "";
    link.textContent = labels[name] || name;
    downloads.append(link);
  });

  setHidden(downloadsPanel, Object.keys(downloadMap || {}).length === 0);
}

function renderJob(data) {
  setHidden(jobPanel, false);
  statusPill.textContent = data.status;
  progress.value = data.progress;
  progressLabel.textContent = data.message;
  jobIdLabel.textContent = `Job: ${data.job_id}`;
  activeJobId = data.job_id;
  renderMetrics(data);

  const running = ["queued", "running"].includes(data.status);
  setHidden(cancelJobButton, !running);
  startJobButton.disabled = running;

  if (data.quality_passed === true) {
    qualityResult.className = "notice success";
    qualityResult.textContent = "Clinical Quality Gate đạt.";
  } else if (data.quality_passed === false) {
    qualityResult.className = "notice error";
    qualityResult.textContent =
      "Quality Gate chưa đạt. DOCX chỉ là bản nháp cần kiểm tra.";
  } else {
    qualityResult.className = "";
    qualityResult.textContent = "";
  }

  if (data.error) {
    showError(data.error);
  } else {
    clearError();
  }

  renderDownloads(data.downloads || {});
}

async function pollJob(jobId) {
  try {
    const data = await api(`/api/jobs/${jobId}`);
    renderJob(data);

    if (["completed", "failed", "cancelled", "interrupted"].includes(data.status)) {
      stopPolling();
      startJobButton.disabled = false;
      await openProject(activeProjectId);
    }
  } catch (error) {
    stopPolling();
    startJobButton.disabled = false;
    showError(error.message);
  }
}

function startPolling(jobId) {
  stopPolling();
  pollTimer = window.setInterval(() => pollJob(jobId), 1500);
}

function stopPolling() {
  if (pollTimer) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
}

jobForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  if (!activeProjectId) {
    showError("Hãy tạo hoặc mở dự án trước.");
    return;
  }

  if (!navigator.onLine) {
    showError("Không thể bắt đầu job khi đang ngoại tuyến.");
    return;
  }

  const mode = modeSelect.value;
  let sessionId = null;

  if (mode === "live") {
    if (!confirmNoPhi.checked) {
      showError("Cần xác nhận nguồn không chứa thông tin định danh người bệnh.");
      return;
    }

    if (!apiKeyInput.value.trim()) {
      showError("Hãy nhập Gemini API key cho phiên live.");
      return;
    }
  }

  startJobButton.disabled = true;
  clearError();

  try {
    if (mode === "live") {
      const session = await api("/api/session/gemini-key", {
        method: "POST",
        body: JSON.stringify({ api_key: apiKeyInput.value.trim() }),
      });
      sessionId = session.session_id;
      apiKeyInput.value = "";
    }

    const job = await api(`/api/projects/${activeProjectId}/jobs`, {
      method: "POST",
      body: JSON.stringify({
        mode,
        session_id: sessionId,
        fail_on_warning: failOnWarning.checked,
      }),
    });
    renderJob(job);
    startPolling(job.job_id);
    await pollJob(job.job_id);
  } catch (error) {
    startJobButton.disabled = false;
    showError(error.message);
  }
});

cancelJobButton.addEventListener("click", async () => {
  if (!activeJobId) {
    return;
  }

  try {
    const job = await api(`/api/jobs/${activeJobId}/cancel`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    renderJob(job);
  } catch (error) {
    showError(error.message);
  }
});

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstallPrompt = event;
  setHidden(installButton, false);
});

installButton.addEventListener("click", async () => {
  if (!deferredInstallPrompt) {
    return;
  }

  deferredInstallPrompt.prompt();
  await deferredInstallPrompt.userChoice;
  deferredInstallPrompt = null;
  setHidden(installButton, true);
});

window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  setHidden(installButton, true);
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js");
  });
}

checkHealth();
loadProjects();
