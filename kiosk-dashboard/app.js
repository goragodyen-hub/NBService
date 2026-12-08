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
const ADMIN_USERS = new Set(["goragod.yen", "phichawat.koe", "admin"]);
const HIDDEN_MACHINES = new Set(["ITCOMPUTER", "TESTDEVICE999", "UNKNOWNPC", "UNKNOWN", "HOST", ""]);

function getSessionTimeoutMs(username) {
  const u = String(username || "").trim().toLowerCase();
  if (u === "guest") return 3 * 60 * 60 * 1000; // Guest: 3 hours
  if (ADMIN_USERS.has(u)) return 8 * 60 * 60 * 1000; // Admin offline grace: 8 hours
  return 4 * 60 * 60 * 1000; // Standard users: 4 hours
}

function isDifferentThaiDay(tsMs) {
  if (!tsMs) return true;
  const fmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Bangkok" });
  return fmt.format(new Date(tsMs)) !== fmt.format(new Date());
}

function isSessionAutoExpired(action, username, lastActivityMs, heartbeatAlive) {
  if (String(action || "").toLowerCase() !== "login") return false;
  if (heartbeatAlive) return false; // Never expire while device is actively online
  if (!lastActivityMs) return true;
  if (isDifferentThaiDay(lastActivityMs)) return true;
  return Date.now() - lastActivityMs > getSessionTimeoutMs(username);
}

// Watched Device Alert Config (LENOVO-04)
const WATCH_TARGET_KEY = "LENOVO4";
const WATCH_TARGET_LABEL = "LENOVO-04";
// Last known activity of LENOVO-04 was 05/11/2026 16:02:13 (+07:00)
const WATCH_BASELINE_MS = new Date("2026-11-05T16:05:00+07:00").getTime();
const WATCH_ACK_STORAGE_KEY = "watch_alert_ack_LENOVO4";
let lastWatchAlertEventMs = 0;

// Dashboard Password Gate (Salted SHA-256 — plain PINs are never stored in repo)
const DASHBOARD_PIN_SALT = "kiosk-v5-royal-gate:";
const DASHBOARD_PIN_HASHES = new Set([
  "c75e8fa6ee0206a3d1f4c619608f871a44601b60a867c6649c692843e57725a0", // Primary 6-digit PIN
  "25b20f6c4e5656184e11982a8eb6f0c839ba49b27eaa3560dee45a08b5bd676a", // Backup 4-digit PIN
]);
const DASHBOARD_AUTH_KEY = "kiosk_dashboard_auth_v1";
let dashboardStarted = false;
let authFailCount = 0;
let authLockedUntil = 0;

// State
let machinesData = new Map();
let recentLogs = [];
let currentFilter = "all";
let v5ManualChecklist = {};
let registeredRegistry = new Map();
let v5ModalFilter = "all";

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
  setupAuthGate();
}

function startDashboard() {
  if (dashboardStarted) return;
  dashboardStarted = true;
  setupEventListeners();
  fetchAllSources();
  startFirebaseStream();
  setInterval(fetchAllSources, 30000);
}

