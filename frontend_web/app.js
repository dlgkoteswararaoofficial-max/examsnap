async function renderReaderFileVisual(file) {
  const name = (file.name || "").toLowerCase();
  const readerMeta = document.getElementById("readerMeta");
  const readerImagePreview = document.getElementById("readerImagePreview");
  const readerOutput = document.getElementById("readerOutput");
  if (!readerOutput || !readerMeta || !readerImagePreview) return false;

  if (name.endsWith(".pdf") && window.pdfjsLib) {
    try {
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
      readerMeta.textContent = `Loading PDF "${file.name}"...`;
      const buf = await file.arrayBuffer();
      const pdf = await window.pdfjsLib.getDocument({ data: buf }).promise;
      readerImagePreview.innerHTML = "";
      readerImagePreview.classList.remove("hidden");
      readerOutput.classList.add("hidden");
      let rendered = 0;
      const batch = 10;
      const btn = document.createElement("button");
      btn.className = "primary-btn";
      btn.style.margin = "12px auto";
      btn.style.display = "none";
      async function loadNext() {
        btn.style.display = "none";
        const end = Math.min(rendered + batch, pdf.numPages);
        for (let p = rendered + 1; p <= end; p++) {
          readerMeta.textContent = `File: ${file.name} | Page ${p}/${pdf.numPages} | Size: ${(file.size/1024).toFixed(1)} KB`;
          const page = await pdf.getPage(p);
          const vp = page.getViewport({ scale: 1.1 });
          const c = document.createElement("canvas");
          c.width = vp.width; c.height = vp.height;
          c.style.cssText = "max-width:100%;height:auto;display:block;margin:0 auto 12px;background:#fff;border-radius:6px;box-shadow:0 2px 6px rgba(0,0,0,0.15);";
          await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
          readerImagePreview.insertBefore(c, btn);
        }
        rendered = end;
        readerMeta.textContent = `File: ${file.name} | Showing ${rendered}/${pdf.numPages} pages | Size: ${(file.size/1024).toFixed(1)} KB`;
        if (rendered < pdf.numPages) {
          btn.textContent = `Load Next ${Math.min(batch, pdf.numPages - rendered)} Pages (${rendered}/${pdf.numPages})`;
          btn.style.display = "block";
        }
      }
      btn.onclick = loadNext;
      readerImagePreview.appendChild(btn);
      await loadNext();
      return true;
    } catch (e) { return false; }
  }

  if ((name.endsWith(".xlsx") || name.endsWith(".xls")) && window.XLSX) {
    try {
      const buf = await file.arrayBuffer();
      const wb = window.XLSX.read(buf, { type: "array" });
      readerImagePreview.innerHTML = "";
      readerImagePreview.classList.remove("hidden");
      readerOutput.classList.add("hidden");
      const wrap = document.createElement("div");
      wrap.style.cssText = "background:#fff;color:#111;padding:10px;border-radius:8px;overflow-x:auto;text-align:left;font-size:12px;";
      wrap.innerHTML = "<style>.xl-tbl table{border-collapse:collapse;width:100%;margin-bottom:14px;}.xl-tbl td,.xl-tbl th{border:1px solid #cbd5e1;padding:5px 8px;white-space:nowrap;}</style>";
      wb.SheetNames.forEach((sn) => {
        const h = document.createElement("div");
        h.textContent = sn;
        h.style.cssText = "font-weight:700;margin:8px 0 4px;color:#1e40af;";
        const tbl = document.createElement("div");
        tbl.className = "xl-tbl";
        tbl.innerHTML = window.XLSX.utils.sheet_to_html(wb.Sheets[sn]);
        wrap.appendChild(h);
        wrap.appendChild(tbl);
      });
      readerImagePreview.appendChild(wrap);
      readerMeta.textContent = `File: ${file.name} | Sheets: ${wb.SheetNames.length} | Size: ${(file.size/1024).toFixed(1)} KB`;
      return true;
    } catch (e) { return false; }
  }

  if (name.endsWith(".docx") && window.mammoth) {
    try {
      const buf = await file.arrayBuffer();
      const res = await window.mammoth.convertToHtml({ arrayBuffer: buf });
      readerImagePreview.innerHTML = "";
      readerImagePreview.classList.remove("hidden");
      readerOutput.classList.add("hidden");
      const docBox = document.createElement("div");
      docBox.style.cssText = "background:#fff;color:#111;padding:16px;border-radius:8px;text-align:left;line-height:1.5;overflow-x:auto;box-shadow:0 2px 6px rgba(0,0,0,0.12);";
      docBox.innerHTML = res.value || "<p>(Empty document)</p>";
      readerImagePreview.appendChild(docBox);
      readerMeta.textContent = `File: ${file.name} | DOCX | Size: ${(file.size/1024).toFixed(1)} KB`;
      return true;
    } catch (e) { return false; }
  }

  return false;
}


