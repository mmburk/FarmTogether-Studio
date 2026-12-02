const COLORS = {
  tree: "#22c55e",
  flower: "#ec4899",
  pond: "#0ea5e9",
  animal: "#f59e0b",
  crop: "#84cc16",
  farmhand: "#a855f7",
  house: "#f8fafc",
  building: "#cbd5e1",
  road: "#64748b",
  other: "#94a3b8",
};

const MAP_W = 280;
const MAP_H = 140;

let farmData = null;
let catalogItems = [];
let tileMap = new Map();
let mode = "legit"; // "legit" | "sandbox"
let moveFhMode = false;
let selectedFh = null;

// Catalog & Brush state
let activeCatFilter = "all";
let selectedCatalogItem = null; // { id, name, category, level, count, icon } or { id: "__eraser__", ... }
let highlightItemId = null;
let brushSize = 1;
let hoverTile = null;

// Viewport state
const canvas = document.getElementById("farmCanvas");
const ctx = canvas.getContext("2d");
let scale = 3.8;
let offsetX = 24;
let offsetY = 30;
let isPanning = false;
let panStartX = 0;
let panStartY = 0;

function showToast(msg, isError = false) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = "toast show" + (isError ? " error" : "");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.className = "toast"), 4000);
}

function resizeCanvas() {
  canvas.width = canvas.parentElement.clientWidth;
  canvas.height = canvas.parentElement.clientHeight;
  render();
}
window.addEventListener("resize", resizeCanvas);

async function loadFarm() {
  try {
    const res = await fetch("/api/farm");
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Yükleme hatası");
    farmData = data;
    tileMap = new Map();
    for (const t of data.tiles) {
      tileMap.set(`${t[0]},${t[1]}`, t);
    }
    updateUI();
    render();
  } catch (e) {
    showToast(e.message, true);
  }
}

async function loadCatalog() {
  try {
    const res = await fetch("/api/catalog");
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Katalog yüklenemedi");
    catalogItems = data.items || [];
    renderCatalog();
    if (selectedCatalogItem && selectedCatalogItem.id !== "__eraser__") {
      const updated = catalogItems.find((x) => x.id === selectedCatalogItem.id);
      if (updated) selectCatalogItem(updated);
    }
  } catch (e) {
    showToast(e.message, true);
  }
}

function updateUI() {
  const d = farmData;
  document.getElementById("savePathLabel").textContent = `Lv.${d.level} | ${d.savePath}`;

  const lock = document.getElementById("gameLockBadge");
  if (d.gameRunning) {
    lock.textContent = "● Oyun Açık (Yazma Kilitli)";
    lock.className = "badge locked";
  } else {
    lock.textContent = "● Oyun Kapalı (Güvenli)";
    lock.className = "badge ok";
  }

  const m = d.money;
  document.getElementById("moneyStats").innerHTML = `
    <div class="stat"><span>Altın</span><strong>${(m.Coins || 0).toLocaleString("tr-TR")}</strong></div>
    <div class="stat"><span>Elmas</span><strong>${(m.Bills || 0).toLocaleString("tr-TR")}</strong></div>
    <div class="stat"><span>Madalya</span><strong>${(m.Medals || 0).toLocaleString("tr-TR")}</strong></div>
    <div class="stat"><span>Bilet</span><strong>${(m.Tickets || 0).toLocaleString("tr-TR")}</strong></div>
  `;

  const c = d.counts || {};
  document.getElementById("mapSummaryStats").innerHTML = `
    <span class="res-pill">🌳 Ağaç: <b>${(c.tree || 0).toLocaleString("tr-TR")}</b></span>
    <span class="res-pill">🌸 Çiçek: <b>${(c.flower || 0).toLocaleString("tr-TR")}</b></span>
    <span class="res-pill">🐟 Balık: <b>${(c.pond || 0).toLocaleString("tr-TR")}</b></span>
    <span class="res-pill">🐄 Hayvan: <b>${(c.animal || 0).toLocaleString("tr-TR")}</b></span>
    <span class="res-pill">🌾 Ekin: <b>${(c.crop || 0).toLocaleString("tr-TR")}</b></span>
    <span class="res-pill">🛣️ Yol: <b>${(c.road || 0).toLocaleString("tr-TR")}</b></span>
  `;

  document.getElementById("sbCoins").value = m.Coins || 0;
  document.getElementById("sbBills").value = m.Bills || 0;
  document.getElementById("sbMedals").value = m.Medals || 0;
  document.getElementById("sbTickets").value = m.Tickets || 0;

  const r = d.resources;
  document.getElementById("resourceStats").innerHTML = `
    <span class="res-pill">🍯 Bal: <b>${r.honey}</b></span>
    <span class="res-pill">🍎 Meyve: <b>${r.fruit}</b></span>
    <span class="res-pill">🫙 Reçel: <b>${r.jam}</b></span>
    <span class="res-pill">🐟 Balık: <b>${r.fish}</b></span>
    <span class="res-pill">🌸 Çiçek: <b>${r.flowers}</b></span>
  `;

  document.getElementById("fhCount").textContent = d.farmhands.length;
  const fhList = document.getElementById("fhList");
  fhList.innerHTML = d.farmhands
    .map(
      (fh) => `
      <div class="fh-item" onclick="focusTile(${fh.x}, ${fh.y})">
        <div>
          <b>#${fh.building_id}</b> (${fh.x},${fh.y})
          <div style="color:#94a3b8;font-size:10px">${fh.top.map((x) => x[0].replace(/^(Tree|Flower|Animal|Pond)/, "")).slice(0, 2).join(", ")}</div>
        </div>
        <span style="color:${fh.empty > 30 ? "#f59e0b" : "#22c55e"};font-weight:700">${fh.covered}/168</span>
      </div>`
    )
    .join("");

  const bakList = document.getElementById("backupList");
  bakList.innerHTML =
    d.backups.length === 0
      ? '<span class="hint">Henüz yedek alınmadı.</span>'
      : d.backups
          .map(
            (b) => `
        <div class="bak-item">
          <div>
            <b>${b.mtime}</b>
            <div style="color:#94a3b8;font-size:10px">${b.name}</div>
          </div>
          <button class="btn secondary" onclick="restoreBackup('${b.name}')">Geri Al</button>
        </div>`
          )
          .join("");
}

