// ============================================================
// Kiosk Monitor V5 — iOS Scriptable Home Screen Widget
// Dual-Source (Firebase V5 + Google Sheets V4 Devices)
// Includes LENOVO-04 Watch Alert Mode (Red Alert Banner)
// ============================================================

const FIREBASE_DEVICES_URL =
  "https://cds-notebook-kiosk-default-rtdb.asia-southeast1.firebasedatabase.app/devices.json";
const SHEET_DEVICES_CSV_URL =
  "https://docs.google.com/spreadsheets/d/1HLZrbQWCaO_DngdbLmA87yklixChyjj1aK3FbbjksXU/gviz/tq?tqx=out:csv&sheet=Devices";
const DASHBOARD_URL = "https://goragodyen-hub.github.io/NBService/";

// Watched Device: LENOVO-04 (Last known: 05/11/2026 16:02:13 +07:00)
const WATCH_KEY = "LENOVO4";
const WATCH_BASELINE_MS = new Date("2026-11-05T16:05:00+07:00").getTime();
const SKIP_KEYS = new Set(["TESTDEVICE999", "HOST", "UNKNOWN", "UNKNOWNPC", "ITCOMPUTER", ""]);
const ADMIN_USERS = new Set(["goragod.yen", "phichawat.koe", "admin"]);

function getSessionTimeoutMs(username) {
  const u = String(username || "").trim().toLowerCase();
  if (u === "guest") return 3 * 60 * 60 * 1000;
  if (ADMIN_USERS.has(u)) return 8 * 60 * 60 * 1000;
  return 4 * 60 * 60 * 1000;
}