async function sha256Hex(text) {
  const data = new TextEncoder().encode(text);
  const hashBuf = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(hashBuf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function isAuthValid() {
  const localVal = localStorage.getItem(DASHBOARD_AUTH_KEY) || "";
  const sessVal = sessionStorage.getItem(DASHBOARD_AUTH_KEY) || "";
  return DASHBOARD_PIN_HASHES.has(localVal) || DASHBOARD_PIN_HASHES.has(sessVal);
}

function lockDashboard() {
  localStorage.removeItem(DASHBOARD_AUTH_KEY);
  sessionStorage.removeItem(DASHBOARD_AUTH_KEY);
  window.location.reload();
}

function setupAuthGate() {
  const gate = document.getElementById("auth-gate");
  const form = document.getElementById("auth-form");
  const input = document.getElementById("auth-pin-input");
  const eyeBtn = document.getElementById("auth-eye-btn");
  const rememberChk = document.getElementById("auth-remember-chk");
  const errEl = document.getElementById("auth-error-msg");
  const card = gate ? gate.querySelector(".auth-card") : null;

  if (!gate || isAuthValid()) {
    if (gate) gate.classList.add("unlocked");
    startDashboard();
    return;
  }

  if (input) {
    setTimeout(() => input.focus(), 120);
    input.addEventListener("input", () => {
      input.value = input.value.replace(/\D/g, "").slice(0, 6);
      if (errEl) errEl.textContent = "";
    });
  }

  if (eyeBtn && input) {
    eyeBtn.addEventListener("click", () => {
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      eyeBtn.innerHTML = showing
        ? '<i class="fa-regular fa-eye"></i>'
        : '<i class="fa-regular fa-eye-slash"></i>';
    });
  }

  if (form && input) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const now = Date.now();
      if (now < authLockedUntil) {
        const sec = Math.ceil((authLockedUntil - now) / 1000);
        if (errEl) errEl.textContent = `กรอกผิดหลายครั้ง กรุณารออีก ${sec} วินาที`;
        return;
      }

      const pin = input.value.trim();
      if (pin.length < 4) {
        if (errEl) errEl.textContent = "กรุณากรอกรหัสผ่านให้ครบ";
        return;
      }

      try {
        const digest = await sha256Hex(DASHBOARD_PIN_SALT + pin);
        if (DASHBOARD_PIN_HASHES.has(digest)) {
          authFailCount = 0;
          if (rememberChk && rememberChk.checked) {
            localStorage.setItem(DASHBOARD_AUTH_KEY, digest);
          } else {
            sessionStorage.setItem(DASHBOARD_AUTH_KEY, digest);
          }
          gate.classList.add("unlocked");
          startDashboard();
        } else {
          authFailCount++;
          input.value = "";
          input.focus();
          if (card) {
            card.classList.remove("shake");
            void card.offsetWidth;
            card.classList.add("shake");
          }
          if (authFailCount >= 5) {
            authLockedUntil = Date.now() + 15000;
            authFailCount = 0;
            if (errEl) errEl.textContent = "กรอกผิด 5 ครั้ง กรุณารอ 15 วินาทีแล้วลองใหม่";
          } else {
            if (errEl) errEl.textContent = "รหัสผ่านไม่ถูกต้อง กรุณาลองใหม่อีกครั้ง";
          }
        }
      } catch (err) {
        if (errEl) errEl.textContent = "ไม่สามารถตรวจสอบรหัสผ่านได้ (กรุณาเปิดผ่าน HTTPS)";
      }
    });
  }
}