const API_BASE = 'https://examsnap-ppv0.onrender.com';
const FILE_ACCESS_PERMISSION_KEY = "examsnap_file_manager_access_granted";

let allSpecs = [];

const statusBadge = document.getElementById("statusBadge");
const globalAlert = document.getElementById("globalAlert");
const examSelect = document.getElementById("examSelect");
const docTypeSelect = document.getElementById("docTypeSelect");
const specInfoBox = document.getElementById("specInfoBox");
const resultCard = document.getElementById("resultCard");
const resultTitle = document.getElementById("resultTitle");
const resultMeta = document.getElementById("resultMeta");
const downloadLink = document.getElementById("downloadLink");
const previewContainer = document.getElementById("previewContainer");

function showAlert(msg) {
  globalAlert.textContent = msg;
  globalAlert.classList.remove("hidden");
}

function clearAlert() {
  globalAlert.textContent = "";
  globalAlert.classList.add("hidden");
}

function setOnlineState(isOnline) {
  if (isOnline) {
    statusBadge.textContent = "Online";
    statusBadge.className = "status-badge online";
    clearAlert();
  } else {
    statusBadge.textContent = "Connecting...";
    statusBadge.className = "status-badge online";
    if (!window._retryTimer) { window._retryTimer = setTimeout(() => { window._retryTimer = null; loadSpecs(); }, 3000); }
  }
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (typeof resultCard !== "undefined" && resultCard) resultCard.classList.add("hidden");
  });
});

async function loadSpecs() {
  try {
    const res = await fetch(`${API_BASE}/specs`);
    if (!res.ok) throw new Error("Failed to load specs");

    allSpecs = await res.json();
    setOnlineState(true);
    checkAppUpdate();
    populateExamDropdown();
  } catch (err) {
    setOnlineState(false);
  }
}

function populateExamDropdown() {
  const exams = [...new Set(allSpecs.map((s) => s.exam_name))];
  examSelect.innerHTML = "";

  exams.forEach((ex) => {
    const opt = document.createElement("option");
    opt.value = ex;
    opt.textContent = ex;
    examSelect.appendChild(opt);
  });

  populateDocTypes();
}

function populateDocTypes() {
  const selectedExam = examSelect.value;
  const docs = allSpecs.filter((s) => s.exam_name === selectedExam);
  docTypeSelect.innerHTML = "";

  docs.forEach((d) => {
    const opt = document.createElement("option");
    opt.value = d.doc_type;
    opt.textContent = d.doc_type;
    docTypeSelect.appendChild(opt);
  });

  updateSpecInfo();
}

function updateSpecInfo() {
  const ex = examSelect.value;
  const dt = docTypeSelect.value;
  const spec = allSpecs.find((s) => s.exam_name === ex && s.doc_type === dt);

  if (!spec) {
    specInfoBox.textContent = "No spec selected";
    return;
  }

  specInfoBox.textContent = `Target: ${spec.width} × ${spec.height} px | Size: ${spec.min_kb} – ${spec.max_kb} KB | Format: ${spec.output_format}`;
}

examSelect.addEventListener("change", populateDocTypes);
docTypeSelect.addEventListener("change", updateSpecInfo);

document.getElementById("quickFile").addEventListener("change", (e) => {
  const f = e.target.files[0];
  document.getElementById("quickFileName").textContent = f
    ? f.name
    : "JPG, PNG, WEBP supported";
});