function renderCatalog() {
  const q = document.getElementById("catalogSearch").value.trim().toLowerCase();
  const filtered = catalogItems.filter((it) => {
    if (activeCatFilter !== "all" && it.category !== activeCatFilter) return false;
    if (q && !it.name.toLowerCase().includes(q) && !it.id.toLowerCase().includes(q)) return false;
    return true;
  });

  const grid = document.getElementById("catalogGrid");
  grid.innerHTML = filtered
    .slice(0, 150)
    .map(
      (it) => `
      <div class="cat-card ${selectedCatalogItem && selectedCatalogItem.id === it.id ? "selected" : ""}" onclick="selectCatalogById('${it.id}')">
        ${it.count > 0 ? `<span class="ccnt">×${it.count}</span>` : ""}
        <span class="clvl">Lv.${it.level}</span>
        <img src="${it.icon}" loading="lazy" alt="${it.name}" />
        <div class="cname">${it.name}</div>
      </div>`
    )
    .join("");
}

function selectCatalogById(id) {
  const item = catalogItems.find((x) => x.id === id);
  if (item) selectCatalogItem(item);
}

function selectCatalogItem(item) {
  selectedCatalogItem = item;
  moveFhMode = false;
  selectedFh = null;
  document.getElementById("btnMoveFhMode").textContent = "🧑‍🌾 İşçi Taşıma Aracı (Kapalı)";
  document.getElementById("btnMoveFhMode").classList.remove("active-tool");

  const panel = document.getElementById("selectedItemPanel");
  panel.style.display = "flex";
  document.getElementById("selIcon").src = item.icon || "";
  document.getElementById("selName").textContent = item.name;
  document.getElementById("selId").textContent = item.id;
  document.getElementById("selCountBadge").textContent =
    item.id === "__eraser__" ? "" : `Haritada: ${(item.count || 0).toLocaleString("tr-TR")} adet`;
  document.getElementById("selLevelInput").value = item.level || 1;
  document.getElementById("selLevelInput").disabled = item.id === "__eraser__";
  document.getElementById("btnSaveLevel").disabled = item.id === "__eraser__";

  highlightItemId = item.id === "__eraser__" ? null : item.id;
  loadWikiInfo(item.id);
  updateSelectedModeVisibility();
  renderCatalog();
  render();
}