function safeFbKey(raw) {
  return String(raw || "Unknown").trim().replace(/[.#$\[\]/\s]+/g, "_");
}

function normalizeMachineKey(raw) {
  // Unify "TRUE 30" == "TRUE-30", "Lenovo 3" == "LENOVO-03", "LENOVO 5" == "LENOVO-05"
  return String(raw || "")
    .trim()
    .toUpperCase()
    .replace(/[\s_-]+/g, "")
    .replace(/([A-Z]+)0+(\d+)$/, "$1$2");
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

  const btnLockDash = document.getElementById("lock-dashboard-btn");
  if (btnLockDash) {
    btnLockDash.addEventListener("click", () => {
      showCustomConfirm(
        "🔒 ล็อกหน้าจอ Dashboard",
        "ต้องการล็อกหน้าจอ Dashboard และออกจากระบบบนอุปกรณ์นี้ใช่หรือไม่?",
        false,
        () => lockDashboard()
      );
    });
  }

  const btnPwaUpdate = document.getElementById("pwa-update-btn");
  if (btnPwaUpdate) {
    btnPwaUpdate.addEventListener("click", () => {
      showCustomConfirm(
        "🔄 อัปเดตแอป Dashboard (PWA)",
        "ล้างแคชเก่าและดึงหน้าเว็บ Dashboard เวอร์ชันล่าสุดจาก GitHub ทันที (ไม่ต้องลบแล้ว Add to Home Screen ใหม่)",
        false,
        async () => {
          showToast("กำลังล้างแคชและโหลดเวอร์ชันล่าสุด...", "info");
          try {
            if ("caches" in window) {
              const keys = await caches.keys();
              await Promise.all(keys.map((k) => caches.delete(k)));
            }
            if ("serviceWorker" in navigator) {
              const regs = await navigator.serviceWorker.getRegistrations();
              await Promise.all(regs.map((r) => r.unregister()));
            }
          } catch (err) {
            console.warn("PWA cache clear warning:", err);
          }
          const cleanUrl = window.location.origin + window.location.pathname;
          window.location.replace(`${cleanUrl}?v=${Date.now()}`);
        }
      );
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

  const btnClearStuck = document.getElementById("clear-stuck-btn");
  if (btnClearStuck) {
    btnClearStuck.addEventListener("click", () => {
      const stuckList = Array.from(machinesData.values()).filter(
        (m) => m.isInUse && !m.heartbeatAlive
      );
      if (stuckList.length === 0) {
        showToast("ไม่มีเครื่องที่ค้างแบบไม่มีเน็ตแล้วครับ", "info");
        return;
      }
      const names = stuckList.map((m) => m.machineName).join(", ");
      showCustomConfirm(
        "🧹 เคลียร์เครื่องที่ค้างทั้งหมด",
        `ต้องการสั่งเคลียร์สถานะเครื่องที่ขึ้น <strong>In Use (No Net)</strong> จำนวน <strong>${stuckList.length} เครื่อง</strong> (${escapeHtml(names)}) ให้กลับเป็น Available ใช่หรือไม่?`,
        true,
        async () => {
          for (const m of stuckList) {
            await clearDeviceSession(m);
          }
          showToast(`เคลียร์เครื่องค้าง ${stuckList.length} เครื่องเรียบร้อยแล้ว!`, "success");
          setTimeout(fetchAllSources, 1200);
        }
      );
    });
  }

  const btnMenu = document.getElementById("menu-toggle-btn");
  const btnCloseSidebar = document.getElementById("close-sidebar-btn");
  const sidebar = document.querySelector(".sidebar");
  if (btnMenu && sidebar) {
    btnMenu.addEventListener("click", () => sidebar.classList.toggle("open"));
  }
  if (btnCloseSidebar && sidebar) {
    btnCloseSidebar.addEventListener("click", () => sidebar.classList.remove("open"));
  }

  // V5 Rollout Tracker Modal events
  const v5Btn = document.getElementById("v5-tracker-btn");
  const v5Modal = document.getElementById("v5-tracker-modal");
  const v5Close = document.getElementById("v5-modal-close");
  const v5Tabs = document.querySelectorAll(".v5-tab");
  const v5AddForm = document.getElementById("v5-add-form");

  if (v5Btn && v5Modal) {
    v5Btn.addEventListener("click", () => {
      renderV5Tracker();
      v5Modal.style.display = "flex";
    });
  }
  if (v5Close && v5Modal) {
    v5Close.addEventListener("click", () => {
      v5Modal.style.display = "none";
    });
  }
  if (v5Modal) {
    v5Modal.addEventListener("click", (e) => {
      if (e.target === v5Modal) v5Modal.style.display = "none";
    });
  }
  v5Tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      v5Tabs.forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      v5ModalFilter = tab.dataset.v5filter;
      renderV5Tracker();
    });
  });
  if (v5AddForm) {
    v5AddForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = document.getElementById("v5-add-input");
      const name = String(input.value || "").trim();
      if (!name) return;
      const key = safeFbKey(name.toUpperCase());
      const entry = {
        name,
        checked: false,
        updatedAt: new Date().toISOString(),
      };
      v5ManualChecklist[key] = entry;
      input.value = "";
      renderV5Tracker();
      try {
        await fbFetch(`devices/__v5_checklist/${key}.json`, {
          method: "PUT",
          body: JSON.stringify(entry),
        });
        showToast(`เพิ่มเครื่อง ${name} ในรายการเช็ก V5 แล้ว`, "success");
      } catch {
        showToast("บันทึกลง Firebase ไม่สำเร็จ", "error");
      }
    });
  }
  const watchPill = document.getElementById("watch-status-pill");
  if (watchPill) {
    watchPill.addEventListener("click", () => {
      const target = machinesData.get(WATCH_TARGET_KEY);
      if (!target) {
        showToast(`กำลังเฝ้าระวัง ${WATCH_TARGET_LABEL} (ยังไม่พบสัญญาณใหม่)`, "info");
        return;
      }
      const latestMs = Math.max(target.timestampMs || 0, target.lastHeartbeatMs || 0);
      if (latestMs > WATCH_BASELINE_MS || target.heartbeatAlive) {
        showWatchAlertModal(target, latestMs);
      } else {
        showToast(
          `👁️ เฝ้าระวัง ${WATCH_TARGET_LABEL} อยู่ — ล่าสุดยังเป็น ${target.time} (${target.user})`,
          "info"
        );
      }
    });
  }

  const watchBtnAck = document.getElementById("watch-btn-ack");
  const watchBtnFocus = document.getElementById("watch-btn-focus");
  const watchModal = document.getElementById("watch-alert-modal");
  const ackWatchAlert = () => {
    if (lastWatchAlertEventMs > 0) {
      localStorage.setItem(WATCH_ACK_STORAGE_KEY, String(lastWatchAlertEventMs));
    }
    if (watchModal) {
      watchModal.classList.remove("active");
      watchModal.style.display = "none";
    }
  };
  if (watchBtnAck) {
    watchBtnAck.addEventListener("click", ackWatchAlert);
  }
  if (watchBtnFocus) {
    watchBtnFocus.addEventListener("click", () => {
      ackWatchAlert();
      currentFilter = "all";
      filterBtns.forEach((b) => b.classList.toggle("active", b.dataset.filter === "all"));
      renderMachines();
      const card = document.querySelector(`.machine-card[data-machine-key="${WATCH_TARGET_KEY}"]`);
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.classList.add("card-watch-highlight");
        setTimeout(() => card.classList.remove("card-watch-highlight"), 4000);
      }
    });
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