document.getElementById("customFile").addEventListener("change", (e) => {
  const f = e.target.files[0];
  document.getElementById("customFileName").textContent = f
    ? f.name
    : "Select image file";
});

document.getElementById("pdfToolFiles").addEventListener("change", (e) => {
  const files = [...e.target.files];
  document.getElementById("pdfToolFileName").textContent = files.length
    ? files.map((f) => f.name).join(", ")
    : "Select image or PDF file(s)";
});

async function saveBlobOnAndroid(blob, filename) {
  const cap = window.Capacitor;
  const Downloads = cap?.registerPlugin
    ? cap.registerPlugin("ExamSnapDownloads")
    : cap?.Plugins?.ExamSnapDownloads;
  if (!Downloads) return false;

  const base64Data = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });

  const saved = await Downloads.save({
    filename,
    data: base64Data,
    mimeType: blob.type || "application/octet-stream",
  });

  return saved;
}

function showBlobResult(blob, filename, metaText) {
  const url = URL.createObjectURL(blob);
  resultCard.classList.remove("hidden");
  resultTitle.textContent = filename;
  resultMeta.textContent = metaText;
  downloadLink.href = url;
  downloadLink.download = filename;

  downloadLink.onclick = async (e) => {
    const isNative = Boolean(window.Capacitor?.isNativePlatform?.());
    if (!isNative) return;
    e.preventDefault();
    try {
      const saved = await saveBlobOnAndroid(blob, filename);
      if (!saved) {
        window.open(url, "_blank");
      } else {
        alert(`Saved to Downloads/ExamSnap/${filename}`);
      }
    } catch (err) {
      alert(`Download failed: ${err.message || err}`);
    }
  };

  previewContainer.innerHTML = "";

  if (blob.type.startsWith("image/")) {
    const img = document.createElement("img");
    img.src = url;
    previewContainer.appendChild(img);
  } else {
    previewContainer.innerHTML = `<p class="hint-text">File ready (${(blob.size / 1024).toFixed(1)} KB). Tap Download to save/share.</p>`;
  }
}

document.getElementById("quickProcessBtn").addEventListener("click", async () => {
  const file = document.getElementById("quickFile").files[0];
  if (!file) return alert("Please select a photo or signature file first.");

  const ex = examSelect.value;
  const dt = docTypeSelect.value;
  const spec = allSpecs.find((s) => s.exam_name === ex && s.doc_type === dt);
  const fmt = spec ? spec.output_format : "JPEG";

  const fd = new FormData();
  fd.append("exam_name", ex);
  fd.append("doc_type", dt);
  fd.append("output_format", fmt);
  fd.append("candidate_name", document.getElementById("candidateName").value);
  fd.append("stamp_date", document.getElementById("stampDate").value);
  fd.append("file", file);

  try {
    const res = await fetch(`${API_BASE}/process-image`, { method: "POST", body: fd });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Processing failed");
    }

    const blob = await res.blob();
    const dims = res.headers.get("X-Target-Dimensions") || "";
    const kb = res.headers.get("X-Final-KB") || Math.round(blob.size / 1024);
    const outFmt = res.headers.get("X-Output-Format") || fmt;
    const ext = outFmt === "PDF" ? "pdf" : "jpg";

    showBlobResult(
      blob,
      `${ex}_${dt}_ready.${ext}`,
      `Dimensions: ${dims} | Final Size: ~${kb} KB | Format: ${outFmt}`
    );
  } catch (err) {
    alert(err.message);
  }
});

document.getElementById("autoLookupBtn").addEventListener("click", async () => {
  const examName = document.getElementById("customExamName").value.trim();
  const docType = document.getElementById("customDocType").value.trim() || "Signature";

  if (!examName) {
    return alert("Enter an exam name, for example: RRB NTPC or SSC CGL.");
  }

  const fd = new FormData();
  fd.append("exam_name", examName);
  fd.append("doc_type", docType);
  fd.append("force_refresh", "true");

  try {
    const res = await fetch(`${API_BASE}/specs/lookup`, {
      method: "POST",
      body: fd,
    });

    const data = await res.json();
    document.getElementById("customWidth").value = data.width;
    document.getElementById("customHeight").value = data.height;
    document.getElementById("customMinKb").value = data.min_kb;
    document.getElementById("customMaxKb").value = data.max_kb;
    document.getElementById("customFormat").value = data.output_format || "JPEG";

    await loadSpecs();
    alert(
      `Spec loaded (${data.source}): ${data.width}x${data.height} px, ${data.min_kb}-${data.max_kb} KB`
    );
  } catch (err) {
    alert("Could not fetch the specification automatically.");
  }
});

