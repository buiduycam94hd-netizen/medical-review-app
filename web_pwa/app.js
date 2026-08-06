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
const accessPanel = document.querySelector("#access-panel");
const accessTokenInput = document.querySelector("#access-token");
const saveAccessTokenButton = document.querySelector("#save-access-token");
const accessStatus = document.querySelector("#access-status");
const releaseStatus = document.querySelector("#release-status");

let activeProjectId = null;
let currentProjectDetail = null;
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
      ...(sessionStorage.getItem("medreview_access_token")
        ? { "X-MedReview-Token": sessionStorage.getItem("medreview_access_token") }
        : {}),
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

saveAccessTokenButton.addEventListener("click", async () => {
  const token = accessTokenInput.value.trim();
  if (token.length < 16) {
    accessStatus.textContent = "Token phải có ít nhất 16 ký tự.";
    return;
  }
  sessionStorage.setItem("medreview_access_token", token);
  accessTokenInput.value = "";
  accessStatus.textContent = "Đã áp dụng token cho tab hiện tại.";
  clearError();
  await loadProjects();
});

async function downloadProtected(url, filename) {
  const headers = sessionStorage.getItem("medreview_access_token")
    ? { "X-MedReview-Token": sessionStorage.getItem("medreview_access_token") }
    : {};
  const response = await fetch(url, { cache: "no-store", headers });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      detail = payload.detail || detail;
    } catch {
      // Keep the status-only error.
    }
    throw new Error(detail);
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename || "download";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
}