async function loadWikiInfo(itemId) {
  const grid = document.getElementById("wikiInfoGrid");
  if (!itemId || itemId === "__eraser__") {
    grid.innerHTML = "";
    return;
  }
  grid.innerHTML = '<span class="hint">Wiki bilgisi yükleniyor...</span>';
  try {
    const res = await fetch(`/api/wiki-info?id=${encodeURIComponent(itemId)}`);
    const data = await res.json();
    const entries = Object.entries(data.fields || {});
    if (entries.length === 0) {
      grid.innerHTML = '<span class="hint">Wiki detay bilgisi bulunamadı.</span>';
      return;
    }
    grid.innerHTML = entries
      .map(([k, v]) => `<div class="wiki-info-pill"><span>${k}</span><strong>${v}</strong></div>`)
      .join("");
  } catch {
    grid.innerHTML = "";
  }
}

function updateSelectedModeVisibility() {
  const isSandbox = mode === "sandbox";
  document.getElementById("selSandboxControls").style.display = isSandbox ? "block" : "none";
  document.getElementById("selLegitNotice").style.display = isSandbox ? "none" : "block";
}

function worldToScreen(gx, gy) {
  return [offsetX + gx * scale, offsetY + (MAP_H - 1 - gy) * scale];
}

function screenToWorld(sx, sy) {
  const gx = Math.floor((sx - offsetX) / scale);
  const gy = MAP_H - 1 - Math.floor((sy - offsetY) / scale);
  return [gx, gy];
}

function focusTile(gx, gy) {
  scale = Math.max(scale, 8);
  offsetX = canvas.width / 2 - gx * scale;
  offsetY = canvas.height / 2 - (MAP_H - 1 - gy) * scale;
  render();
}

function getBrushTiles(cx, cy) {
  const half = Math.floor(brushSize / 2);
  const out = [];
  for (let dx = -half; dx <= half; dx++) {
    for (let dy = -half; dy <= half; dy++) {
      const x = cx + dx;
      const y = cy + dy;
      if (x >= 0 && x < MAP_W && y >= 0 && y < MAP_H) out.push([x, y]);
    }
  }
  return out;
}

function render() {
  if (!farmData) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // 1. Chunks
  const showChunks = document.getElementById("chkChunks").checked;
  for (const ch of farmData.chunks) {
    const [sx, sy] = worldToScreen(ch.cx * 40, ch.cy * 20 + 19);
    const w = 40 * scale;
    const h = 20 * scale;
    ctx.fillStyle = ch.unlocked ? "#131c2e" : "#0a0e18";
    ctx.fillRect(sx, sy, w, h);
    if (showChunks) {
      ctx.strokeStyle = ch.unlocked ? "rgba(148,163,184,0.18)" : "rgba(51,65,85,0.15)";
      ctx.lineWidth = 1;
      ctx.strokeRect(sx, sy, w, h);
    }
  }

  // 2. Tiles
  const pad = scale > 6 ? 0.5 : 0;
  for (const t of farmData.tiles) {
    const [gx, gy, cat, iid] = t;
    const [sx, sy] = worldToScreen(gx, gy);
    if (sx + scale < 0 || sy + scale < 0 || sx > canvas.width || sy > canvas.height) continue;
    const isHighlighted = highlightItemId && iid === highlightItemId;
    ctx.fillStyle = isHighlighted ? "#fde047" : (COLORS[cat] || COLORS.other);
    ctx.fillRect(sx + pad, sy + pad, Math.max(1, scale - pad * 2), Math.max(1, scale - pad * 2));
  }

  // 3. Farmhand overlays
  if (document.getElementById("chkFarmhands").checked) {
    for (const fh of farmData.farmhands) {
      const [sx, sy] = worldToScreen(fh.x - 6, fh.y + 6);
      const sz = 13 * scale;
      const isSel = selectedFh && selectedFh.building_id === fh.building_id;
      ctx.fillStyle = isSel ? "rgba(168,85,247,0.32)" : "rgba(168,85,247,0.12)";
      ctx.fillRect(sx, sy, sz, sz);
      ctx.strokeStyle = isSel ? "#ffffff" : "#c084fc";
      ctx.lineWidth = isSel ? 2.5 : 1.5;
      ctx.strokeRect(sx, sy, sz, sz);

      const [cx, cy] = worldToScreen(fh.x, fh.y);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(cx, cy, Math.max(2, scale), Math.max(2, scale));
    }
  }

  // 4. Sandbox Brush Preview
  if (mode === "sandbox" && selectedCatalogItem && hoverTile) {
    const half = Math.floor(brushSize / 2);
    const [sx, sy] = worldToScreen(hoverTile[0] - half, hoverTile[1] + half);
    const sz = brushSize * scale;
    ctx.fillStyle = selectedCatalogItem.id === "__eraser__" ? "rgba(239,68,68,0.35)" : "rgba(56,189,248,0.35)";
    ctx.fillRect(sx, sy, sz, sz);
    ctx.strokeStyle = selectedCatalogItem.id === "__eraser__" ? "#ef4444" : "#38bdf8";
    ctx.lineWidth = 2;
    ctx.strokeRect(sx, sy, sz, sz);
  }
}