function isSameDay(tsMs) {
  if (!tsMs) return false;
  const a = new Date(tsMs);
  const b = new Date();
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function isSessionAutoExpired(action, username, tsMs, alive) {
  if (String(action || "").toLowerCase() !== "login") return false;
  if (alive) return false;
  if (!tsMs || !isSameDay(tsMs)) return true;
  return Date.now() - tsMs > getSessionTimeoutMs(username);
}

function normalizeKey(raw) {
  return String(raw || "")
    .trim()
    .toUpperCase()
    .replace(/[\s_-]+/g, "")
    .replace(/([A-Z]+)0+(\d+)$/, "$1$2");
}

function parseDateSafe(str) {
  if (!str) return null;
  const iso = new Date(str);
  if (!isNaN(iso.getTime())) return iso;
  const p = String(str).split(/[\s/:,]+/);
  if (p.length >= 6) {
    let y = parseInt(p[2], 10);
    if (y > 2400) y -= 543;
    const d = new Date(y, parseInt(p[1], 10) - 1, parseInt(p[0], 10), parseInt(p[3], 10), parseInt(p[4], 10), parseInt(p[5], 10));
    if (!isNaN(d.getTime())) return d;
  }
  return null;
}

function parseCsvLine(line) {
  const out = [];
  let cur = "";
  let inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQ && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQ = !inQ;
      }
    } else if (ch === "," && !inQ) {
      out.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

async function fetchData() {
  const machines = new Map();

  // 1. Fetch V4 Google Sheets (Devices tab — lightweight)
  try {
    const req = new Request(`${SHEET_DEVICES_CSV_URL}&_cb=${Date.now()}`);
    req.timeoutInterval = 8;
    const csvText = await req.loadString();
    const lines = csvText.split(/\r?\n/).filter((l) => l.trim().length > 0);
    for (let i = 0; i < lines.length; i++) {
      const cols = parseCsvLine(lines[i]);
      if (cols.length < 6) continue;
      const devId = String(cols[0] || "").trim();
      if (i === 0 && devId.toLowerCase().includes("device")) continue;
      const norm = normalizeKey(devId);
      if (SKIP_KEYS.has(norm)) continue;

      const action = String(cols[3] || "Logout").trim();
      const status = String(cols[4] || "OK").trim();
      const timeStr = String(cols[5] || "").trim();
      const user = String(cols[6] || "-").trim();
      const d = parseDateSafe(timeStr);
      const tsMs = d ? d.getTime() : 0;
      const alive = tsMs > 0 && Date.now() - tsMs <= 150 * 1000;

      const autoExpired = isSessionAutoExpired(action, user, tsMs, alive);
      machines.set(norm, {
        name: devId,
        user,
        action,
        isInUse: action.toLowerCase() === "login" && !autoExpired,
        isAlarm: status.toUpperCase() === "ALARM",
        alive,
        battery: null,
        source: "V4",
        tsMs,
      });
    }
  } catch (e) {
    // Ignore V4 error and continue with V5
  }

  // 2. Fetch V5 Firebase RTDB (takes priority)
  try {
    const req = new Request(FIREBASE_DEVICES_URL);
    req.timeoutInterval = 8;
    const fb = await req.loadJSON();
    if (fb && typeof fb === "object") {
      for (const [key, dev] of Object.entries(fb)) {
        if (key === "__v5_checklist" || !dev || typeof dev !== "object") continue;
        const devId = String(dev.deviceId || key).trim();
        const norm = normalizeKey(devId);
        if (SKIP_KEYS.has(norm)) continue;

        const action = dev.action || "Logout";
        const status = dev.status || "OK";
        const rawTime = dev.lastHeartbeat || dev.lastSeen || "";
        const d = parseDateSafe(rawTime);
        const tsMs = d ? d.getTime() : 0;
        const alive = tsMs > 0 && Date.now() - tsMs <= 180 * 1000;

        const uname = dev.username || "-";
        const autoExpired = isSessionAutoExpired(action, uname, tsMs, alive);
        machines.set(norm, {
          name: dev.name || devId,
          user: uname,
          action,
          isInUse: action === "Login" && !autoExpired,
          isAlarm: status === "ALARM",
          alive,
          battery: typeof dev.battery === "number" ? dev.battery : null,
          source: "V5",
          tsMs,
        });
      }
    }
  } catch (e) {
    // Ignore V5 error
  }

  return Array.from(machines.values());
}

function formatTimeShort(date) {
  const df = new DateFormatter();
  df.dateFormat = "HH:mm";
  return df.string(date);
}

async function buildWidget() {
  const list = await fetchData();
  const total = list.length;
  const inUseList = list.filter((m) => m.isInUse);
  const inUseCount = inUseList.length;

  // Check LENOVO-04 status
  const dev04 = list.find((m) => normalizeKey(m.name) === WATCH_KEY);
  const found04 = Boolean(dev04 && (dev04.tsMs > WATCH_BASELINE_MS || dev04.alive));

  const w = new ListWidget();
  w.url = DASHBOARD_URL;
  w.setPadding(14, 15, 14, 15);

  // Refresh every 5 minutes
  const nextRefresh = new Date(Date.now() + 5 * 60 * 1000);
  w.refreshAfterDate = nextRefresh;

  // Background Gradient (Red Alert if LENOVO-04 detected, else Royal Blue Clay)
  const bg = new LinearGradient();
  if (found04) {
    bg.colors = [new Color("#991B1B"), new Color("#DC2626"), new Color("#EF4444")];
  } else {
    bg.colors = [new Color("#172E6E"), new Color("#2D54B8"), new Color("#3B82F6")];
  }
  bg.locations = [0, 0.55, 1];
  bg.startPoint = new Point(0, 0);
  bg.endPoint = new Point(1, 1);
  w.backgroundGradient = bg;

  const isMedium = config.widgetFamily === "medium" || config.widgetFamily === "large";

  // Header
  const header = w.addStack();
  header.centerAlignContent();
  const title = header.addText(found04 ? "🚨 พบ LENOVO-04!" : "👑 Kiosk Monitor");
  title.font = Font.boldSystemFont(isMedium ? 14 : 13);
  title.textColor = Color.white();

  header.addSpacer();
  const timeTxt = header.addText(formatTimeShort(new Date()));
  timeTxt.font = Font.mediumSystemFont(11);
  timeTxt.textColor = new Color("#DBEAFE", 0.9);

  w.addSpacer(8);

  if (isMedium) {
    // Medium layout: Left = Stats + 04 Watch, Right = Active/Recent List
    const body = w.addStack();
    body.layoutHorizontally();
    body.spacing = 12;

    const left = body.addStack();
    left.layoutVertically();
    left.size = new Size(125, 0);

    const numRow = left.addStack();
    numRow.bottomAlignContent();
    const bigNum = numRow.addText(`${inUseCount}`);
    bigNum.font = Font.heavySystemFont(34);
    bigNum.textColor = Color.white();

    const slash = numRow.addText(` / ${total}`);
    slash.font = Font.semiboldSystemFont(15);
    slash.textColor = new Color("#BFDBFE");

    const subLbl = left.addText("กำลังใช้งาน (In Use)");
    subLbl.font = Font.mediumSystemFont(11);
    subLbl.textColor = new Color("#E0E7FF");

    left.addSpacer(8);

    const pill = left.addStack();
    pill.backgroundColor = found04 ? new Color("#FEF08A") : new Color("#FFFFFF", 0.16);
    pill.cornerRadius = 8;
    pill.setPadding(4, 8, 4, 8);
    const pillTxt = pill.addText(
      found04 ? `04: ${dev04.user || "ออนไลน์"}` : "👁️ 04: ยังไม่พบ"
    );
    pillTxt.font = Font.boldSystemFont(10);
    pillTxt.textColor = found04 ? new Color("#991B1B") : Color.white();
    pillTxt.lineLimit = 1;

    // Right Column: Up to 4 machines (In Use first, then most recent)
    const right = body.addStack();
    right.layoutVertically();
    right.spacing = 4;

    const sorted = [...list].sort((a, b) => {
      if (a.isInUse !== b.isInUse) return a.isInUse ? -1 : 1;
      return b.tsMs - a.tsMs;
    });

    const topItems = sorted.slice(0, 4);
    for (const m of topItems) {
      const row = right.addStack();
      row.centerAlignContent();
      const dot = m.isInUse ? (m.alive ? "🟢" : "🟡") : m.alive ? "🔵" : "⚪";
      const batt = m.battery !== null ? ` ${m.battery}%` : "";
      const line = row.addText(`${dot} ${m.name}`);
      line.font = Font.boldSystemFont(11);
      line.textColor = Color.white();
      line.lineLimit = 1;

      row.addSpacer(4);
      const uTxt = row.addText(`${m.isInUse ? m.user : m.source}${batt}`);
      uTxt.font = Font.regularSystemFont(10);
      uTxt.textColor = new Color("#DBEAFE");
      uTxt.lineLimit = 1;
    }
  } else {
    // Small layout
    const numRow = w.addStack();
    numRow.bottomAlignContent();
    const bigNum = numRow.addText(`${inUseCount}`);
    bigNum.font = Font.heavySystemFont(36);
    bigNum.textColor = Color.white();

    const slash = numRow.addText(` / ${total}`);
    slash.font = Font.semiboldSystemFont(16);
    slash.textColor = new Color("#BFDBFE");

    const subLbl = w.addText("กำลังใช้งาน (In Use)");
    subLbl.font = Font.mediumSystemFont(11);
    subLbl.textColor = new Color("#E0E7FF");

    w.addSpacer();

    const pill = w.addStack();
    pill.backgroundColor = found04 ? new Color("#FEF08A") : new Color("#FFFFFF", 0.16);
    pill.cornerRadius = 8;
    pill.setPadding(4, 8, 4, 8);
    const pillTxt = pill.addText(
      found04 ? `🚨 04: ${dev04.user || "ออนไลน์"}` : "👁️ 04: ยังไม่พบ"
    );
    pillTxt.font = Font.boldSystemFont(10);
    pillTxt.textColor = found04 ? new Color("#991B1B") : Color.white();
    pillTxt.lineLimit = 1;
  }

  return w;
}

async function main() {
  const widget = await buildWidget();
  if (config.runsInWidget) {
    Script.setWidget(widget);
  } else {
    await widget.presentMedium();
  }
  Script.complete();
}

main();