async function checkHealth() {
  try {
    const data = await api("/api/health");
    healthLabel.textContent =
      `Backend v${data.version} • ${data.max_sources} nguồn • ${data.max_project_mb} MB/project`;
    setHidden(accessPanel, !data.access_token_required);
    if (data.access_token_required) {
      accessStatus.textContent = sessionStorage.getItem("medreview_access_token")
        ? "Token đã được lưu cho tab hiện tại."
        : "Cần nhập token trước khi mở project hoặc chạy API.";
    }
    releaseStatus.textContent =
      `${data.release_channel} • schema ${data.schema_version} • language ${data.language_policy_version}`;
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
    currentProjectDetail = detail;
    refreshStudioSourceOptions(detail.sources);
    setHidden(studioPanel, false);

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
    setHidden(studioPanel, true);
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
    [
      "Độ phủ chunk",
      metrics.chunk_coverage_ratio == null
        ? "—"
        : `${Math.round(metrics.chunk_coverage_ratio * 100)}%`,
    ],
    ["Chunk", `${metrics.chunks_processed ?? "—"}/${metrics.chunks_total ?? "—"}`],
    ["Evidence", metrics.evidence_units ?? "—"],
    ["Chương", `${metrics.chapters_completed ?? "—"}/${metrics.chapters_planned ?? "—"}`],
    [
      "Ngôn ngữ",
      metrics.language_integrity_passed === 1
        ? "Đạt"
        : metrics.language_integrity_passed === 0
          ? "Không đạt"
          : "—",
    ],
    ["Trường đã sửa", metrics.language_fields_repaired ?? "—"],
    ["Claims", metrics.claims ?? "—"],
    [
      "Truy vết Quality Gate",
      metrics.source_coverage_ratio == null
        ? "—"
        : `${Math.round(metrics.source_coverage_ratio * 100)}%`,
    ],
    ["Lượt AI", metrics.ai_calls ?? "—"],
    ["Cache intake", metrics.intake_cache_hits ?? "—"],
    ["Cache evidence", metrics.evidence_cache_hits ?? "—"],
    ["Cache chapter", metrics.chapter_cache_hits ?? "—"],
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
    source_structure: "Source structure",
    chunk_catalog: "Chunk catalog",
    chapter_plan: "Chapter plan",
    evidence_store: "Evidence store",
    coverage_report: "Coverage report",
    review_bundle: "ReviewBundle v1.1",
    generation_metrics: "Generation metrics",
    review_spec: "ReviewSpec JSON",
    quality_report: "Quality report",
    docx: "Medical Review DOCX",
  };
  downloads.replaceChildren();

  Object.entries(downloadMap || {}).forEach(([name, href]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "download-button";
    button.textContent = labels[name] || name;
    button.addEventListener("click", async () => {
      try {
        await downloadProtected(href, labels[name] || name);
      } catch (error) {
        showError(error.message);
      }
    });
    downloads.append(button);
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
  window.addEventListener("load", async () => {
    const registration = await navigator.serviceWorker.register("/service-worker.js");
    registration.addEventListener("updatefound", () => {
      const worker = registration.installing;
      if (!worker) return;
      worker.addEventListener("statechange", () => {
        if (worker.state === "installed" && navigator.serviceWorker.controller) {
          releaseStatus.textContent = "Có bản giao diện mới — tải lại trang để cập nhật";
        }
      });
    });
  });
}

checkHealth();
loadProjects();


// Human Review Studio v0.9
const studioPanel = document.querySelector("#studio-panel");
const openStudioButton = document.querySelector("#open-studio");
const reviewVersionSelect = document.querySelector("#review-version");
const reviewJson = document.querySelector("#review-json");
const reviewChangeSummary = document.querySelector("#review-change-summary");
const studioSource = document.querySelector("#studio-source");
const studioPageNumber = document.querySelector("#studio-page-number");
const cropStage = document.querySelector("#crop-stage");
const pagePreviewImage = document.querySelector("#page-preview-image");
const cropBox = document.querySelector("#crop-box");
const cropCoordinates = document.querySelector("#crop-coordinates");
const candidateList = document.querySelector("#candidate-list");
const figureList = document.querySelector("#figure-list");
const provenanceList = document.querySelector("#provenance-list");
const preflightResult = document.querySelector("#preflight-result");
const studioDownload = document.querySelector("#studio-download");
let currentReviewSnapshot = null;
let cropNorm = [0.10, 0.10, 0.90, 0.90];
let cropStart = null;

function refreshStudioSourceOptions(sources = []) {
  if (!studioSource) return;
  studioSource.replaceChildren();
  sources
    .filter((source) => source.extension.toLowerCase() === ".pdf")
    .forEach((source) => {
      const option = document.createElement("option");
      option.value = source.source_id;
      option.textContent = `${source.original_name} (${source.page_count || "?"} trang)`;
      studioSource.append(option);
    });
}

function setStudioPane(targetId) {
  document.querySelectorAll(".studio-pane").forEach((pane) => {
    setHidden(pane, pane.id !== targetId);
  });
  document.querySelectorAll(".studio-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.studioTarget === targetId);
  });
}

document.querySelectorAll(".studio-tab").forEach((tab) => {
  tab.addEventListener("click", () => setStudioPane(tab.dataset.studioTarget));
});

async function loadReviewStudio() {
  if (!activeProjectId) {
    showError("Hãy mở một project trước.");
    return;
  }
  try {
    clearError();
    const snapshot = await api(`/api/projects/${activeProjectId}/studio/review`);
    currentReviewSnapshot = snapshot;
    reviewJson.value = JSON.stringify(snapshot.review, null, 2);
    await loadReviewVersions();
    await loadStudioFigures();
    setHidden(studioPanel, false);
  } catch (error) {
    showError(error.message);
  }
}

async function loadReviewVersions() {
  const versions = await api(`/api/projects/${activeProjectId}/studio/review/versions`);
  reviewVersionSelect.replaceChildren();
  versions.forEach((version) => {
    const option = document.createElement("option");
    option.value = version.version_number;
    option.textContent = `v${version.version_number} — ${version.change_summary}`;
    option.selected = currentReviewSnapshot &&
      version.version_number === currentReviewSnapshot.version.version_number;
    reviewVersionSelect.append(option);
  });
}

openStudioButton.addEventListener("click", loadReviewStudio);

document.querySelector("#save-review").addEventListener("click", async () => {
  try {
    const review = JSON.parse(reviewJson.value);
    currentReviewSnapshot = await api(
      `/api/projects/${activeProjectId}/studio/review`,
      {
        method: "PUT",
        body: JSON.stringify({
          review,
          change_summary: reviewChangeSummary.value || "Manual review edit",
        }),
      },
    );
    reviewJson.value = JSON.stringify(currentReviewSnapshot.review, null, 2);
    await loadReviewVersions();
  } catch (error) {
    showError(`Không lưu được ReviewSpec: ${error.message}`);
  }
});

document.querySelector("#activate-review").addEventListener("click", async () => {
  try {
    currentReviewSnapshot = await api(
      `/api/projects/${activeProjectId}/studio/review/activate`,
      {
        method: "POST",
        body: JSON.stringify({ version_number: Number(reviewVersionSelect.value) }),
      },
    );
    reviewJson.value = JSON.stringify(currentReviewSnapshot.review, null, 2);
    await loadReviewVersions();
  } catch (error) {
    showError(error.message);
  }
});

document.querySelector("#normalize-references").addEventListener("click", async () => {
  try {
    currentReviewSnapshot = await api(
      `/api/projects/${activeProjectId}/studio/review/normalize-references`,
      { method: "POST", body: JSON.stringify({}) },
    );
    reviewJson.value = JSON.stringify(currentReviewSnapshot.review, null, 2);
    await loadReviewVersions();
  } catch (error) {
    showError(error.message);
  }
});

document.querySelector("#rewrite-section").addEventListener("click", async () => {
  const mode = document.querySelector("#rewrite-mode").value;
  let sessionId = null;
  try {
    if (mode === "live") {
      if (!apiKeyInput.value.trim()) throw new Error("Hãy nhập Gemini API key ở phần pipeline.");
      const session = await api("/api/session/gemini-key", {
        method: "POST",
        body: JSON.stringify({ api_key: apiKeyInput.value.trim() }),
      });
      sessionId = session.session_id;
      apiKeyInput.value = "";
    }
    currentReviewSnapshot = await api(
      `/api/projects/${activeProjectId}/studio/review/rewrite`,
      {
        method: "POST",
        body: JSON.stringify({
          section_index: Number(document.querySelector("#rewrite-section-index").value),
          instruction: document.querySelector("#rewrite-instruction").value,
          mode,
          session_id: sessionId,
          preserve_numbers: true,
          preserve_citations: true,
        }),
      },
    );
    reviewJson.value = JSON.stringify(currentReviewSnapshot.review, null, 2);
    await loadReviewVersions();
  } catch (error) {
    showError(error.message);
  }
});

function updateCropBox() {
  const [x0, y0, x1, y1] = cropNorm;
  cropBox.style.left = `${x0 * 100}%`;
  cropBox.style.top = `${y0 * 100}%`;
  cropBox.style.width = `${(x1 - x0) * 100}%`;
  cropBox.style.height = `${(y1 - y0) * 100}%`;
  cropCoordinates.textContent = `clip_norm: ${cropNorm.map((v) => v.toFixed(3)).join(", ")}`;
}

function pointerNorm(event) {
  const rect = cropStage.getBoundingClientRect();
  return [
    Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)),
    Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height)),
  ];
}