document.getElementById("saveSpecBtn").addEventListener("click", async () => {
  const payload = {
    exam_name: document.getElementById("customExamName").value.trim(),
    doc_type: document.getElementById("customDocType").value.trim() || "Signature",
    width: Number(document.getElementById("customWidth").value),
    height: Number(document.getElementById("customHeight").value),
    min_kb: Number(document.getElementById("customMinKb").value),
    max_kb: Number(document.getElementById("customMaxKb").value),
    output_format: document.getElementById("customFormat").value,
  };

  if (!payload.exam_name) return alert("Enter an exam name.");

  const res = await fetch(`${API_BASE}/specs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (res.ok) {
    await loadSpecs();
    alert("Preset saved!");
  } else {
    alert("Failed to save preset.");
  }
});

document.getElementById("customProcessBtn").addEventListener("click", async () => {
  const file = document.getElementById("customFile").files[0];
  if (!file) return alert("Please choose an image.");

  const examName = document.getElementById("customExamName").value.trim() || "Custom Exam";
  const docType = document.getElementById("customDocType").value.trim() || "Document";
  const fmt = document.getElementById("customFormat").value;

  const fd = new FormData();
  fd.append("exam_name", examName);
  fd.append("doc_type", docType);
  fd.append("output_format", fmt);
  fd.append("custom_width", document.getElementById("customWidth").value);
  fd.append("custom_height", document.getElementById("customHeight").value);
  fd.append("custom_min_kb", document.getElementById("customMinKb").value);
  fd.append("custom_max_kb", document.getElementById("customMaxKb").value);
  fd.append("file", file);

  const res = await fetch(`${API_BASE}/process-image`, { method: "POST", body: fd });
  if (!res.ok) return alert("Custom processing failed.");

  const blob = await res.blob();
  const ext = fmt === "PDF" ? "pdf" : "jpg";

  showBlobResult(
    blob,
    `custom_resized.${ext}`,
    `Size: ~${Math.round(blob.size / 1024)} KB | Format: ${fmt}`
  );
});

const pdfToolSelect = document.getElementById("pdfToolSelect");

pdfToolSelect.addEventListener("change", () => {
  document
    .getElementById("scanModeRow")
    .classList.toggle("hidden", pdfToolSelect.value !== "scan-to-pdf");

  document
    .getElementById("pdfPageRow")
    .classList.toggle("hidden", pdfToolSelect.value !== "pdf-to-image");
});

document.getElementById("pdfRunBtn").addEventListener("click", async () => {
  const files = [...document.getElementById("pdfToolFiles").files];
  if (!files.length) return alert("Please select file(s).");

  const tool = pdfToolSelect.value;
  const fd = new FormData();
  let outName = "examsnap_output.pdf";

  if (
    tool === "image-to-pdf" ||
    tool === "pdf-to-image" ||
    tool === "pdf-to-doc" ||
    tool === "pdf-to-excel"
  ) {
    fd.append("file", files[0]);

    if (tool === "pdf-to-image") {
      fd.append("page", document.getElementById("pdfPageNum").value || "1");
      outName = "page_1.jpg";
    } else if (tool === "pdf-to-doc") {
      outName = "converted.docx";
    } else if (tool === "pdf-to-excel") {
      outName = "converted.xlsx";
    }
  } else {
    files.forEach((f) => fd.append("files", f));

    if (tool === "scan-to-pdf") {
      fd.append("mode", document.getElementById("scanMode").value);
      outName = "scanned_document.pdf";
    } else {
      outName = "examsnap_merged.pdf";
    }
  }

  const res = await fetch(`${API_BASE}/${tool}`, { method: "POST", body: fd });
  if (!res.ok) return alert("PDF tool failed. Check the selected file type.");

  const blob = await res.blob();
  showBlobResult(blob, outName, `File size: ${(blob.size / 1024).toFixed(1)} KB`);
});

const cameraScanFile = document.getElementById("cameraScanFile");
const openCameraBtn = document.getElementById("openCameraBtn");
const cameraScanFileName = document.getElementById("cameraScanFileName");

openCameraBtn.addEventListener("click", () => {
  cameraScanFile.value = "";
  cameraScanFile.click();
});

cameraScanFile.addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  await scanCameraImageToPdf(file);
});

async function scanCameraImageToPdf(file) {
  openCameraBtn.disabled = true;
  cameraScanFileName.textContent = `Scanning ${file.name} and converting it to PDF...`;

  const formData = new FormData();
  formData.append("mode", "document");
  formData.append("files", file);

  try {
    const response = await fetch(`${API_BASE}/scan-to-pdf`, {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || "Camera scan to PDF failed.");
    }

    const pdfBlob = await response.blob();
    const pdfFileName = `ExamSnap_Camera_Scan_${Date.now()}.pdf`;

    cameraScanFileName.textContent = `PDF is ready: ${pdfFileName}. Click Download below.`;

    showBlobResult(
      pdfBlob,
      pdfFileName,
      `Camera scan converted to PDF | File size: ${(pdfBlob.size / 1024).toFixed(1)} KB`
    );

    resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    cameraScanFileName.textContent = "Camera scan failed.";
    alert(error.message);
  } finally {
    openCameraBtn.disabled = false;
  }
}

const readerFileInput = document.getElementById("readerFile");
const openFileManagerBtn = document.getElementById("openFileManagerBtn");
const fileAccessConfirm = document.getElementById("fileAccessConfirm");
const readerFileName = document.getElementById("readerFileName");
const readerMeta = document.getElementById("readerMeta");
const readerImagePreview = document.getElementById("readerImagePreview");
const readerOutput = document.getElementById("readerOutput");

function initializeFileManagerPermission() {
  fileAccessConfirm.checked =
    localStorage.getItem(FILE_ACCESS_PERMISSION_KEY) === "true";
}

fileAccessConfirm.addEventListener("change", () => {
  if (fileAccessConfirm.checked) {
    localStorage.setItem(FILE_ACCESS_PERMISSION_KEY, "true");
  } else {
    localStorage.removeItem(FILE_ACCESS_PERMISSION_KEY);
  }
});

function ensureFileManagerPermission() {
  const isAllowed =
    fileAccessConfirm.checked ||
    localStorage.getItem(FILE_ACCESS_PERMISSION_KEY) === "true";

  if (isAllowed) {
    fileAccessConfirm.checked = true;
    localStorage.setItem(FILE_ACCESS_PERMISSION_KEY, "true");
    return true;
  }

  const ok = confirm(
    "Allow File Manager access? Your approval will be remembered in this browser."
  );

  if (!ok) {
    alert("File Manager access was not allowed.");
    return false;
  }

  fileAccessConfirm.checked = true;
  localStorage.setItem(FILE_ACCESS_PERMISSION_KEY, "true");
  return true;
}

openFileManagerBtn.addEventListener("click", () => {
  if (!ensureFileManagerPermission()) return;
  readerFileInput.value = "";
  readerFileInput.click();
});

async function displayAnySelectedDocument(file) {
  if (!file) return;
  if (!ensureFileManagerPermission()) return;

  readerFileName.textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB) — Reading and displaying...`;
  readerMeta.classList.remove("hidden");
  readerOutput.classList.remove("hidden");
  readerMeta.textContent = `Loading "${file.name}"...`;
  readerOutput.textContent = "Reading document content...";
  readerImagePreview.innerHTML = "";
  readerImagePreview.classList.add("hidden");
  if (await renderReaderFileVisual(file)) return;

  if (file.type && file.type.startsWith("image/")) {
    const imgUrl = URL.createObjectURL(file);
    const imgEl = document.createElement("img");
    imgEl.src = imgUrl;
    readerImagePreview.appendChild(imgEl);
    readerImagePreview.classList.remove("hidden");
  }

  const lower = file.name.toLowerCase();

  const isPlainText =
    (file.type &&
      (file.type.startsWith("text/") ||
        file.type.includes("json") ||
        file.type.includes("xml"))) ||
    /\.(txt|md|csv|json|xml|html|htm|css|js|py|java|c|cpp|log|ini|cfg|yaml|yml|sql|tsv)$/i.test(lower);

  if (isPlainText) {
    const rawText = await file.text();
    readerMeta.textContent = `File: ${file.name} | Type: TEXT/DOCUMENT | Size: ${(file.size / 1024).toFixed(1)} KB`;
    readerOutput.textContent = rawText || "(Empty text file)";
    return;
  }

  const fd = new FormData();
  fd.append("file", file);

  try {
    const res = await fetch(`${API_BASE}/read-document`, {
      method: "POST",
      body: fd,
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      throw new Error(data.detail || "Could not parse the document on the server.");
    }

    const pageInfo = data.page_count ? ` | Pages: ${data.page_count}` : "";
    const dimInfo = data.dimensions ? ` | Dimensions: ${data.dimensions}` : "";

    readerMeta.textContent =
      `File: ${data.filename || file.name} | Type: ${data.type || "FILE"}` +
      `${pageInfo}${dimInfo} | Size: ${(file.size / 1024).toFixed(1)} KB`;

    readerOutput.textContent = data.full_text || "(No text found in file)";
  } catch (err) {
    readerMeta.textContent = `File: ${file.name} | Size: ${(file.size / 1024).toFixed(1)} KB`;
    readerOutput.textContent =
      `This file could not be read by the Document Reader.\n\n` +
      `File: ${file.name}\n` +
      `Type: ${file.type || "Unknown / Binary File"}\n` +
      `Size: ${(file.size / 1024).toFixed(1)} KB\n\n` +
      `Raw binary data is intentionally hidden, so unreadable symbols do not appear. ` +
      `Try a supported file: PDF, DOCX, XLSX, PPTX, TXT, CSV, code file, or image.`;
  }
}

readerFileInput.addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (f) displayAnySelectedDocument(f);
});

document.getElementById("readDocBtn").addEventListener("click", () => {
  const f = readerFileInput.files[0];

  if (!f) {
    if (!ensureFileManagerPermission()) return;
    readerFileInput.click();
    return;
  }

  displayAnySelectedDocument(f);
});

document.getElementById("copyTextBtn").addEventListener("click", () => {
  const txt = readerOutput.textContent;
  if (!txt) return;

  navigator.clipboard.writeText(txt);
  alert("Content copied!");
});

initializeFileManagerPermission();
loadSpecs();


async function checkAppUpdate() {
  try {
    const plugin = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.ExamSnapDownloads;
    const btn = document.getElementById("updateAppBtn");
    if (!plugin || !plugin.getAppVersion || !btn) return;
    const cur = await plugin.getAppVersion();
    const res = await fetch(API_BASE + "/app-version");
    if (!res.ok) return;
    const remote = await res.json();
    if (Number(remote.versionCode) > Number(cur.versionCode)) {
      btn.textContent = "Update v" + (remote.versionName || remote.versionCode);
      btn.classList.remove("hidden");
      btn.onclick = async () => {
        btn.disabled = true;
        btn.textContent = "Downloading...";
        try {
          const url = (remote.apkUrl || "/latest-apk").startsWith("http") ? remote.apkUrl : (API_BASE + (remote.apkUrl || "/latest-apk"));
          await plugin.installApk({ url });
          btn.textContent = "Installing...";
        } catch (err) {
          btn.disabled = false;
          btn.textContent = "Update v" + (remote.versionName || remote.versionCode);
          if (String(err && err.message || err).includes("PERMISSION_REQUIRED")) {
            alert("Settings lo 'Install unknown apps' Allow chesi malli Update nokkandi.");
          } else {
            alert("Update failed: " + (err && err.message ? err.message : err));
          }
        }
      };
    }
  } catch (e) {}
}
