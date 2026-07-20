(function () {
  const uploadForm = document.getElementById("upload-form");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("excel_file");
  const dropzoneText = document.getElementById("dropzone-text");
  const inspectBtn = document.getElementById("inspect-btn");
  const inspectLabel = document.getElementById("inspect-label");

  const buildBtn = document.getElementById("build-btn");
  const buildLabel = document.getElementById("build-label");
  const selectAllBtn = document.getElementById("select-all-btn");
  const selectNoneBtn = document.getElementById("select-none-btn");
  const startOverBtn = document.getElementById("start-over-btn");

  const states = {
    idle: document.getElementById("state-idle"),
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    select: document.getElementById("state-select"),
    success: document.getElementById("state-success"),
  };

  let currentToken = null;

  function showState(name) {
    Object.values(states).forEach((el) => el.classList.add("hidden"));
    states[name].classList.remove("hidden");
  }

  // --- Dropzone interactions -------------------------------------------
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") fileInput.click();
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
    const file = e.dataTransfer.files[0];
    if (file) {
      fileInput.files = e.dataTransfer.files;
      updateFileLabel(file.name);
    }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files[0]) updateFileLabel(fileInput.files[0].name);
  });

  function updateFileLabel(name) {
    dropzoneText.innerHTML = `<strong>${name}</strong>`;
  }

  // --- Loading text cycling ----------------------------------------------
  let loadingTimer = null;

  function startLoadingCycle(messages) {
    const el = document.getElementById("loading-text");
    let i = 0;
    el.textContent = messages[0];
    loadingTimer = setInterval(() => {
      i = (i + 1) % messages.length;
      el.textContent = messages[i];
    }, 1400);
  }
  function stopLoadingCycle() {
    clearInterval(loadingTimer);
  }

  // --- Step 1: upload + inspect -------------------------------------------
  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    if (!fileInput.files[0]) {
      showErrorState("Please choose an Excel file to upload.");
      return;
    }

    const formData = new FormData(uploadForm);
    inspectBtn.disabled = true;
    inspectLabel.textContent = "Reading…";
    showState("loading");
    startLoadingCycle([
      "Reading the workbook…",
      "Filtering rows for your store…",
      "Grouping by sub division…",
    ]);

    try {
      const res = await fetch("/store-filter/inspect", {
        method: "POST",
        body: formData,
      });
      const data = await res.json();

      if (!res.ok) {
        showErrorState(data.error || "Something went wrong.");
        return;
      }

      currentToken = data.token;
      showSelectState(data.store, data.sub_divisions);
    } catch (err) {
      showErrorState("Couldn't reach the server. Is it still running?");
    } finally {
      stopLoadingCycle();
      inspectBtn.disabled = false;
      inspectLabel.textContent = "Find sub divisions";
    }
  });

  function showSelectState(store, subDivisions) {
    document.getElementById("select-store").textContent = store;

    const list = document.getElementById("sub-division-list");
    list.innerHTML = "";
    subDivisions.forEach((sd, i) => {
      const li = document.createElement("li");
      const id = `sub-div-${i}`;
      li.innerHTML = `
        <label for="${id}">
          <input type="checkbox" id="${id}" value="${escapeHtml(sd.name)}" checked />
          <span class="checklist-name">${escapeHtml(sd.name)}</span>
          <span class="checklist-count">${sd.count} row${sd.count === 1 ? "" : "s"}</span>
        </label>`;
      list.appendChild(li);
    });

    showState("select");
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  selectAllBtn.addEventListener("click", () => {
    document.querySelectorAll("#sub-division-list input[type=checkbox]").forEach((cb) => {
      cb.checked = true;
    });
  });
  selectNoneBtn.addEventListener("click", () => {
    document.querySelectorAll("#sub-division-list input[type=checkbox]").forEach((cb) => {
      cb.checked = false;
    });
  });

  // --- Step 2: build + download --------------------------------------------
  buildBtn.addEventListener("click", async () => {
    const selected = Array.from(
      document.querySelectorAll("#sub-division-list input[type=checkbox]:checked")
    ).map((cb) => cb.value);

    if (selected.length === 0) {
      showErrorState("Select at least one sub division first.");
      return;
    }

    buildBtn.disabled = true;
    buildLabel.textContent = "Building…";
    showState("loading");
    startLoadingCycle(["Building the Excel file…"]);

    try {
      const res = await fetch("/store-filter/build", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: currentToken, sub_divisions: selected }),
      });

      if (!res.ok) {
        const data = await res.json();
        showErrorState(data.error || "Something went wrong.");
        return;
      }

      const store = res.headers.get("X-Store") || "Your file";
      const breakdown = JSON.parse(res.headers.get("X-Breakdown") || "{}");
      const disposition = res.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename="?([^"]+)"?/);
      const filename = match ? match[1] : `${store}.xlsx`;

      const blob = await res.blob();
      triggerDownload(blob, filename);
      showSuccessState(store, breakdown, filename);
    } catch (err) {
      showErrorState("Couldn't reach the server. Is it still running?");
    } finally {
      stopLoadingCycle();
      buildBtn.disabled = false;
      buildLabel.textContent = "Download Excel";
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

  function showSuccessState(store, breakdown, filename) {
    document.getElementById("success-store").textContent = store;

    const list = document.getElementById("success-breakdown");
    list.innerHTML = "";
    Object.entries(breakdown).forEach(([sd, count]) => {
      const li = document.createElement("li");
      li.innerHTML = `<span>${escapeHtml(sd)}</span><span>${count} row${count === 1 ? "" : "s"}</span>`;
      list.appendChild(li);
    });

    document.getElementById("success-filename").textContent = filename;
    showState("success");
  }

  // --- Reset -----------------------------------------------------------------
  startOverBtn.addEventListener("click", () => {
    currentToken = null;
    uploadForm.reset();
    dropzoneText.innerHTML = `Drop workbook here, or <span class="link-text">browse</span>`;
    showState("idle");
  });
})();