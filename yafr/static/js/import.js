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
          return (
            '<button type="button" class="list-group-item list-group-item-action d-flex justify-content-between align-items-center import-entry-item" data-path="' +
            escapeHtml(entry.path) +
            '">' +
            '<span class="text-truncate me-2">' +
            icon +
            escapeHtml(entry.name) +
            "</span>" +
            '<span class="badge bg-secondary-subtle text-secondary rounded-pill">' +
            badge +
            "</span>" +
            "</button>"
          );
        })
        .join("");
    } catch (err) {
      showAlert("danger", escapeHtml(err.message || "Failed to refresh file list."));
    }
  }

  filesList.addEventListener("click", function (event) {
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

  if (refreshBtn) {
    refreshBtn.addEventListener("click", refreshFileList);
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