// Mouse interactions
canvas.addEventListener("contextmenu", (e) => e.preventDefault());

canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const factor = e.deltaY < 0 ? 1.15 : 0.87;
  const newScale = Math.min(28, Math.max(1.8, scale * factor));
  offsetX = mx - ((mx - offsetX) * newScale) / scale;
  offsetY = my - ((my - offsetY) * newScale) / scale;
  scale = newScale;
  render();
});

canvas.addEventListener("mousedown", (e) => {
  const isActionClick = e.button === 0 && (moveFhMode || (mode === "sandbox" && selectedCatalogItem));
  if (e.button === 1 || e.button === 2 || !isActionClick) {
    isPanning = true;
    panStartX = e.clientX - offsetX;
    panStartY = e.clientY - offsetY;
    return;
  }

  const rect = canvas.getBoundingClientRect();
  const [gx, gy] = screenToWorld(e.clientX - rect.left, e.clientY - rect.top);

  if (moveFhMode && farmData) {
    if (!selectedFh) {
      const fh = farmData.farmhands.find((f) => Math.abs(f.x - gx) <= 1 && Math.abs(f.y - gy) <= 1);
      if (fh) {
        selectedFh = fh;
        document.getElementById("moveFhHint").textContent = `Seçili: İşçi #${fh.building_id}. Şimdi boş bir kareye tıkla!`;
        render();
      } else {
        showToast("Önce bir işçinin merkezine (beyaz kare) tıkla.", true);
      }
    } else {
      moveFarmhand(selectedFh.building_id, gx, gy);
    }
    return;
  }

  if (mode === "sandbox" && selectedCatalogItem) {
    const tiles = getBrushTiles(gx, gy);
    placeCatalogTiles(selectedCatalogItem.id, tiles);
  }
});

window.addEventListener("mousemove", (e) => {
  if (isPanning) {
    offsetX = e.clientX - panStartX;
    offsetY = e.clientY - panStartY;
    render();
  }
  if (!farmData) return;
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  if (mx >= 0 && my >= 0 && mx <= rect.width && my <= rect.height) {
    const [gx, gy] = screenToWorld(mx, my);
    if (gx >= 0 && gx < MAP_W && gy >= 0 && gy < MAP_H) {
      hoverTile = [gx, gy];
      const info = tileMap.get(`${gx},${gy}`);
      const cx = Math.floor(gx / 40);
      const cy = Math.floor(gy / 20);
      document.getElementById("hoverInfo").textContent = info
        ? `Kare (${gx}, ${gy}) | Chunk (${cx},${cy}) | ${info[2].toUpperCase()}: ${info[3]} ${info[4] ? "#" + info[4] : ""}`
        : `Kare (${gx}, ${gy}) | Chunk (${cx},${cy}) | Boş`;
      if (mode === "sandbox" && selectedCatalogItem) render();
    }
  }
});

window.addEventListener("mouseup", () => {
  isPanning = false;
});

// API Actions
async function postApi(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "İşlem başarısız");
  showToast(data.message || "Tamamlandı!");
  await loadFarm();
}

async function convertRes(kind) {
  try { await postApi("/api/convert", { kind }); } catch (e) { showToast(e.message, true); }
}

async function moveFarmhand(bid, x, y) {
  try {
    await postApi("/api/move-farmhand", { building_id: bid, x, y });
    selectedFh = null;
    document.getElementById("moveFhHint").textContent = "Taşındı! Yeni bir işçi seçebilirsin.";
  } catch (e) {
    showToast(e.message, true);
  }
}

