/**
 * Client-side logic for Data Import view (/import).
 */
(function () {
  "use strict";

  const pathInput = document.getElementById("import-path-input");
  const targetSelect = document.getElementById("import-target-select");
  const conflictSelect = document.getElementById("import-conflict-select");
  const validateBtn = document.getElementById("validate-path-btn");
  const refreshBtn = document.getElementById("refresh-import-files-btn");
  const refreshJobsBtn = document.getElementById("refresh-import-jobs-btn");
  const jobsContainer = document.getElementById("import-jobs-container");
  const selectRootBtn = document.getElementById("select-root-btn");
  const filesList = document.getElementById("import-files-list");
  const validationFeedback = document.getElementById("path-validation-feedback");
  const alertContainer = document.getElementById("import-alert-container");
  const importForm = document.getElementById("import-form");
  const enqueueBtn = document.getElementById("enqueue-import-btn");

  if (!importForm || !pathInput) {
    return;
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  }

  function showAlert(type, htmlContent) {
    alertContainer.innerHTML =
      '<div class="alert alert-' +
      type +
      ' alert-dismissible fade show" role="alert">' +
      htmlContent +
      '<button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>' +
      "</div>";
  }

  function renderValidationResult(data) {
    if (data && data.ok) {
      const kind = data.is_dir ? "Directory" : "File";
      const detected = data.detected_type || "unknown";
      validationFeedback.innerHTML =
        '<span class="badge bg-success-subtle text-success border border-success-subtle me-2">' +
        '<i class="bi bi-check-circle me-1"></i>Valid ' +
        kind +
        "</span>" +
        '<span class="text-muted">' +
        escapeHtml(data.file_count) +
        " JSON file(s) &middot; Detected: <strong>" +
        escapeHtml(detected) +
        "</strong></span>";
    } else {
      const errMsg = (data && data.error) || "Invalid import path.";
      validationFeedback.innerHTML =
        '<span class="badge bg-danger-subtle text-danger border border-danger-subtle me-2">' +
        '<i class="bi bi-exclamation-triangle me-1"></i>Invalid</span>' +
        '<span class="text-danger">' +
        escapeHtml(errMsg) +
        "</span>";
    }
  }

  async function validatePath() {
    const rawPath = (pathInput.value || ".").trim() || ".";
    validationFeedback.innerHTML =
      '<span class="text-muted"><span class="spinner-border spinner-border-sm me-1"></span>Checking path...</span>';
    try {
      const resp = await fetch("/api/import/validate-path", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: rawPath }),
      });
      const data = await resp.json();
      renderValidationResult(data);
      return data;
    } catch (err) {
      renderValidationResult({ ok: false, error: err.message || "Request failed." });
      return null;
    }
  }

  async function refreshFileList() {
    try {
      const resp = await fetch("/api/import/files");
      const data = await resp.json();
      if (!data.ok) {
        showAlert("danger", escapeHtml(data.error || "Failed to list import directory."));
        return;
      }

      const rootEl = document.getElementById("import-root-path");
      if (rootEl && data.import_root) {
        rootEl.textContent = data.import_root;
      }

      const entries = data.entries || [];
      if (entries.length === 0) {
        filesList.innerHTML =
          '<div class="p-4 text-center text-muted small">' +
          '<i class="bi bi-inbox fs-3 d-block mb-2"></i>' +
          "No <code>.json</code> files or subdirectories found in the import directory." +
          "</div>";
        return;
      }

      filesList.innerHTML = entries
        .map(function (entry) {
          const icon = entry.is_dir
            ? '<i class="bi bi-folder-fill text-warning me-2"></i>'
            : '<i class="bi bi-filetype-json text-primary me-2"></i>';
          const badge = entry.is_dir
            ? escapeHtml(entry.file_count) + " json"
            : escapeHtml(entry.size_bytes) + " B";
          const deleteBtn = entry.is_dir
            ? ""
            : '<button type="button" class="btn btn-sm btn-outline-danger me-2 delete-import-file-btn" data-path="' +
              escapeHtml(entry.path) +
              '" title="Delete ' +
              escapeHtml(entry.name) +
              '"><i class="bi bi-trash"></i></button>';
          return (
            '<div class="list-group-item d-flex justify-content-between align-items-center gap-2 p-0">' +
            '<button type="button" class="btn btn-link text-decoration-none text-reset text-start flex-grow-1 d-flex justify-content-between align-items-center py-2 px-3 import-entry-item" data-path="' +
            escapeHtml(entry.path) +
            '">' +
            '<span class="text-truncate me-2">' +
            icon +
            escapeHtml(entry.name) +
            "</span>" +
            '<span class="badge bg-secondary-subtle text-secondary rounded-pill">' +
            badge +
            "</span>" +
            "</button>" +
            deleteBtn +
            "</div>"
          );
        })
        .join("");
    } catch (err) {
      showAlert("danger", escapeHtml(err.message || "Failed to refresh file list."));
    }
  }

  async function deleteImportFile(filePath) {
    if (!confirm("Delete '" + filePath + "' from the import directory?")) {
      return;
    }
    try {
      const resp = await fetch("/api/import/delete-file", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: filePath }),
      });
      const data = await resp.json();
      if (resp.ok && data.ok) {
        if ((pathInput.value || "").trim() === filePath) {
          pathInput.value = ".";
          validationFeedback.innerHTML = "";
        }
        showAlert("success", escapeHtml(data.message || "File deleted."));
        await refreshFileList();
      } else {
        showAlert("danger", escapeHtml(data.error || "Failed to delete file."));
      }
    } catch (err) {
      showAlert("danger", escapeHtml(err.message || "Failed to delete file."));
    }
  }

  filesList.addEventListener("click", function (event) {
    const deleteBtn = event.target.closest(".delete-import-file-btn");
    if (deleteBtn) {
      event.stopPropagation();
      const targetPath = deleteBtn.getAttribute("data-path");
      if (targetPath) {
        deleteImportFile(targetPath);
      }
      return;
    }
    const item = event.target.closest(".import-entry-item");
    if (!item) return;
    pathInput.value = item.getAttribute("data-path") || ".";
    validatePath();
  });

  if (selectRootBtn) {
    selectRootBtn.addEventListener("click", function () {
      pathInput.value = ".";
      validatePath();
    });
  }

  if (validateBtn) {
    validateBtn.addEventListener("click", validatePath);
  }

  async function refreshImportJobs() {
    if (!jobsContainer) return;
    try {
      const resp = await fetch("/api/import/jobs");
      const data = await resp.json();
      if (!data.ok) return;

      const active = data.active_jobs || [];
      const history = data.history || [];

      let html = '<div class="mb-3"><div class="small fw-semibold text-uppercase text-muted mb-2">Queued / Active</div>';
      if (active.length === 0) {
        html += '<div class="text-muted small">No active or queued import jobs.</div>';
      } else {
        html += '<div class="list-group list-group-flush">';
        html += active
          .map(function (j) {
            const errBadge = j.errors > 0
              ? '<span class="badge bg-danger-subtle text-danger">' + escapeHtml(j.errors) + " error(s)</span>"
              : "";
            const statusBadge = j.enabled
              ? '<span class="badge bg-info-subtle text-info">Queued</span>'
              : '<span class="badge bg-secondary-subtle text-secondary">Paused</span>';
            const argsSpan = j.args
              ? '<span class="text-muted small ms-2">' + escapeHtml(j.args) + "</span>"
              : "";
            return (
              '<div class="list-group-item px-0 d-flex flex-wrap justify-content-between align-items-center gap-2">' +
              '<div><span class="badge bg-primary-subtle text-primary me-2">#' +
              escapeHtml(j.id) +
              "</span><code>" +
              escapeHtml(j.subject) +
              "</code>" +
              argsSpan +
              '</div><div class="d-flex align-items-center gap-2">' +
              errBadge +
              statusBadge +
              "</div></div>"
            );
          })
          .join("");
        html += "</div>";
      }
      html += "</div>";

      if (history.length > 0) {
        html += '<div class="pt-2 border-top"><div class="small fw-semibold text-uppercase text-muted mb-2">Recent History</div><div class="list-group list-group-flush">';
        html += history
          .map(function (h) {
            const cls = h.status === "error" ? "bg-danger-subtle text-danger" : "bg-success-subtle text-success";
            const msgSpan = h.message ? '<span class="text-muted small ms-2">' + escapeHtml(h.message) + "</span>" : "";
            return (
              '<div class="list-group-item px-0 d-flex flex-wrap justify-content-between align-items-center gap-2">' +
              '<div><span class="badge bg-secondary-subtle text-secondary me-2">#' +
              escapeHtml(h.id) +
              "</span><code>" +
              escapeHtml(h.subject) +
              "</code>" +
              msgSpan +
              '</div><span class="badge ' +
              cls +
              '">' +
              escapeHtml(h.status || "completed") +
              "</span></div>"
            );
          })
          .join("");
        html += "</div></div>";
      }

      jobsContainer.innerHTML = html;
    } catch (err) {
      // ignore transient refresh failures
    }
  }

  if (refreshBtn) {
    refreshBtn.addEventListener("click", refreshFileList);
  }

  if (refreshJobsBtn) {
    refreshJobsBtn.addEventListener("click", refreshImportJobs);
  }

  importForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const rawPath = (pathInput.value || ".").trim() || ".";
    const target = targetSelect ? targetSelect.value : "auto";
    const conflictStrategy = conflictSelect ? conflictSelect.value : "skip";

    const originalHtml = enqueueBtn.innerHTML;
    enqueueBtn.disabled = true;
    enqueueBtn.innerHTML =
      '<span class="spinner-border spinner-border-sm me-1"></span>Enqueueing...';

    try {
      const resp = await fetch("/api/import/enqueue", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          path: rawPath,
          target: target,
          conflict_strategy: conflictStrategy,
        }),
      });
      const data = await resp.json();
      if (resp.ok && data.ok) {
        showAlert(
          "success",
          escapeHtml(data.message || "Import job enqueued.") +
            ' <a href="/jobs" class="alert-link ms-2">View Jobs &rarr;</a>'
        );
        await refreshImportJobs();
      } else {
        showAlert("danger", escapeHtml(data.error || "Failed to enqueue import job."));
      }
    } catch (err) {
      showAlert("danger", escapeHtml(err.message || "Network error enqueueing import job."));
    } finally {
      enqueueBtn.disabled = false;
      enqueueBtn.innerHTML = originalHtml;
    }
  });
})();