cropStage.addEventListener("pointerdown", (event) => {
  cropStart = pointerNorm(event);
  cropStage.setPointerCapture(event.pointerId);
  cropNorm = [cropStart[0], cropStart[1], cropStart[0] + 0.001, cropStart[1] + 0.001];
  updateCropBox();
});

cropStage.addEventListener("pointermove", (event) => {
  if (!cropStart) return;
  const current = pointerNorm(event);
  cropNorm = [
    Math.min(cropStart[0], current[0]),
    Math.min(cropStart[1], current[1]),
    Math.max(cropStart[0], current[0]),
    Math.max(cropStart[1], current[1]),
  ];
  updateCropBox();
});

cropStage.addEventListener("pointerup", () => {
  cropStart = null;
});

async function loadPagePreview() {
  const sourceId = studioSource.value;
  const pageNumber = Number(studioPageNumber.value);
  if (!sourceId) throw new Error("Project chưa có nguồn PDF.");
  pagePreviewImage.src = `/api/projects/${activeProjectId}/sources/${sourceId}/studio/pages/${pageNumber}?t=${Date.now()}`;
  pagePreviewImage.onload = () => {
    cropNorm = [0.10, 0.10, 0.90, 0.90];
    updateCropBox();
    setHidden(cropStage, false);
  };
}

