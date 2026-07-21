// ============================================================================
// ILoveCanvas — frontend logic
// Handles: connecting to Canvas, listing courses, starting a download job,
// and polling its progress until it finishes.
// ============================================================================

let token = "";
let baseUrl = "";
let pollTimer = null;

const el = (id) => document.getElementById(id);

// ----------------------------------------------------------------------------
// Step 1: connect (base URL + access token) -> fetch course list
// ----------------------------------------------------------------------------

el("connect-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  baseUrl = el("base_url").value.trim();
  token = el("token").value.trim();

  const errorBox = el("connect-error");
  const connectButton = el("btn-connect");

  errorBox.classList.add("hidden");
  errorBox.textContent = "";
  connectButton.disabled = true;
  connectButton.textContent = "Searching…";

  try {
    const response = await fetch("/api/courses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_url: baseUrl, token: token }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unknown error");

    populateCourseSelect(data.courses);

    el("connect-panel").classList.add("hidden");
    el("course-panel").classList.remove("hidden");
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.classList.remove("hidden");
  } finally {
    connectButton.disabled = false;
    connectButton.textContent = "Find my courses";
  }
});

function populateCourseSelect(courses) {
  const select = el("course-select");
  select.innerHTML = "";

  courses.forEach((course) => {
    const option = document.createElement("option");
    option.value = course.id;
    option.textContent = course.course_code
      ? `${course.name} (${course.course_code})`
      : course.name;
    option.dataset.name = course.name;
    select.appendChild(option);
  });
}

// ----------------------------------------------------------------------------
// Navigation between panels
// ----------------------------------------------------------------------------

el("btn-back").addEventListener("click", () => {
  el("course-panel").classList.add("hidden");
  el("connect-panel").classList.remove("hidden");
});

el("btn-restart").addEventListener("click", () => {
  // Course list is already in memory, so just go back to picking one.
  if (pollTimer) clearInterval(pollTimer);
  el("progress-panel").classList.add("hidden");
  el("btn-restart").classList.add("hidden");
  el("course-panel").classList.remove("hidden");
  el("btn-download").disabled = false;
});

// ----------------------------------------------------------------------------
// Step 2: start a download job for the selected course
// ----------------------------------------------------------------------------

el("course-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const select = el("course-select");
  const courseId = select.value;
  const courseName = select.selectedOptions[0].dataset.name;
  const downloadButton = el("btn-download");

  downloadButton.disabled = true;

  const response = await fetch("/api/start_download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      base_url: baseUrl,
      token: token,
      course_id: courseId,
      course_name: courseName,
    }),
  });
  const data = await response.json();

  if (!response.ok) {
    alert(data.error || "Could not start the download");
    downloadButton.disabled = false;
    return;
  }

  // Reset progress UI for a fresh job
  el("status-course-name").textContent = courseName;
  el("progress-bar").value = 0;
  el("stat-total").textContent = "0";
  el("stat-done").textContent = "0";
  el("stat-skipped").textContent = "0";
  el("stat-failed").textContent = "0";
  el("current-files").innerHTML = "";
  el("log-list").innerHTML = "";
  el("btn-restart").classList.add("hidden");

  el("course-panel").classList.add("hidden");
  el("progress-panel").classList.remove("hidden");

  pollProgress(data.job_id);
});

// ----------------------------------------------------------------------------
// Step 3: poll job progress until it completes or errors out
// ----------------------------------------------------------------------------

function pollProgress(jobId) {
  if (pollTimer) clearInterval(pollTimer);

  pollTimer = setInterval(async () => {
    const response = await fetch(`/api/progress/${jobId}`);
    const job = await response.json();
    if (!response.ok) {
      clearInterval(pollTimer);
      return;
    }

    renderProgress(job);

    if (job.status === "completado" || job.status === "error") {
      clearInterval(pollTimer);
      el("btn-restart").classList.remove("hidden");
    }
  }, 900);
}

function renderProgress(job) {
  const percent = job.total ? Math.round((job.done / job.total) * 100) : 0;

  el("progress-bar").value = percent;
  el("stat-total").textContent = job.total;
  el("stat-done").textContent = job.done;
  el("stat-skipped").textContent = job.skipped;
  el("stat-failed").textContent = job.failed;

  const badge = el("status-badge");
  badge.textContent = job.status;
  badge.className = "status-badge " + job.status;

  el("current-files").innerHTML = job.current_files
    .map((name) => `<li>${escapeHtml(name)}</li>`)
    .join("");

  el("log-list").innerHTML = job.log
    .map((line) => `<li>${escapeHtml(line)}</li>`)
    .join("");

  const logList = el("log-list");
  logList.scrollTop = logList.scrollHeight;
}

// Small helper to avoid injecting raw HTML from log/file names into the page.
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}
