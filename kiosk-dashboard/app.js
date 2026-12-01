/**
 * Kiosk Dashboard V5 — Dual-Source Engine (Google Sheets V4 + Firebase V5)
 * Displays ALL existing V4 machines (Google Sheets) AND upgraded V5 machines (Firebase Realtime)
 * seamlessly in one unified Royal Blue 3D Claymorphism Dashboard!
 */

// V4 Google Sheets Endpoints
const SHEET_CSV_URL =
  "https://docs.google.com/spreadsheets/d/1HLZrbQWCaO_DngdbLmA87yklixChyjj1aK3FbbjksXU/gviz/tq?tqx=out:csv&sheet=SessionLogs";
const DEVICES_CSV_URL =
  "https://docs.google.com/spreadsheets/d/1HLZrbQWCaO_DngdbLmA87yklixChyjj1aK3FbbjksXU/gviz/tq?tqx=out:csv&sheet=Devices";
const LOG_SCRIPT_URL =
  "https://script.google.com/macros/s/AKfycbwTHEnz86gbbqxqkuHfb2PV5m_JkboLwzPYfcV5YW1m_DHTWNnNZBQNcpLfkhZsEwZVdQ/exec";

// V5 Firebase Realtime Database Endpoint
const FIREBASE_DB_URL =
  "https://cds-notebook-kiosk-default-rtdb.asia-southeast1.firebasedatabase.app";
const HEARTBEAT_TIMEOUT_MS = 3 * 60 * 1000; // 3 minutes

// State
let machinesData = new Map();
let recentLogs = [];
let currentFilter = "all";

// DOM Elements
const loadingState = document.getElementById("loading-state");
const machinesGrid = document.getElementById("machines-grid");
const activityFeed = document.getElementById("activity-feed");
const totalMachinesEl = document.getElementById("total-machines");
const activeMachinesEl = document.getElementById("active-machines");
const lastUpdateEl = document.getElementById("last-update");
const btnRefresh = document.getElementById("force-refresh-btn");
const filterBtns = document.querySelectorAll(".filter-btn");

function init() {
  setupEventListeners();
  fetchAllSources();
  startFirebaseStream();
  setInterval(fetchAllSources, 30000);
}