document.querySelector("#load-page-preview").addEventListener("click", () => {
  loadPagePreview().catch((error) => showError(error.message));
});

function renderCandidates(result) {
  candidateList.replaceChildren();
  result.candidates.forEach((candidate) => {
    const card = document.createElement("div");
    card.className = "studio-card";
    const image = document.createElement("img");
    image.src = candidate.image_url;
    image.alt = candidate.caption || candidate.candidate_id;
    const text = document.createElement("p");
    text.textContent = `${candidate.candidate_id} • trang ${candidate.page_number}`;
    const button = document.createElement("button");
    button.className = "secondary";
    button.type = "button";
    button.textContent = "Chọn candidate";
    button.addEventListener("click", async () => {
      await api(`/api/projects/${activeProjectId}/studio/figures/select-candidate`, {
        method: "POST",
        body: JSON.stringify({
          source_id: result.source_id,
          candidate_id: candidate.candidate_id,
          caption: candidate.caption,
          source_note: candidate.source_note,
        }),
      });
      await loadStudioFigures();
    });
    card.append(image, text, button);
    candidateList.append(card);
  });
}

document.querySelector("#scan-figures").addEventListener("click", async () => {
  try {
    const sourceId = studioSource.value;
    const result = await api(
      `/api/projects/${activeProjectId}/sources/${sourceId}/studio/scan`,
      { method: "POST", body: JSON.stringify({}) },
    );
    renderCandidates(result);
  } catch (error) {
    showError(error.message);
  }
});

document.querySelector("#create-figure-crop").addEventListener("click", async () => {
  try {
    if (cropNorm[2] - cropNorm[0] < 0.01 || cropNorm[3] - cropNorm[1] < 0.01) {
      throw new Error("Vùng crop quá nhỏ.");
    }
    await api(`/api/projects/${activeProjectId}/studio/figures`, {
      method: "POST",
      body: JSON.stringify({
        source_id: studioSource.value,
        page_number: Number(studioPageNumber.value),
        clip_norm: cropNorm,
        render_dpi: Number(document.querySelector("#figure-dpi").value),
        caption: document.querySelector("#figure-caption").value,
        source_note: document.querySelector("#figure-source-note").value,
        alt_text: document.querySelector("#figure-alt-text").value,
        interpretation: [],
      }),
    });
    await loadStudioFigures();
  } catch (error) {
    showError(error.message);
  }
});

