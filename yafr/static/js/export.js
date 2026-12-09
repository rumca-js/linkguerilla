document.addEventListener("DOMContentLoaded", () => {
  const statusBanner = document.getElementById("export-status-banner");
  const configsList = document.getElementById("export-configs-list");
  const filesList = document.getElementById("export-files-list");
  const form = document.getElementById("export-config-form");
  const formTitle = document.getElementById("export-form-title");
  const resetBtn = document.getElementById("reset-export-form-btn");

  const idInput = document.getElementById("export-config-id");
  const pathInput = document.getElementById("export-local-path");
  const remotePathInput = document.getElementById("export-remote-path");
  const modeInput = document.getElementById("export-data-mode");
  const timeInput = document.getElementById("export-time");
  const enabledInput = document.getElementById("export-enabled");
  const entriesInput = document.getElementById("export-entries");
  const bookmarksInput = document.getElementById("export-bookmarks");
  const permanentsInput = document.getElementById("export-permanents");

  function showStatus(message, isError = false) {
    if (!statusBanner) return;
    statusBanner.textContent = message;
    statusBanner.className = `alert mb-4 ${isError ? "alert-danger" : "alert-success"}`;
  }

  function resetForm() {
    idInput.value = "";
    pathInput.value = "";
    if (remotePathInput) remotePathInput.value = "";
    modeInput.value = "notime";
    timeInput.value = "";
    enabledInput.checked = true;
    entriesInput.checked = true;
    bookmarksInput.checked = false;
    permanentsInput.checked = false;
    formTitle.textContent = "New Export Profile";
    resetBtn.classList.add("d-none");
  }

  async function loadConfigs() {
    const res = await fetch("/api/export/configs");
    const data = await res.json();
    if (!res.ok || !data.ok) {
      configsList.innerHTML = `<div class="p-3 text-danger small">${data.error || "Failed to load configs."}</div>`;
      return;
    }
    if (!data.configs.length) {
      configsList.innerHTML = '<div class="p-3 text-muted small">No export profiles configured yet.</div>';
      return;
    }

    configsList.innerHTML = "";
    data.configs.forEach((cfg) => {
      const item = document.createElement("div");
      item.className = "list-group-item d-flex flex-wrap justify-content-between align-items-center gap-2 py-2 px-3";
      const badgeClass = cfg.enabled ? "bg-success-subtle text-success" : "bg-secondary-subtle text-secondary";
      const timeLabel = cfg.export_time ? ` @ ${cfg.export_time}` : "";
      item.innerHTML = `
        <div>
          <div class="fw-semibold small">#${cfg.id} <code>${cfg.local_path || "."}</code> <span class="badge ${badgeClass} ms-1">${cfg.enabled ? "enabled" : "disabled"}</span></div>
          <div class="text-muted small">${cfg.export_type} / ${cfg.export_data}${timeLabel}</div>
          <div class="text-muted small remote-path-label d-none"></div>
        </div>
        <div class="d-flex gap-1">
          <button type="button" class="btn btn-sm btn-outline-primary run-cfg-btn" ${cfg.enabled ? "" : "disabled"}>Run</button>
          <button type="button" class="btn btn-sm btn-outline-secondary edit-cfg-btn">Edit</button>
          <button type="button" class="btn btn-sm btn-outline-danger del-cfg-btn">Delete</button>
        </div>
      `;
      if (cfg.remote_path) {
        const remoteEl = item.querySelector(".remote-path-label");
        remoteEl.textContent = `Remote: ${cfg.remote_path}`;
        remoteEl.classList.remove("d-none");
      }

      item.querySelector(".run-cfg-btn").addEventListener("click", async () => {
        const r = await fetch("/api/export/enqueue", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ config_id: cfg.id }),
        });
        const d = await r.json();
        showStatus(d.message || d.error || "Export enqueued.", !r.ok);
      });

      item.querySelector(".edit-cfg-btn").addEventListener("click", () => {
        idInput.value = cfg.id;
        pathInput.value = cfg.local_path || "";
        if (remotePathInput) remotePathInput.value = cfg.remote_path || "";
        modeInput.value = cfg.export_data || "notime";
        timeInput.value = cfg.export_time ? cfg.export_time.slice(0, 5) : "";
        enabledInput.checked = !!cfg.enabled;
        entriesInput.checked = !!cfg.export_entries;
        bookmarksInput.checked = !!cfg.export_entries_bookmarks;
        permanentsInput.checked = !!cfg.export_entries_permanents;
        formTitle.textContent = `Edit Export Profile #${cfg.id}`;
        resetBtn.classList.remove("d-none");
      });

      item.querySelector(".del-cfg-btn").addEventListener("click", async () => {
        const r = await fetch(`/api/export/configs/${cfg.id}`, { method: "DELETE" });
        const d = await r.json();
        showStatus(r.ok ? `Deleted profile #${cfg.id}.` : (d.error || "Delete failed."), !r.ok);
        loadConfigs();
      });

      configsList.appendChild(item);
    });
  }

  async function loadFiles() {
    const res = await fetch("/api/export/files");
    const data = await res.json();
    if (!res.ok || !data.ok) return;
    if (!data.entries.length) {
      filesList.innerHTML = '<div class="p-3 text-muted small">No exported files yet.</div>';
      return;
    }
    filesList.innerHTML = "";
    data.entries.forEach((entry) => {
      const row = document.createElement("div");
      row.className = "list-group-item d-flex justify-content-between align-items-center gap-2 py-2 px-3";
      const icon = entry.is_dir
        ? '<i class="bi bi-folder-fill text-warning me-2"></i>'
        : '<i class="bi bi-filetype-json text-primary me-2"></i>';
      const dlBtn = entry.is_dir
        ? ""
        : `<a href="/api/export/download/${encodeURI(entry.path)}" class="btn btn-sm btn-outline-primary"><i class="bi bi-download"></i></a>`;
      row.innerHTML = `<span class="text-truncate small">${icon}${entry.path}</span>${dlBtn}`;
      filesList.appendChild(row);
    });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      local_path: pathInput.value.trim(),
      remote_path: remotePathInput ? remotePathInput.value.trim() : "",
      export_type: "local",
      export_data: modeInput.value,
      export_time: timeInput.value || null,
      enabled: enabledInput.checked,
      export_entries: entriesInput.checked,
      export_entries_bookmarks: bookmarksInput.checked,
      export_entries_permanents: permanentsInput.checked,
      format_json: true,
    };
    const existingId = idInput.value.trim();
    const url = existingId ? `/api/export/configs/${existingId}` : "/api/export/configs";
    const method = existingId ? "PUT" : "POST";

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      showStatus(data.error || "Failed to save profile.", true);
      return;
    }
    showStatus(`Saved export profile #${data.config.id}.`);
    resetForm();
    loadConfigs();
  });

  resetBtn.addEventListener("click", resetForm);

  document.getElementById("run-all-exports-btn").addEventListener("click", async () => {
    const res = await fetch("/api/export/enqueue", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    const data = await res.json();
    showStatus(data.message || data.error || "Enqueued exports.", !res.ok);
  });

  document.getElementById("refresh-export-files-btn").addEventListener("click", loadFiles);

  loadConfigs();
});