function safeFbKey(raw) {
  return String(raw || "Unknown").trim().replace(/[.#$\[\]/\s]+/g, "_");
}

function parseSheetDate(dateStr) {
  if (!dateStr) return null;
  const iso = new Date(dateStr);
  if (!Number.isNaN(iso.getTime())) return iso;

  const parts = String(dateStr).split(/[\s/:,]+/);
  if (parts.length >= 6) {
    const day = parseInt(parts[0], 10);
    const month = parseInt(parts[1], 10) - 1;
    let year = parseInt(parts[2], 10);
    if (year > 2400) year -= 543;
    const hour = parseInt(parts[3], 10);
    const min = parseInt(parts[4], 10);
    const sec = parseInt(parts[5], 10);
    const d = new Date(year, month, day, hour, min, sec);
    if (!Number.isNaN(d.getTime())) return d;
  }
  return null;
}

function formatThaiTime(raw) {
  if (!raw) return "-";
  const d = parseSheetDate(raw);
  if (!d) return String(raw);
  return new Intl.DateTimeFormat("th-TH", {
    dateStyle: "short",
    timeStyle: "medium",
  }).format(d);
}

function isHeartbeatAlive(raw, timeoutMs = HEARTBEAT_TIMEOUT_MS) {
  const d = parseSheetDate(raw);
  if (!d) return false;
  return Date.now() - d.getTime() <= timeoutMs;
}

function setupEventListeners() {
  if (btnRefresh) {
    btnRefresh.addEventListener("click", () => {
      fetchAllSources();
      showToast("รีเฟรชข้อมูล V4 + V5 เรียบร้อยแล้ว", "info");
    });
  }

  const btnGlobalUpdate = document.getElementById("global-update-btn");
  if (btnGlobalUpdate) {
    btnGlobalUpdate.addEventListener("click", () => {
      showCustomConfirm(
        "🌍 ยืนยันสั่ง Update ทุกเครื่อง",
        "ต้องการสั่งให้เครื่องคอมพิวเตอร์ <strong>ทุกเครื่องที่กำลังออนไลน์ (ทั้ง V4 และ V5)</strong> เช็คและติดตั้งอัปเดตเวอร์ชันใหม่พร้อมกันหรือไม่?",
        false,
        async () => {
          let count = 0;
          for (const [, data] of machinesData.entries()) {
            if (data.deviceId && data.heartbeatAlive) {
              await sendRemoteCommand(data, "update");
              count++;
            }
          }
          showToast(`ส่งคำสั่ง Update ไปยัง ${count} เครื่องเรียบร้อยแล้ว!`, "success");
        }
      );
    });
  }

  filterBtns.forEach((btn) => {
    btn.addEventListener("click", (e) => {
      filterBtns.forEach((b) => b.classList.remove("active"));
      e.target.classList.add("active");
      currentFilter = e.target.dataset.filter;
      renderMachines();
    });
  });

  const btnMenu = document.getElementById("menu-toggle-btn");
  const btnCloseSidebar = document.getElementById("close-sidebar-btn");
  const sidebar = document.querySelector(".sidebar");
  if (btnMenu && sidebar) {
    btnMenu.addEventListener("click", () => sidebar.classList.toggle("open"));
  }
  if (btnCloseSidebar && sidebar) {
    btnCloseSidebar.addEventListener("click", () => sidebar.classList.remove("open"));
  }
}

// ─── Remote Actions (Auto-routes to Firebase for V5 or Apps Script for V4) ───

async function fbFetch(path, options = {}) {
  const res = await fetch(`${FIREBASE_DB_URL}/${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) throw new Error(`Firebase HTTP ${res.status}`);
  return res.json();
}

async function sendRemoteCommand(machine, command) {
  if (machine.source === "v5") {
    const key = safeFbKey(machine.deviceId);
    await fbFetch(`devices/${key}.json`, {
      method: "PATCH",
      body: JSON.stringify({ deviceId: machine.deviceId, command }),
    });
  } else {
    const url = `${LOG_SCRIPT_URL}?action=set_command&targetId=${encodeURIComponent(machine.deviceId)}&command=${encodeURIComponent(command)}`;
    await fetch(url, { mode: "no-cors" });
  }
}

async function clearDeviceSession(machine) {
  if (machine.source === "v5") {
    const key = safeFbKey(machine.deviceId);
    const nowIso = new Date().toISOString();
    await fbFetch(`devices/${key}.json`, {
      method: "PATCH",
      body: JSON.stringify({
        deviceId: machine.deviceId,
        action: "Logout",
        status: "OK",
        command: "logout",
        detail: "Cleared by Admin on Web Dashboard",
        lastSeen: nowIso,
      }),
    });
    await fbFetch("activity_logs.json", {
      method: "POST",
      body: JSON.stringify({
        timestamp: nowIso,
        deviceId: machine.deviceId,
        user: machine.user || "Admin",
        action: "Logout",
        status: "OK",
        detail: "Forced clear from Web Dashboard",
      }),
    });
  } else {
    const cmdUrl = `${LOG_SCRIPT_URL}?action=set_command&targetId=${encodeURIComponent(machine.deviceId)}&command=logout`;
    const logUrl = `${LOG_SCRIPT_URL}?deviceId=${encodeURIComponent(machine.deviceId)}&user=${encodeURIComponent(machine.user || "Admin")}&action=Logout&status=OK&detail=${encodeURIComponent("Forced clear from Web Dashboard")}`;
    await Promise.all([
      fetch(cmdUrl, { mode: "no-cors" }),
      fetch(logUrl, { mode: "no-cors" }),
    ]);
  }
}

// ─── Data Fetchers ────────────────────────────────────────────────────────────

function parseCsvPromise(url) {
  return new Promise((resolve) => {
    Papa.parse(url, {
      download: true,
      header: false,
      skipEmptyLines: true,
      complete: (res) => resolve(res.data || []),
      error: () => resolve([]),
    });
  });
}

function startFirebaseStream() {
  if (typeof EventSource === "undefined") return;
  try {
    const devStream = new EventSource(`${FIREBASE_DB_URL}/devices.json`);
    devStream.addEventListener("put", () => fetchAllSources());
    devStream.addEventListener("patch", () => fetchAllSources());
  } catch {
    // Fallback polling handles updates
  }
}

async function fetchAllSources() {
  const cb = Date.now();
  try {
    const [sheetDevicesRows, sheetLogsRows, fbDevicesObj, fbLogsObj] = await Promise.all([
      parseCsvPromise(`${DEVICES_CSV_URL}&_cb=${cb}`),
      parseCsvPromise(`${SHEET_CSV_URL}&_cb=${cb}`),
      fbFetch("devices.json").catch(() => null),
      fbFetch('activity_logs.json?orderBy="$key"&limitToLast=25').catch(() => null),
    ]);

    const mergedMachines = new Map();
    const mergedLogs = [];

    // 1. Build friendly name lookup table from SessionLogs columns J:K (indices 9 & 10)
    const deviceNameMap = new Map();
    for (const row of sheetLogsRows) {
      if (row[9] && row[10]) {
        deviceNameMap.set(String(row[9]).trim().toUpperCase(), String(row[10]).trim());
      }
    }

    // 2. Parse V4 Devices Heartbeats
    const sheetHeartbeats = new Map();
    for (let i = 0; i < sheetDevicesRows.length; i++) {
      const row = sheetDevicesRows[i];
      if (i === 0 && row[0] && row[0].toLowerCase().includes("device")) continue;
      if (row.length >= 6 && row[0]) {
        sheetHeartbeats.set(String(row[0]).trim().toUpperCase(), row[5]);
      }
    }

    // 3. Parse V4 SessionLogs
    const startIdx =
      sheetLogsRows.length > 0 &&
      sheetLogsRows[0][0] &&
      sheetLogsRows[0][0].toLowerCase() === "time"
        ? 1
        : 0;

    for (let i = startIdx; i < sheetLogsRows.length; i++) {
      const row = sheetLogsRows[i];
      if (row.length < 5) continue;

      const timeRaw = row[0] || "";
      const user = row[1] || "-";
      const rawDeviceId = String(row[2] || "Unknown-PC").trim();
      const upperKey = rawDeviceId.toUpperCase();
      const friendlyName = deviceNameMap.get(upperKey) || rawDeviceId;
      const action = String(row[4] || "").trim();
      const status = String(row[5] || "OK").trim();
      const detail = String(row[6] || "-").trim();

      const lastSeenHb = sheetHeartbeats.get(upperKey) || "";
      const heartbeatAlive = isHeartbeatAlive(lastSeenHb, 150 * 1000);
      const isInUse = action.toLowerCase() === "login" && heartbeatAlive;
      const isAlarm = status.toUpperCase() === "ALARM";

      mergedMachines.set(upperKey, {
        source: "v4",
        deviceId: rawDeviceId,
        machineName: friendlyName,
        user,
        action: action.toLowerCase() === "login" && !heartbeatAlive ? "Logout (Offline)" : action,
        status,
        detail,
        time: formatThaiTime(timeRaw),
        timestampMs: (parseSheetDate(timeRaw) || new Date(0)).getTime(),
        battery: null,
        heartbeatAlive,
        isInUse,
        isAlarm,
      });

      mergedLogs.push({
        source: "v4",
        deviceId: friendlyName,
        user,
        action,
        detail,
        time: formatThaiTime(timeRaw),
        timestampMs: (parseSheetDate(timeRaw) || new Date(0)).getTime(),
      });
    }

    // 4. Overlay V5 Firebase Devices (V5 takes priority for upgraded laptops!)
    if (fbDevicesObj && typeof fbDevicesObj === "object") {
      Object.entries(fbDevicesObj).forEach(([key, dev]) => {
        if (!dev || typeof dev !== "object") return;
        const deviceId = String(dev.deviceId || key).trim();
        const upperKey = deviceId.toUpperCase();
        const friendlyName = deviceNameMap.get(upperKey) || dev.name || deviceId;
        const action = dev.action || "Logout";
        const status = dev.status || "OK";
        const heartbeatAlive = isHeartbeatAlive(dev.lastHeartbeat || dev.lastSeen);
        const isInUse = action === "Login";
        const isAlarm = status === "ALARM";
        const rawTime = dev.lastSeen || dev.lastHeartbeat || "";

        mergedMachines.set(upperKey, {
          source: "v5",
          deviceId,
          machineName: friendlyName,
          user: dev.username || "-",
          action,
          status,
          detail: dev.detail || "-",
          time: formatThaiTime(rawTime),
          timestampMs: (parseSheetDate(rawTime) || new Date(0)).getTime(),
          battery: typeof dev.battery === "number" ? dev.battery : null,
          heartbeatAlive,
          isInUse,
          isAlarm,
        });
      });
    }

    // 5. Merge V5 Firebase Logs
    if (fbLogsObj && typeof fbLogsObj === "object") {
      Object.values(fbLogsObj).forEach((l) => {
        if (!l || typeof l !== "object") return;
        const devId = String(l.deviceId || "Unknown").trim();
        const friendlyName = deviceNameMap.get(devId.toUpperCase()) || devId;
        mergedLogs.push({
          source: "v5",
          deviceId: friendlyName,
          user: l.user || "-",
          action: l.action || "-",
          detail: l.detail || "-",
          time: formatThaiTime(l.timestamp),
          timestampMs: (parseSheetDate(l.timestamp) || new Date(0)).getTime(),
        });
      });
    }

    machinesData = mergedMachines;
    recentLogs = mergedLogs.sort((a, b) => b.timestampMs - a.timestampMs).slice(0, 30);

    if (loadingState) loadingState.style.display = "none";
    updateStats();
    renderMachines();
    renderActivityFeed();

    if (lastUpdateEl) {
      const now = new Date();
      lastUpdateEl.textContent = `V4+V5 · ${now.toLocaleTimeString("th-TH")}`;
    }
  } catch (err) {
    console.error("Dual-source fetch error:", err);
    if (lastUpdateEl) lastUpdateEl.textContent = "Connection Error";
  }
}

function updateStats() {
  const total = machinesData.size;
  let activeCount = 0;
  machinesData.forEach((d) => {
    if (d.isInUse) activeCount++;
  });
  if (totalMachinesEl) totalMachinesEl.textContent = total;
  if (activeMachinesEl) activeMachinesEl.textContent = activeCount;
}

function getStatusInfo(data) {
  if (data.isAlarm) {
    return { class: "status-alarm", text: "🚨 Alarm" };
  }
  if (data.source === "v5" && data.isInUse && !data.heartbeatAlive) {
    return { class: "status-in-use", text: "⚠️ Offline (ค้าง)" };
  }
  if (data.isInUse) {
    return {
      class: "status-in-use",
      text: data.source === "v5" ? "🟢 In Use · V5" : "🟢 In Use",
    };
  }
  if (data.source === "v5" && data.heartbeatAlive) {
    return { class: "status-available", text: "⚪ Available · V5" };
  }
  return { class: "status-available", text: "⚪ Available" };
}

function renderMachines() {
  if (!machinesGrid) return;
  machinesGrid.innerHTML = "";

  const entries = Array.from(machinesData.values()).sort((a, b) => {
    if (a.isAlarm !== b.isAlarm) return a.isAlarm ? -1 : 1;
    if (a.isInUse !== b.isInUse) return a.isInUse ? -1 : 1;
    return a.machineName.localeCompare(b.machineName);
  });

  const filtered = entries.filter((d) => {
    if (currentFilter === "in-use") return d.isInUse;
    if (currentFilter === "available") return !d.isInUse;
    return true;
  });

  if (filtered.length === 0) {
    machinesGrid.innerHTML = `
      <div class="loading-state" style="grid-column: 1 / -1;">
        <p>ไม่พบเครื่องตามตัวกรองที่เลือก</p>
      </div>
    `;
    return;
  }

  const template = document.getElementById("machine-card-template").content;

  filtered.forEach((data) => {
    const clone = document.importNode(template, true);
    const card = clone.querySelector(".machine-card");
    const statusInfo = getStatusInfo(data);
    card.classList.add(statusInfo.class);

    clone.querySelector(".machine-name").textContent = data.machineName;
    clone.querySelector(".status-badge").textContent = statusInfo.text;
    clone.querySelector(".user-name").textContent = data.user;
    clone.querySelector(".last-action-time").textContent = data.time;
    clone.querySelector(".action-detail").textContent = data.detail;

    const srcTag = data.source === "v5" ? "⚡ Firebase" : "☁️ Sheet";
    const battText = data.battery !== null ? `🔋 ${data.battery}% · ` : "";
    clone.querySelector(".action-type").textContent = `${battText}${srcTag} · ${data.action}`;

    const btnClear = clone.querySelector(".btn-card-clear");
    const btnUpdate = clone.querySelector(".btn-card-update");
    const btnShutdown = clone.querySelector(".btn-card-shutdown");

    if (data.isInUse || data.isAlarm) {
      btnClear.style.display = "inline-flex";
      btnClear.addEventListener("click", () => {
        showCustomConfirm(
          "ล้างสถานะ / Force Logout",
          `ต้องการสั่ง Logout และล้างสถานะเครื่อง <strong>${data.machineName}</strong> ใช่หรือไม่?`,
          true,
          async () => {
            await clearDeviceSession(data);
            showToast(`สั่ง Force Logout เครื่อง ${data.machineName} แล้ว`, "success");
            setTimeout(fetchAllSources, 1200);
          }
        );
      });
    }

    if (data.heartbeatAlive) {
      btnUpdate.style.display = "inline-flex";
      btnUpdate.addEventListener("click", () => {
        showCustomConfirm(
          "สั่ง Remote Update",
          `ส่งคำสั่งอัปเดตเวอร์ชันใหม่ไปยัง <strong>${data.machineName}</strong> ใช่หรือไม่?`,
          false,
          async () => {
            await sendRemoteCommand(data, "update");
            showToast(`ส่งคำสั่ง Update ไปยัง ${data.machineName} แล้ว`, "info");
          }
        );
      });

      btnShutdown.style.display = "inline-flex";
      btnShutdown.addEventListener("click", () => {
        showCustomConfirm(
          "สั่งปิดเครื่องระยะไกล",
          `ต้องการสั่ง Shutdown เครื่อง <strong>${data.machineName}</strong> ใช่หรือไม่?`,
          true,
          async () => {
            await sendRemoteCommand(data, "shutdown");
            showToast(`ส่งคำสั่ง Shutdown ไปยัง ${data.machineName} แล้ว`, "success");
          }
        );
      });
    }

    machinesGrid.appendChild(clone);
  });
}

function renderActivityFeed() {
  if (!activityFeed) return;
  activityFeed.innerHTML = "";

  if (recentLogs.length === 0) {
    activityFeed.innerHTML = `<div class="log-item">ยังไม่มีประวัติกิจกรรม</div>`;
    return;
  }

  recentLogs.slice(0, 25).forEach((log) => {
    const el = document.createElement("div");
    el.className = "log-item";
    const badge = log.source === "v5" ? "⚡" : "☁️";
    el.innerHTML = `
      <div class="log-header">
        <span>${badge} ${escapeHtml(log.deviceId)}</span>
        <span>${escapeHtml(log.action)}</span>
      </div>
      <div>👤 ${escapeHtml(log.user)} · ${escapeHtml(log.detail)}</div>
      <div class="log-time">${escapeHtml(log.time)}</div>
    `;
    activityFeed.appendChild(el);
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showCustomConfirm(title, messageHtml, isDanger, onConfirm) {
  const modal = document.getElementById("custom-modal");
  const modalTitle = document.getElementById("modal-title");
  const modalMessage = document.getElementById("modal-message");
  const btnCancel = document.getElementById("modal-btn-cancel");
  const btnConfirm = document.getElementById("modal-btn-confirm");
  const icon = modal.querySelector(".modal-icon");

  modalTitle.textContent = title;
  modalMessage.innerHTML = messageHtml;
  icon.className = isDanger
    ? "fa-solid fa-triangle-exclamation modal-icon danger"
    : "fa-solid fa-circle-question modal-icon";
  btnConfirm.className = isDanger ? "btn-modal-confirm danger" : "btn-modal-confirm";

  modal.style.display = "flex";
  setTimeout(() => modal.classList.add("active"), 10);

  const cleanup = () => {
    modal.classList.remove("active");
    modal.style.display = "none";
    btnCancel.onclick = null;
    btnConfirm.onclick = null;
  };

  btnCancel.onclick = cleanup;
  btnConfirm.onclick = async () => {
    cleanup();
    if (onConfirm) await onConfirm();
  };
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 3200);
}

init();