async function placeCatalogTiles(id, tiles) {
  try {
    await postApi("/api/sandbox-place", { id, tiles });
  } catch (e) {
    showToast(e.message, true);
  }
}

async function restoreBackup(name) {
  if (!confirm(`${name} yedeğini geri yüklemek istiyor musun?`)) return;
  try {
    await postApi("/api/restore", { name });
    await loadCatalog();
  } catch (e) {
    showToast(e.message, true);
  }
}

// UI Bindings
document.getElementById("btnLegit").onclick = () => {
  mode = "legit";
  document.getElementById("btnLegit").classList.add("active");
  document.getElementById("btnSandbox").classList.remove("active");
  document.getElementById("sandboxCard").style.display = "none";
  updateSelectedModeVisibility();
  render();
};

document.getElementById("btnSandbox").onclick = () => {
  mode = "sandbox";
  document.getElementById("btnSandbox").classList.add("active");
  document.getElementById("btnLegit").classList.remove("active");
  document.getElementById("sandboxCard").style.display = "block";
  updateSelectedModeVisibility();
  render();
};

document.getElementById("btnApplySandbox").onclick = async () => {
  try {
    await postApi("/api/sandbox-money", {
      Coins: Number(document.getElementById("sbCoins").value),
      Bills: Number(document.getElementById("sbBills").value),
      Medals: Number(document.getElementById("sbMedals").value),
      Tickets: Number(document.getElementById("sbTickets").value),
    });
  } catch (e) {
    showToast(e.message, true);
  }
};

document.getElementById("btnSaveLevel").onclick = async () => {
  if (!selectedCatalogItem || selectedCatalogItem.id === "__eraser__") return;
  try {
    const lvl = Number(document.getElementById("selLevelInput").value);
    await postApi("/api/sandbox-level", { id: selectedCatalogItem.id, level: lvl });
    await loadCatalog();
  } catch (e) {
    showToast(e.message, true);
  }
};

document.getElementById("btnHighlightItem").onclick = () => {
  if (!selectedCatalogItem || selectedCatalogItem.id === "__eraser__") return;
  highlightItemId = highlightItemId === selectedCatalogItem.id ? null : selectedCatalogItem.id;
  render();
};

document.getElementById("btnClearBrush").onclick = () => {
  selectedCatalogItem = null;
  highlightItemId = null;
  document.getElementById("selectedItemPanel").style.display = "none";
  renderCatalog();
  render();
};

document.getElementById("btnEraser").onclick = () => {
  selectCatalogItem({ id: "__eraser__", name: "Silgi (Bina Korumalı)", category: "other", level: 1, icon: "" });
};

document.querySelectorAll(".brush-btn").forEach((btn) => {
  btn.onclick = () => {
    brushSize = Number(btn.dataset.size);
    document.querySelectorAll(".brush-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    render();
  };
});

document.querySelectorAll(".cat-tab").forEach((tab) => {
  tab.onclick = () => {
    activeCatFilter = tab.dataset.cat;
    document.querySelectorAll(".cat-tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    renderCatalog();
  };
});

document.getElementById("catalogSearch").oninput = renderCatalog;

document.getElementById("btnToggleCatalog").onclick = () => {
  document.getElementById("catalogDrawer").classList.toggle("hidden");
  resizeCanvas();
};
document.getElementById("btnCloseCatalog").onclick = () => {
  document.getElementById("catalogDrawer").classList.add("hidden");
  resizeCanvas();
};

document.getElementById("btnMoveFhMode").onclick = () => {
  moveFhMode = !moveFhMode;
  selectedFh = null;
  if (moveFhMode) {
    selectedCatalogItem = null;
    document.getElementById("selectedItemPanel").style.display = "none";
  }
  const btn = document.getElementById("btnMoveFhMode");
  btn.textContent = moveFhMode ? "🧑‍🌾 İşçi Taşıma Aracı (AÇIK)" : "🧑‍🌾 İşçi Taşıma Aracı (Kapalı)";
  btn.classList.toggle("active-tool", moveFhMode);
  render();
};

document.getElementById("btnBackup").onclick = () => postApi("/api/backup").catch((e) => showToast(e.message, true));
document.getElementById("btnReload").onclick = () => { loadFarm(); loadCatalog(); };
document.getElementById("chkFarmhands").onchange = render;
document.getElementById("chkChunks").onchange = render;

resizeCanvas();
loadFarm();
loadCatalog();
