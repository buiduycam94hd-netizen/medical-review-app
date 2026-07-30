const form = document.querySelector("#job-form");
const submitButton = document.querySelector("#submit-button");
const modeSelect = document.querySelector("#mode");
const confirmNoPhi = document.querySelector("#confirm-no-phi");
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
let pollTimer = null;
let deferredInstallPrompt = null;

function setHidden(element, hidden) { element.classList.toggle("hidden", hidden); }
function updateConnectivity() { setHidden(offlineBanner, navigator.onLine); }
window.addEventListener("online", updateConnectivity);
window.addEventListener("offline", updateConnectivity);
updateConnectivity();

modeSelect.addEventListener("change", () => {
  confirmNoPhi.required = modeSelect.value === "live";
});

async function checkHealth() {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Backend không sẵn sàng.");
    healthLabel.textContent = `Backend v${data.version} • model ${data.default_model}`;
  } catch (error) {
    healthLabel.textContent = `Backend lỗi: ${error.message}`;
  }
}

function renderMetrics(data) {
  const metrics = data.metrics || {};
  if (Object.keys(metrics).length === 0) {
    setHidden(metricsPanel, true);
    return;
  }
  const items = [
    ["Trang", metrics.pages ?? "—"],
    ["Claims", metrics.claims ?? "—"],
    ["Truy vết nguồn", metrics.source_coverage_ratio == null ? "—" : `${Math.round(metrics.source_coverage_ratio * 100)}%`],
    ["Hỗ trợ số liệu", metrics.numeric_support_ratio == null ? "—" : `${Math.round(metrics.numeric_support_ratio * 100)}%`],
    ["Lỗi", metrics.errors ?? "—"],
    ["Cảnh báo", metrics.warnings ?? "—"],
  ];
  metricsPanel.innerHTML = items.map(([label, value]) => `<div class="metric"><strong>${value}</strong><span>${label}</span></div>`).join("");
  setHidden(metricsPanel, false);
}

function renderDownloads(downloadMap) {
  const labels = {
    inspection_report: "Inspection report",
    review_spec: "ReviewSpec JSON",
    quality_report: "Quality report",
    docx: "Medical Review DOCX",
  };
  downloads.innerHTML = Object.entries(downloadMap).map(([name, href]) => `<a href="${href}" download>${labels[name] || name}</a>`).join("");
  setHidden(downloadsPanel, Object.keys(downloadMap).length === 0);
}

function renderJob(data) {
  setHidden(jobPanel, false);
  statusPill.textContent = data.status;
  progress.value = data.progress;
  progressLabel.textContent = data.message;
  jobIdLabel.textContent = `Job: ${data.job_id}`;
  renderMetrics(data);

  if (data.quality_passed === true) {
    qualityResult.className = "notice success";
    qualityResult.textContent = "Clinical Quality Gate đạt.";
  } else if (data.quality_passed === false) {
    qualityResult.className = "notice error";
    qualityResult.textContent = "Quality Gate chưa đạt. DOCX chỉ là bản nháp cần kiểm tra.";
  } else {
    qualityResult.className = "";
    qualityResult.textContent = "";
  }

  if (data.error) {
    errorBox.textContent = data.error;
    setHidden(errorBox, false);
  } else {
    setHidden(errorBox, true);
  }
  renderDownloads(data.downloads || {});
}

async function pollJob(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không đọc được trạng thái job.");
    renderJob(data);
    if (data.status === "completed" || data.status === "failed") {
      clearInterval(pollTimer);
      pollTimer = null;
      submitButton.disabled = false;
      submitButton.textContent = "Bắt đầu xử lý";
    }
  } catch (error) {
    clearInterval(pollTimer);
    pollTimer = null;
    submitButton.disabled = false;
    submitButton.textContent = "Bắt đầu xử lý";
    errorBox.textContent = error.message;
    setHidden(errorBox, false);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!navigator.onLine) {
    errorBox.textContent = "Không thể xử lý PDF khi đang ngoại tuyến.";
    setHidden(jobPanel, false);
    setHidden(errorBox, false);
    return;
  }
  if (modeSelect.value === "live" && !confirmNoPhi.checked) {
    errorBox.textContent = "Cần xác nhận PDF không chứa thông tin định danh người bệnh.";
    setHidden(jobPanel, false);
    setHidden(errorBox, false);
    return;
  }

  const formData = new FormData(form);
  formData.set("confirm_no_phi", String(confirmNoPhi.checked));
  formData.set("fail_on_warning", String(document.querySelector("#fail-on-warning").checked));
  submitButton.disabled = true;
  submitButton.textContent = "Đang gửi...";
  setHidden(downloadsPanel, true);
  setHidden(jobPanel, false);
  setHidden(errorBox, true);
  progress.value = 0;
  progressLabel.textContent = "Đang tải PDF lên backend...";

  try {
    const response = await fetch("/api/jobs", { method: "POST", body: formData });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không thể tạo job.");
    renderJob(data);
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(() => pollJob(data.job_id), 1500);
    await pollJob(data.job_id);
  } catch (error) {
    submitButton.disabled = false;
    submitButton.textContent = "Bắt đầu xử lý";
    errorBox.textContent = error.message;
    setHidden(errorBox, false);
  }
});

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstallPrompt = event;
  setHidden(installButton, false);
});
installButton.addEventListener("click", async () => {
  if (!deferredInstallPrompt) return;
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
  window.addEventListener("load", () => navigator.serviceWorker.register("/service-worker.js"));
}
checkHealth();
