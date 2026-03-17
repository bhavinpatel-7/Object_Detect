const API = "http://localhost:5000";

const dropZone = document.getElementById("drop-zone");
const fileInput = document.getElementById("file-input");
const previewArea = document.getElementById("preview-area");
const previewCanvas = document.getElementById("preview-canvas");
const imageMeta = document.getElementById("image-meta");
const clearBtn = document.getElementById("clear-btn");
const detectBtn = document.getElementById("detect-btn");
const btnLabel = document.getElementById("btn-label");
const btnSpinner = document.getElementById("btn-spinner");
const resultsSection = document.getElementById("results-section");
const resultCanvas = document.getElementById("result-canvas");
const noResults = document.getElementById("no-results");
const predCards = document.getElementById("pred-cards");
const statCount = document.getElementById("stat-count");
const statTime = document.getElementById("stat-time");
const statusEl = document.getElementById("status");
const toast = document.getElementById("toast");

let currentImage = null;
let currentFile = null;

// Health
fetch(`${API}/health`, { signal: AbortSignal.timeout(4000) })
  .then((r) => r.json())
  .then((d) => {
    statusEl.textContent = d.status === "ok" ? "Backend ready" : "Backend error";
    statusEl.className = "status " + (d.status === "ok" ? "ok" : "err");
  })
  .catch(() => {
    statusEl.textContent = "Backend offline";
    statusEl.className = "status err";
  });

// Upload
dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("dragover", (e) => { e.preventDefault(); dropZone.classList.add("drag-over"); });
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  const file = e.dataTransfer.files[0];
  if (file && file.type.startsWith("image/")) loadFile(file);
  else showToast("Please drop an image.", "error");
});
fileInput.addEventListener("change", () => { if (fileInput.files[0]) loadFile(fileInput.files[0]); });

function loadFile(file) {
  currentFile = file;
  const img = new Image();
  img.onload = () => {
    currentImage = img;
    drawPreview(previewCanvas, img);
    imageMeta.textContent = `${file.name} · ${img.width}×${img.height} px`;
    previewArea.classList.remove("hidden");
    resultsSection.classList.add("hidden");
  };
  img.src = URL.createObjectURL(file);
}

function drawPreview(canvas, img) {
  const max = 640;
  let w = img.width, h = img.height;
  if (w > max || h > max) {
    if (w > h) { h = (h / w) * max; w = max; } else { w = (w / h) * max; h = max; }
  }
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, w, h);
}

clearBtn.addEventListener("click", () => {
  previewArea.classList.add("hidden");
  resultsSection.classList.add("hidden");
  fileInput.value = "";
  currentImage = null;
  currentFile = null;
});

// Detect
detectBtn.addEventListener("click", async () => {
  if (!currentFile) return;
  detectBtn.disabled = true;
  btnLabel.classList.add("hidden");
  btnSpinner.classList.remove("hidden");
  try {
    const form = new FormData();
    form.append("image", currentFile);
    const res = await fetch(`${API}/detect`, { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Error ${res.status}`);
    }
    renderResults(data);
    showToast(`Found ${data.count} object(s) in ${data.time_ms}ms`, "success");
  } catch (e) {
    showToast(e.message, "error");
  } finally {
    detectBtn.disabled = false;
    btnLabel.classList.remove("hidden");
    btnSpinner.classList.add("hidden");
  }
});

function renderResults(data) {
  const { predictions, count, time_ms, image_width, image_height } = data;
  const imgW = image_width || currentImage?.width || 1;
  const imgH = image_height || currentImage?.height || 1;
  // Always use cm: default real size 100×100 cm if not set
  const refW = parseFloat(document.getElementById("ref-width-cm")?.value) || 100;
  const refH = parseFloat(document.getElementById("ref-height-cm")?.value) || 100;
  const scaleW = refW / imgW;
  const scaleH = refH / imgH;
  const cmScale = { scaleW, scaleH };

  statCount.textContent = count;
  statTime.textContent = time_ms;
  drawPreview(resultCanvas, currentImage);
  drawBoxes(resultCanvas, predictions, imgW, imgH);
  noResults.classList.toggle("hidden", count > 0);

  predCards.innerHTML = "";
  predictions.forEach((p) => {
    const wCm = (p.width * scaleW).toFixed(2);
    const hCm = (p.height * scaleH).toFixed(2);
    const card = document.createElement("div");
    card.className = "pred-card";
    card.innerHTML = `
      <div class="class-name">${escapeHtml(p.class)}</div>
      <div class="row"><span>Confidence</span><span>${(p.confidence * 100).toFixed(1)}%</span></div>
      <div class="row"><span>Center</span><span>${Math.round(p.x)}, ${Math.round(p.y)}</span></div>
      <div class="row"><span>Width × Height</span><span>${wCm} × ${hCm} cm</span></div>
    `;
    predCards.appendChild(card);
  });
  resultsSection.classList.remove("hidden");
  resultsSection.scrollIntoView({ behavior: "smooth" });
}

// Distinct colors per class: camera, speaker, fire alarm (like your reference)
function colorForClass(className) {
  const c = (className || "").toLowerCase();
  if (c.includes("fire") || c.includes("alarm")) return "#c026d3";   // purple – fire alarm
  if (c.includes("speaker")) return "#ec4899";                     // pink – speaker
  if (c.includes("camera") || c.includes("front") || c.includes("rear")) return "#ef4444"; // red – camera
  if (c.includes("display") || c.includes("info")) return "#3b82f6"; // blue – info display
  return "#f59e0b"; // fallback
}

function drawBoxes(canvas, predictions, origW, origH) {
  if (!predictions.length) return;
  const ctx = canvas.getContext("2d");
  const scaleX = canvas.width / (origW || canvas.width);
  const scaleY = canvas.height / (origH || canvas.height);
  const MIN_BOX = 28; // minimum box size in px so small detections stay visible
  predictions.forEach((p) => {
    const color = colorForClass(p.class);
    let bw = p.width * scaleX, bh = p.height * scaleY;
    if (bw < MIN_BOX || bh < MIN_BOX) {
      const r = Math.max(MIN_BOX / bw, MIN_BOX / bh, 1);
      bw *= r;
      bh *= r;
    }
    const cx = p.x * scaleX, cy = p.y * scaleY;
    const x = cx - bw / 2, y = cy - bh / 2;
    ctx.strokeStyle = color;
    ctx.lineWidth = 6;
    ctx.strokeRect(x, y, bw, bh);
    ctx.fillStyle = color + "22";
    ctx.fillRect(x, y, bw, bh);
  });
}

function escapeHtml(s) {
  const div = document.createElement("div");
  div.textContent = s;
  return div.innerHTML;
}

function showToast(msg, type = "") {
  toast.textContent = msg;
  toast.className = "toast " + type;
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 4000);
}
