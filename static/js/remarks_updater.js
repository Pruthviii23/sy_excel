(function () {
  const uploadForm = document.getElementById("upload-form");

  const masterDropzone = document.getElementById("master-dropzone");
  const masterInput = document.getElementById("master_file");
  const masterText = document.getElementById("master-dropzone-text");

  const remarksDropzone = document.getElementById("remarks-dropzone");
  const remarksInput = document.getElementById("remarks_files");
  const remarksText = document.getElementById("remarks-dropzone-text");
  const remarksFileList = document.getElementById("remarks-file-list");

  const submitBtn = document.getElementById("submit-btn");
  const submitLabel = document.getElementById("submit-label");
  const startOverBtn = document.getElementById("start-over-btn");

  const states = {
    idle: document.getElementById("state-idle"),
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    success: document.getElementById("state-success"),
  };

  function showState(name) {
    Object.values(states).forEach((el) => el.classList.add("hidden"));
    states[name].classList.remove("hidden");
  }

  // --- Generic dropzone wiring ---------------------------------------------
  function wireDropzone(dropzone, input, onFilesChosen) {
    dropzone.addEventListener("click", () => input.click());
    dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") input.click();
    });
    ["dragenter", "dragover"].forEach((evt) =>
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      })
    );
    ["dragleave", "drop"].forEach((evt) =>
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      })
    );
    dropzone.addEventListener("drop", (e) => {
      if (e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        onFilesChosen(input.files);
      }
    });
    input.addEventListener("change", () => onFilesChosen(input.files));
  }

  wireDropzone(masterDropzone, masterInput, (files) => {
    if (files[0]) masterText.innerHTML = `<strong>${escapeHtml(files[0].name)}</strong>`;
  });

  wireDropzone(remarksDropzone, remarksInput, (files) => {
    if (!files.length) return;
    remarksText.innerHTML =
      files.length === 1
        ? `<strong>${escapeHtml(files[0].name)}</strong>`
        : `<strong>${files.length} files selected</strong>`;

    remarksFileList.innerHTML = "";
    Array.from(files).forEach((f) => {
      const li = document.createElement("li");
      li.textContent = f.name;
      remarksFileList.appendChild(li);
    });
  });

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  // --- Loading text cycling ------------------------------------------------
  let loadingTimer = null;
  const loadingMessages = [
    "Reading the master sheet…",
    "Reading remarks sheets…",
    "Matching by meter number…",
    "Resolving remarks…",
    "Building the updated file…",
  ];
  function startLoadingCycle() {
    const el = document.getElementById("loading-text");
    let i = 0;
    el.textContent = loadingMessages[0];
    loadingTimer = setInterval(() => {
      i = (i + 1) % loadingMessages.length;
      el.textContent = loadingMessages[i];
    }, 1400);
  }
  function stopLoadingCycle() {
    clearInterval(loadingTimer);
  }

  // --- Submit ----------------------------------------------------------------
  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    if (!masterInput.files[0]) {
      showErrorState("Please choose a master sheet.");
      return;
    }
    if (!remarksInput.files.length) {
      showErrorState("Please choose at least one remarks sheet.");
      return;
    }

    const formData = new FormData(uploadForm);
    submitBtn.disabled = true;
    submitLabel.textContent = "Building…";
    showState("loading");
    startLoadingCycle();

    try {
      const res = await fetch("/remarks-updater/process", {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const data = await res.json();
        showErrorState(data.error || "Something went wrong.");
        return;
      }

      const stats = JSON.parse(res.headers.get("X-Stats") || "{}");
      const warnings = JSON.parse(res.headers.get("X-Warnings") || "[]");
      const disposition = res.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename="?([^"]+)"?/);
      const filename = match ? match[1] : "Updated_Master_Sheet.xlsx";

      const blob = await res.blob();
      triggerDownload(blob, filename);
      showSuccessState(filename, stats, warnings);
    } catch (err) {
      showErrorState("Couldn't reach the server. Is it still running?");
    } finally {
      stopLoadingCycle();
      submitBtn.disabled = false;
      submitLabel.textContent = "Build updated sheet";
    }
  });

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function showErrorState(message) {
    document.getElementById("error-text").textContent = message;
    showState("error");
  }

  const STAT_LABELS = {
    matched: "Rows matched to a remark",
    unmatched: "Rows with no remark found",
    deleted: "Rows removed (marked completed)",
    conflicts: "Conflicts flagged in red",
  };

  function showSuccessState(filename, stats, warnings) {
    document.getElementById("success-filename").textContent = filename;

    const statsList = document.getElementById("stats-list");
    statsList.innerHTML = "";
    Object.entries(STAT_LABELS).forEach(([key, label]) => {
      if (!(key in stats)) return;
      const li = document.createElement("li");
      li.innerHTML = `<span>${label}</span><span>${stats[key]}</span>`;
      statsList.appendChild(li);
    });

    const warningsBox = document.getElementById("warnings-box");
    const warningsList = document.getElementById("warnings-list");
    if (warnings.length) {
      warningsList.innerHTML = "";
      warnings.forEach((w) => {
        const li = document.createElement("li");
        li.textContent = w;
        warningsList.appendChild(li);
      });
      warningsBox.classList.remove("hidden");
    } else {
      warningsBox.classList.add("hidden");
    }

    showState("success");
  }

  // --- Reset -----------------------------------------------------------------
  startOverBtn.addEventListener("click", () => {
    uploadForm.reset();
    masterText.innerHTML = `Drop master sheet here, or <span class="link-text">browse</span>`;
    remarksText.innerHTML = `Drop remarks sheets here, or <span class="link-text">browse</span>`;
    remarksFileList.innerHTML = "";
    showState("idle");
  });
})();