async function loadStudioFigures() {
  if (!activeProjectId) return;
  const figures = await api(`/api/projects/${activeProjectId}/studio/figures`);
  figureList.replaceChildren();
  figures.forEach((view) => {
    const card = document.createElement("div");
    card.className = "studio-card";
    const image = document.createElement("img");
    image.src = view.image_url;
    image.alt = view.figure.alt_text || view.figure.caption;
    const text = document.createElement("p");
    text.textContent = `${view.figure.status} • trang ${view.figure.page_number} • ${view.figure.caption}`;
    const select = document.createElement("button");
    select.type = "button";
    select.className = "secondary";
    select.textContent = "Đánh dấu selected";
    select.addEventListener("click", async () => {
      await api(`/api/projects/${activeProjectId}/studio/figures/${view.figure.figure_id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "selected" }),
      });
      await loadStudioFigures();
    });
    const insert = document.createElement("button");
    insert.type = "button";
    insert.className = "primary";
    insert.textContent = "Chèn vào section 0";
    insert.addEventListener("click", async () => {
      currentReviewSnapshot = await api(
        `/api/projects/${activeProjectId}/studio/figures/${view.figure.figure_id}/insert`,
        {
          method: "POST",
          body: JSON.stringify({
            section_index: 0,
            block_index: null,
            width_cm: 15.5,
            change_summary: `Insert figure ${view.figure.figure_id}`,
          }),
        },
      );
      reviewJson.value = JSON.stringify(currentReviewSnapshot.review, null, 2);
      await loadReviewVersions();
    });
    const actions = document.createElement("div");
    actions.className = "button-row";
    actions.append(select, insert);
    card.append(image, text, actions);
    figureList.append(card);
  });
}

document.querySelector("#load-provenance").addEventListener("click", async () => {
  try {
    const records = await api(`/api/projects/${activeProjectId}/studio/provenance`);
    provenanceList.replaceChildren();
    records.forEach((record) => {
      const card = document.createElement("div");
      card.className = "studio-card";
      const title = document.createElement("strong");
      title.textContent = `${record.claim_id} • ${record.section_title} • ${record.status}`;
      const text = document.createElement("p");
      text.textContent = record.claim_text;
      const links = document.createElement("ul");
      links.className = "provenance-links";
      record.source_links.forEach((link) => {
        const item = document.createElement("li");
        item.textContent = `${link.source_file}, trang ${link.source_pages.join(", ")} • score ${link.evidence_score.toFixed(2)}`;
        links.append(item);
      });
      const verify = document.createElement("button");
      verify.type = "button";
      verify.className = "secondary";
      verify.textContent = "Đánh dấu user_verified";
      verify.addEventListener("click", async () => {
        await api(`/api/projects/${activeProjectId}/studio/provenance/${record.claim_id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "user_verified", reviewer_note: "Verified in Human Review Studio" }),
        });
        verify.textContent = "Đã xác nhận";
        verify.disabled = true;
      });
      card.append(title, text, links, verify);
      provenanceList.append(card);
    });
  } catch (error) {
    showError(error.message);
  }
});

document.querySelector("#save-approval").addEventListener("click", async () => {
  try {
    await api(`/api/projects/${activeProjectId}/studio/approvals`, {
      method: "PUT",
      body: JSON.stringify({
        section_index: Number(document.querySelector("#approval-section-index").value),
        section_title: document.querySelector("#approval-section-title").value,
        status: document.querySelector("#approval-status").value,
        reviewer_note: document.querySelector("#approval-note").value || null,
      }),
    });
  } catch (error) {
    showError(error.message);
  }
});

function renderPreflight(report) {
  const cls = report.passed ? "notice success" : "notice error";
  const rows = report.issues.map((issue) =>
    `<tr><td>${issue.severity}</td><td>${issue.code}</td><td>${issue.message}</td></tr>`,
  ).join("");
  preflightResult.innerHTML = `
    <div class="${cls}">
      Passed: ${report.passed} • errors=${report.error_count} • warnings=${report.warning_count}
    </div>
    <table class="preflight-table">
      <thead><tr><th>Mức</th><th>Mã</th><th>Thông báo</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

document.querySelector("#run-preflight").addEventListener("click", async () => {
  try {
    const report = await api(`/api/projects/${activeProjectId}/studio/preflight`, {
      method: "POST",
      body: JSON.stringify({ strict: document.querySelector("#studio-strict").checked }),
    });
    renderPreflight(report);
  } catch (error) {
    showError(error.message);
  }
});

document.querySelector("#export-studio-docx").addEventListener("click", async () => {
  try {
    const result = await api(`/api/projects/${activeProjectId}/studio/export`, {
      method: "POST",
      body: JSON.stringify({
        strict: document.querySelector("#studio-strict").checked,
        allow_draft: document.querySelector("#allow-draft-export").checked,
      }),
    });
    renderPreflight(result.preflight);
    if (result.download_url) {
      studioDownload.dataset.downloadUrl = result.download_url;
      studioDownload.dataset.downloadName = result.output_name || "medical_review.docx";
      studioDownload.textContent = `Tải ${result.output_name}`;
      setHidden(studioDownload, false);
    } else {
      setHidden(studioDownload, true);
    }
  } catch (error) {
    showError(error.message);
  }
});

studioDownload.addEventListener("click", async (event) => {
  event.preventDefault();
  const url = studioDownload.dataset.downloadUrl;
  if (!url) return;
  try {
    await downloadProtected(url, studioDownload.dataset.downloadName || "medical_review.docx");
  } catch (error) {
    showError(error.message);
  }
});

updateCropBox();