async function sendRemoteMessage(machine, message) {
  const key = safeFbKey(machine.deviceId);
  const nowIso = new Date().toISOString();
  await fbFetch(`devices/${key}.json`, {
    method: "PATCH",
    body: JSON.stringify({
      deviceId: machine.deviceId,
      remoteMessage: message,
      remoteMessageAt: nowIso,
    }),
  });
  await fbFetch("activity_logs.json", {
    method: "POST",
    body: JSON.stringify({
      timestamp: nowIso,
      deviceId: machine.deviceId,
      user: "Admin",
      action: "Remote Message",
      status: "OK",
      detail: `Sent popup: ${message}`,
    }),
  });
}

function openSendMessageModal(machine) {
  const modal = document.getElementById("send-msg-modal");
  const titleEl = document.getElementById("send-msg-title");
  const inputEl = document.getElementById("send-msg-input");
  const btnCancel = document.getElementById("send-msg-cancel");
  const btnConfirm = document.getElementById("send-msg-confirm");
  if (!modal || !inputEl) return;

  if (titleEl) titleEl.textContent = `💬 ส่งข้อความ Popup → ${machine.machineName}`;
  inputEl.value = "";
  modal.style.display = "flex";
  setTimeout(() => {
    modal.classList.add("active");
    inputEl.focus();
  }, 10);

  modal.querySelectorAll(".msg-preset-chip").forEach((chip) => {
    chip.onclick = () => {
      inputEl.value = chip.dataset.msg || "";
      inputEl.focus();
    };
  });

  const close = () => {
    modal.classList.remove("active");
    modal.style.display = "none";
    btnCancel.onclick = null;
    btnConfirm.onclick = null;
  };

  btnCancel.onclick = close;
  btnConfirm.onclick = async () => {
    const msg = inputEl.value.trim();
    if (!msg) {
      showToast("กรุณาพิมพ์ข้อความที่ต้องการส่งครับ", "error");
      inputEl.focus();
      return;
    }
    close();
    try {
      await sendRemoteMessage(machine, msg);
      showToast(`ส่งข้อความ Popup ไปรอที่ ${machine.machineName} เรียบร้อยแล้ว!`, "success");
      setTimeout(fetchAllSources, 1000);
    } catch {
      showToast("ส่งข้อความไม่สำเร็จ กรุณาลองใหม่", "error");
    }
  };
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
    const regMap = new Map();
    for (const row of sheetLogsRows) {
      if (row[9] && row[10]) {
        const serial = String(row[9]).trim();
        const friendly = String(row[10]).trim();
        const model = row[11] ? String(row[11]).trim() : "";
        deviceNameMap.set(serial.toUpperCase(), friendly);
        deviceNameMap.set(normalizeMachineKey(serial), friendly);
        if (friendly.toLowerCase() !== "host") {
          const normKey = normalizeMachineKey(friendly);
          regMap.set(normKey, {
            name: friendly,
            serial,
            model,
          });
        }
      }
    }
    registeredRegistry = regMap;

    // 2. Parse V4 Devices Heartbeats
    const sheetHeartbeats = new Map();
    for (let i = 0; i < sheetDevicesRows.length; i++) {
      const row = sheetDevicesRows[i];
      if (i === 0 && row[0] && row[0].toLowerCase().includes("device")) continue;
      if (row.length >= 6 && row[0]) {
        sheetHeartbeats.set(normalizeMachineKey(row[0]), row[5]);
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
      const friendlyName =
        deviceNameMap.get(upperKey) ||
        deviceNameMap.get(normalizeMachineKey(rawDeviceId)) ||
        rawDeviceId;
      const machineKey = normalizeMachineKey(friendlyName);
      if (HIDDEN_MACHINES.has(machineKey) || HIDDEN_MACHINES.has(normalizeMachineKey(rawDeviceId))) continue;
      const action = String(row[4] || "").trim();
      const status = String(row[5] || "OK").trim();
      const detail = String(row[6] || "-").trim();

      const lastSeenHb = sheetHeartbeats.get(normalizeMachineKey(rawDeviceId)) || sheetHeartbeats.get(machineKey) || "";
      const lastHeartbeatMs = (parseSheetDate(lastSeenHb) || new Date(0)).getTime();
      const heartbeatAlive = isHeartbeatAlive(lastSeenHb, 150 * 1000);
      const eventMs = (parseSheetDate(timeRaw) || new Date(0)).getTime();
      const latestActMs = Math.max(eventMs, lastHeartbeatMs);
      const autoExpired = isSessionAutoExpired(action, user, latestActMs, heartbeatAlive);
      const isInUse = action.toLowerCase() === "login" && !autoExpired;
      const isAlarm = status.toUpperCase() === "ALARM";

      mergedMachines.set(machineKey, {
        source: "v4",
        deviceId: rawDeviceId,
        machineName: friendlyName,
        user,
        action,
        status,
        detail,
        time: formatThaiTime(timeRaw),
        timestampMs: eventMs,
        lastHeartbeatMs,
        lastHeartbeatTime: lastSeenHb ? formatThaiTime(lastSeenHb) : "",
        battery: null,
        heartbeatAlive,
        autoExpired,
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
    v5ManualChecklist = {};
    if (fbDevicesObj && typeof fbDevicesObj === "object") {
      if (fbDevicesObj.__v5_checklist && typeof fbDevicesObj.__v5_checklist === "object") {
        v5ManualChecklist = fbDevicesObj.__v5_checklist;
      }

      Object.entries(fbDevicesObj).forEach(([key, dev]) => {
        if (key === "__v5_checklist") return;
        if (!dev || typeof dev !== "object") return;
        const deviceId = String(dev.deviceId || key).trim();
        const upperKey = deviceId.toUpperCase();
        const friendlyName =
          deviceNameMap.get(upperKey) ||
          deviceNameMap.get(normalizeMachineKey(deviceId)) ||
          dev.name ||
          deviceId;
        const machineKey = normalizeMachineKey(friendlyName);
        if (HIDDEN_MACHINES.has(machineKey) || HIDDEN_MACHINES.has(normalizeMachineKey(deviceId))) return;
        const action = dev.action || "Logout";
        const status = dev.status || "OK";
        const heartbeatAlive = isHeartbeatAlive(dev.lastHeartbeat || dev.lastSeen);
        const rawTime = dev.lastSeen || dev.lastHeartbeat || "";
        const rawHb = dev.lastHeartbeat || dev.lastSeen || "";
        const eventMs = (parseSheetDate(rawTime) || new Date(0)).getTime();
        const lastHeartbeatMs = (parseSheetDate(rawHb) || new Date(0)).getTime();
        const latestActMs = Math.max(eventMs, lastHeartbeatMs);
        const uname = dev.username || "-";
        const autoExpired = isSessionAutoExpired(action, uname, latestActMs, heartbeatAlive);
        const isInUse = action === "Login" && !autoExpired;
        const isAlarm = status === "ALARM";

        mergedMachines.set(machineKey, {
          source: "v5",
          deviceId,
          machineName: friendlyName,
          user: uname,
          action,
          status,
          detail: dev.detail || "-",
          time: formatThaiTime(rawTime),
          timestampMs: eventMs,
          lastHeartbeatMs,
          lastHeartbeatTime: rawHb ? formatThaiTime(rawHb) : "",
          battery: typeof dev.battery === "number" ? dev.battery : null,
          heartbeatAlive,
          autoExpired,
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
    renderV5Tracker();
    checkWatchedDeviceAlert(sheetHeartbeats);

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
  let stuckCount = 0;
  machinesData.forEach((d) => {
    if (d.isInUse) {
      activeCount++;
      if (!d.heartbeatAlive) stuckCount++;
    }
  });
  if (totalMachinesEl) totalMachinesEl.textContent = total;
  if (activeMachinesEl) activeMachinesEl.textContent = activeCount;

  const btnClearStuck = document.getElementById("clear-stuck-btn");
  const stuckCountEl = document.getElementById("stuck-count");
  if (stuckCountEl) stuckCountEl.textContent = stuckCount;
  if (btnClearStuck) {
    btnClearStuck.style.display = stuckCount > 0 ? "inline-flex" : "none";
  }
}

function getStatusInfo(data) {
  if (data.isAlarm) {
    return { class: "status-alarm", text: "🚨 Alarm" };
  }
  if (data.isInUse && !data.heartbeatAlive) {
    return {
      class: "status-in-use",
      text: data.source === "v5" ? "🟡 In Use (No Net · V5)" : "🟡 In Use (No Net)",
    };
  }
  if (data.isInUse) {
    return {
      class: "status-in-use",
      text: data.source === "v5" ? "🟢 In Use (Live · V5)" : "🟢 In Use (Live)",
    };
  }
  if (data.autoExpired) {
    return {
      class: "status-available",
      text: data.source === "v5" ? "⚪ Available (หมดเวลา · V5)" : "⚪ Available (หมดเวลา)",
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
    card.dataset.machineKey = normalizeMachineKey(data.machineName || data.deviceId);

    clone.querySelector(".machine-name").textContent = data.machineName;
    clone.querySelector(".status-badge").textContent = statusInfo.text;
    clone.querySelector(".user-name").textContent = data.user;
    clone.querySelector(".last-action-time").textContent = data.time;
    clone.querySelector(".action-detail").textContent = data.detail;

    const srcTag = data.source === "v5" ? "⚡ Firebase" : "☁️ Sheet";
    const battText = data.battery !== null ? `🔋 ${data.battery}% · ` : "";
    clone.querySelector(".action-type").textContent = `${battText}${srcTag} · ${data.action}`;

    const btnMsg = clone.querySelector(".btn-card-msg");
    const btnClear = clone.querySelector(".btn-card-clear");
    const btnUpdate = clone.querySelector(".btn-card-update");
    const btnShutdown = clone.querySelector(".btn-card-shutdown");

    if (btnMsg) {
      btnMsg.addEventListener("click", () => openSendMessageModal(data));
    }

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

// ─── V5 Rollout Tracker (Auto-detected + Manual Firebase Checklist) ───────────

function buildV5TrackerList() {
  const skipNorm = new Set(["TESTDEVICE999", "HOST", "UNKNOWN", "UNKNOWNPC", "ITCOMPUTER", ""]);
  const items = new Map();

  // 1. Registered notebooks from SessionLogs J:K
  registeredRegistry.forEach((info, normKey) => {
    if (skipNorm.has(normKey)) return;
    items.set(normKey, {
      key: safeFbKey(normKey),
      name: info.name,
      sub: [info.serial, info.model].filter(Boolean).join(" · ") || "ทะเบียนเครื่องกลาง",
      autoV5: false,
      manualChecked: false,
      updatedAt: null,
    });
  });

  // 2. All seen machines (V4 + V5) unified by normalizeMachineKey
  machinesData.forEach((m, normKey) => {
    const idNorm = normalizeMachineKey(m.deviceId);
    if (skipNorm.has(normKey) || skipNorm.has(idNorm)) return;

    const existing = items.get(normKey) || {
      key: safeFbKey(normKey),
      name: m.machineName || m.deviceId,
      sub: m.deviceId !== m.machineName ? m.deviceId : "พบในระบบ",
      autoV5: false,
      manualChecked: false,
      updatedAt: null,
    };

    if (m.source === "v5") {
      existing.autoV5 = true;
      existing.sub = `⚡ ออนไลน์ V5 ล่าสุด: ${m.time}`;
    }
    items.set(normKey, existing);
  });

  // 3. Overlay manual checklist from Firebase devices/__v5_checklist
  Object.entries(v5ManualChecklist || {}).forEach(([fbKey, entry]) => {
    if (!entry || typeof entry !== "object") return;
    const normKey = normalizeMachineKey(entry.name || fbKey);
    if (skipNorm.has(normKey)) return;

    const existing = items.get(normKey) || {
      key: fbKey,
      name: entry.name || fbKey,
      sub: "เพิ่มเองโดย Admin",
      autoV5: false,
      manualChecked: false,
      updatedAt: null,
    };
    existing.key = fbKey;
    existing.manualChecked = Boolean(entry.checked);
    existing.updatedAt = entry.updatedAt || null;
    items.set(normKey, existing);
  });

  return Array.from(items.values()).sort((a, b) => {
    const aDone = a.autoV5 || a.manualChecked;
    const bDone = b.autoV5 || b.manualChecked;
    if (aDone !== bDone) return aDone ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
}

async function toggleV5ManualCheck(item) {
  const nextChecked = !item.manualChecked;
  const entry = {
    name: item.name,
    checked: nextChecked,
    updatedAt: new Date().toISOString(),
  };
  v5ManualChecklist[item.key] = entry;
  renderV5Tracker();

  try {
    await fbFetch(`devices/__v5_checklist/${item.key}.json`, {
      method: "PUT",
      body: JSON.stringify(entry),
    });
    showToast(
      nextChecked
        ? `✅ ติ๊กอัปเดต V5 เครื่อง ${item.name} แล้ว`
        : `ยกเลิกการติ๊กเครื่อง ${item.name} แล้ว`,
      nextChecked ? "success" : "info"
    );
  } catch {
    showToast("ไม่สามารถบันทึกลง Firebase ได้", "error");
  }
}

function renderV5Tracker() {
  const list = buildV5TrackerList();
  const total = list.length;
  const doneCount = list.filter((i) => i.autoV5 || i.manualChecked).length;
  const pct = total > 0 ? Math.round((doneCount / total) * 100) : 0;

  const pillEl = document.getElementById("v5-progress-pill");
  const summaryEl = document.getElementById("v5-summary-text");
  const barEl = document.getElementById("v5-progress-bar");
  const bodyEl = document.getElementById("v5-checklist-body");

  if (pillEl) pillEl.textContent = `${doneCount}/${total}`;
  if (summaryEl) summaryEl.textContent = `อัปเดตเป็น V5 แล้ว ${doneCount} / ${total} เครื่อง (${pct}%)`;
  if (barEl) barEl.style.width = `${pct}%`;

  if (!bodyEl) return;

  const visible = list.filter((i) => {
    const isDone = i.autoV5 || i.manualChecked;
    if (v5ModalFilter === "done") return isDone;
    if (v5ModalFilter === "pending") return !isDone;
    return true;
  });

  if (visible.length === 0) {
    bodyEl.innerHTML = `<div class="log-item" style="text-align:center;">ไม่มีรายการในหมวดนี้</div>`;
    return;
  }

  bodyEl.innerHTML = "";
  visible.forEach((item) => {
    const isDone = item.autoV5 || item.manualChecked;
    const row = document.createElement("div");
    row.className = `v5-row ${isDone ? "is-done" : ""}`;

    let tagHtml = `<span class="v5-tag pending">รออัปเดต</span>`;
    if (item.autoV5) {
      tagHtml = `<span class="v5-tag auto">⚡ Auto V5</span>`;
    } else if (item.manualChecked) {
      tagHtml = `<span class="v5-tag manual">✅ ลงมือแล้ว</span>`;
    }

    const subText =
      !item.autoV5 && item.manualChecked && item.updatedAt
        ? `ติ๊กเมื่อ ${formatThaiTime(item.updatedAt)}`
        : item.sub;

    row.innerHTML = `
      <div class="v5-row-left">
        <button type="button" class="v5-check-btn ${isDone ? "checked" : ""}" title="${item.autoV5 ? "ตรวจพบ V5 อัตโนมัติ" : "คลิกเพื่อติ๊ก/ยกเลิก"}">
          ${isDone ? "✓" : ""}
        </button>
        <div class="v5-row-info">
          <strong>${escapeHtml(item.name)}</strong>
          <small>${escapeHtml(subText)}</small>
        </div>
      </div>
      ${tagHtml}
    `;

    const checkBtn = row.querySelector(".v5-check-btn");
    checkBtn.addEventListener("click", () => {
      if (item.autoV5 && !item.manualChecked) {
        showToast(`เครื่อง ${item.name} ออนไลน์ด้วย V5 จริงอยู่แล้วครับ`, "info");
        return;
      }
      toggleV5ManualCheck(item);
    });

    bodyEl.appendChild(row);
  });
}

// ─── Watched Device Alert (LENOVO-04) ─────────────────────────────────────────

function playWatchAlertSound() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const notes = [880, 1174.66, 1318.51];
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.001, ctx.currentTime + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + idx * 0.14 + 0.03);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.14 + 0.22);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.14);
      osc.stop(ctx.currentTime + idx * 0.14 + 0.24);
    });
  } catch {
    // Ignore browser autoplay restrictions
  }
}

function showWatchAlertModal(target, latestMs) {
  const modal = document.getElementById("watch-alert-modal");
  if (!modal) return;

  lastWatchAlertEventMs = latestMs;

  const isOnlineNow = Boolean(target.heartbeatAlive);
  const srcText = target.source === "v5" ? "⚡ Firebase (V5 Realtime)" : "☁️ Google Sheets (V4)";
  const timeText =
    target.lastHeartbeatMs && target.lastHeartbeatMs > (target.timestampMs || 0)
      ? `${target.lastHeartbeatTime} (Heartbeat)`
      : target.time || "-";

  const titleEl = document.getElementById("watch-alert-title");
  const subEl = document.getElementById("watch-alert-subtitle");
  const nameEl = document.getElementById("watch-dev-name");
  const srcEl = document.getElementById("watch-dev-source");
  const userEl = document.getElementById("watch-dev-user");
  const actionEl = document.getElementById("watch-dev-action");
  const timeEl = document.getElementById("watch-dev-time");
  const detailEl = document.getElementById("watch-dev-detail");

  if (titleEl) titleEl.textContent = `🚨 ตรวจพบเครื่อง ${target.machineName || WATCH_TARGET_LABEL} โผล่มาแล้ว!`;
  if (subEl) {
    subEl.textContent = isOnlineNow
      ? "เครื่องกำลังออนไลน์อยู่ในขณะนี้!"
      : "พบประวัติการใช้งานหรือสัญญาณใหม่จากเครื่องที่เฝ้าระวัง";
  }
  if (nameEl) nameEl.textContent = target.machineName || WATCH_TARGET_LABEL;
  if (srcEl) srcEl.textContent = srcText;
  if (userEl) userEl.textContent = target.user || "-";
  if (actionEl) {
    actionEl.textContent = `${target.action || "-"}${isOnlineNow ? " (🟢 Online)" : ""}`;
  }
  if (timeEl) timeEl.textContent = timeText;
  if (detailEl) detailEl.textContent = target.detail || "-";

  modal.style.display = "flex";
  setTimeout(() => modal.classList.add("active"), 10);
  playWatchAlertSound();
}

function checkWatchedDeviceAlert(sheetHeartbeats) {
  const pill = document.getElementById("watch-status-pill");
  let target = machinesData.get(WATCH_TARGET_KEY);

  // Also check if LENOVO-04 appeared ONLY in sheetHeartbeats (Devices tab) without a SessionLog row
  const hbRaw = sheetHeartbeats ? sheetHeartbeats.get(WATCH_TARGET_KEY) : "";
  const hbMs = hbRaw ? (parseSheetDate(hbRaw) || new Date(0)).getTime() : 0;

  if (!target && hbMs > WATCH_BASELINE_MS) {
    target = {
      source: "v4",
      deviceId: WATCH_TARGET_LABEL,
      machineName: WATCH_TARGET_LABEL,
      user: "-",
      action: "Heartbeat",
      detail: "พบสัญญาณเชื่อมต่อจากแท็บ Devices",
      time: formatThaiTime(hbRaw),
      timestampMs: hbMs,
      lastHeartbeatMs: hbMs,
      lastHeartbeatTime: formatThaiTime(hbRaw),
      heartbeatAlive: isHeartbeatAlive(hbRaw, 150 * 1000),
    };
  }

  if (!target) {
    if (pill) pill.classList.remove("detected");
    return;
  }

  const latestMs = Math.max(target.timestampMs || 0, target.lastHeartbeatMs || 0, hbMs);
  const detected = latestMs > WATCH_BASELINE_MS || Boolean(target.heartbeatAlive);

  if (pill) {
    pill.classList.toggle("detected", detected);
    const labelSpan = pill.querySelector("span:last-child");
    if (labelSpan) {
      labelSpan.textContent = detected
        ? `🚨 พบสัญญาณ: ${WATCH_TARGET_LABEL}!`
        : `เฝ้าระวัง: ${WATCH_TARGET_LABEL}`;
    }
  }

  if (!detected) return;

  const ackedMs = parseInt(localStorage.getItem(WATCH_ACK_STORAGE_KEY) || "0", 10);
  const modal = document.getElementById("watch-alert-modal");
  const isAlreadyOpen = modal && modal.style.display === "flex";

  if (latestMs > ackedMs && !isAlreadyOpen) {
    showWatchAlertModal(target, latestMs);
  }
}
