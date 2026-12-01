const themeToggle = document.getElementById('themeToggle');
const logoutBtn = document.getElementById('logoutBtn');
const searchInput = document.getElementById('searchInput');
const sessionTimerBadge = document.getElementById('sessionTimerBadge');
const activeSessionBanner = document.getElementById('activeSessionBanner');
const notebooksGrid = document.getElementById('notebooksGrid');
const logsTableBody = document.getElementById('logsTableBody');
const usersTableBody = document.getElementById('usersTableBody');
const toastEl = document.getElementById('toast');

const viewButtons = document.querySelectorAll('.pill[data-view]');
const viewNotebooks = document.getElementById('viewNotebooks');
const viewLogs = document.getElementById('viewLogs');
const viewAdmin = document.getElementById('viewAdmin');
const adminTabBtn = document.getElementById('adminTabBtn');
const sectionHeading = document.getElementById('sectionHeading');
const miniFilters = document.querySelectorAll('.mini-filter');

const checkinModal = document.getElementById('checkinModal');
const checkinForm = document.getElementById('checkinForm');
const checkinNotebookId = document.getElementById('checkinNotebookId');
const checkinAssetLabel = document.getElementById('checkinAssetLabel');
const checkinModelLabel = document.getElementById('checkinModelLabel');
const checkinPurpose = document.getElementById('checkinPurpose');
const checkinTimeNotice = document.getElementById('checkinTimeNotice');

let currentUser = null;
let sessionExpiresAt = null;
let isUnlimited = false;
let currentActiveSession = null;
let allNotebooks = [];
let activeView = 'notebooks';
let activeStatusFilter = 'all';
let countdownInterval = null;
let searchTimer = null;
let toastTimer = null;

// Theme
function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('corpnb-theme', theme);
  themeToggle.textContent = theme === 'dark' ? '☀️' : '🌙';
}

applyTheme(localStorage.getItem('corpnb-theme') || 'light');

themeToggle.addEventListener('click', () => {
  const current = document.documentElement.getAttribute('data-theme');
  applyTheme(current === 'dark' ? 'light' : 'dark');
});

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatDate(isoStr) {
  if (!isoStr) return '—';
  const d = new Date(isoStr.includes('T') ? isoStr : isoStr.replace(' ', 'T') + 'Z');
  if (Number.isNaN(d.getTime())) return isoStr;
  return new Intl.DateTimeFormat('th-TH', {
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(d);
}

function formatRemaining(ms) {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const h = String(Math.floor(totalSec / 3600)).padStart(2, '0');
  const m = String(Math.floor((totalSec % 3600) / 60)).padStart(2, '0');
  const s = String(totalSec % 60).padStart(2, '0');
  return `${h}:${m}:${s}`;
}

function showToast(message) {
  toastEl.textContent = message;
  toastEl.classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.add('hidden'), 2800);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });

  if (res.status === 401) {
    window.location.href = '/?expired=1';
    throw new Error('Unauthorized');
  }

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || 'เกิดข้อผิดพลาด');
  }
  return data;
}

// Live Countdown Timer for 4-hour User Limit vs Unlimited Admin
function startSessionClock() {
  if (countdownInterval) clearInterval(countdownInterval);

  if (isUnlimited || !sessionExpiresAt) {
    sessionTimerBadge.textContent = '∞ ADMIN UNLIMITED';
    sessionTimerBadge.className = 'nb-timer-cell nb-bg-lime';
    document.getElementById('activeClockText').textContent = '∞ ไม่จำกัดเวลา (ADMIN)';
    return;
  }

  const expiryMs = Date.parse(sessionExpiresAt);

  const tick = () => {
    const remaining = expiryMs - Date.now();
    if (remaining <= 0) {
      clearInterval(countdownInterval);
      fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }).finally(() => {
        window.location.href = '/?expired=1';
      });
      return;
    }

    const formatted = formatRemaining(remaining);
    sessionTimerBadge.textContent = `⏱ เหลือ ${formatted}`;
    document.getElementById('activeClockText').textContent = `⏱ เหลือเวลา ${formatted}`;

    if (remaining < 15 * 60 * 1000) {
      sessionTimerBadge.className = 'nb-timer-cell nb-timer-danger';
    } else {
      sessionTimerBadge.className = 'nb-timer-cell nb-bg-pink';
    }
  };

  tick();
  countdownInterval = setInterval(tick, 1000);
}

async function init() {
  try {
    const data = await apiFetch('/api/auth/me');
    currentUser = data.user;
    sessionExpiresAt = data.session_expires_at;
    isUnlimited = Boolean(data.is_unlimited);

    document.getElementById('userName').textContent = `${currentUser.employee_id} · ${currentUser.full_name}`;
    document.getElementById('userMetaSub').textContent = `${currentUser.department} (${currentUser.role.toUpperCase()})`;
    document.getElementById('userAvatar').textContent = currentUser.full_name.charAt(0).toUpperCase();

    const roleBadge = document.getElementById('roleBadge');
    const policyRoleTag = document.getElementById('policyRoleTag');
    const policyCodeBody = document.getElementById('policyCodeBody');

    if (currentUser.role === 'admin') {
      roleBadge.textContent = 'ADMIN ACCESS // UNLIMITED ∞';
      roleBadge.className = 'nb-badge nb-bg-lime';
      adminTabBtn.classList.remove('hidden');
      policyRoleTag.textContent = 'ADMIN';
      policyCodeBody.textContent = `role: "ADMIN"\ntimeLimit: "UNLIMITED ∞"\nprivileges: [\n  "MANAGE_FLEET",\n  "FORCE_CHECKOUT",\n  "ALL_LOGS",\n  "MANAGE_ROLES"\n]`;
    } else {
      roleBadge.textContent = 'EMPLOYEE ACCESS // 4 HRS LIMIT';
      roleBadge.className = 'nb-badge nb-bg-purple';
      policyRoleTag.textContent = 'USER (4H)';
      policyCodeBody.textContent = `role: "USER"\ntimeLimit: "4 HOURS / LOGIN"\nexpiresAt: "${formatDate(sessionExpiresAt)}"\nautoRelease: true`;
    }

    startSessionClock();
    await refreshAll();
  } catch {
    // Handled by 401 redirect
  }
}

async function refreshAll() {
  const q = searchInput.value.trim();
  const [nbRes, myRes] = await Promise.all([
    apiFetch(q ? `/api/notebooks?q=${encodeURIComponent(q)}` : '/api/notebooks'),
    apiFetch('/api/notebooks/my-session'),
  ]);

  allNotebooks = nbRes.notebooks;
  currentActiveSession = myRes.session;

  renderStats();
  renderActiveBanner();
  renderNotebooks();

  if (activeView === 'logs') {
    await loadLogs();
  } else if (activeView === 'admin' && currentUser.role === 'admin') {
    await loadAdminUsers();
  }
}

function renderStats() {
  const total = allNotebooks.length;
  const avail = allNotebooks.filter((n) => n.status === 'available').length;
  const inUse = allNotebooks.filter((n) => n.status === 'in_use').length;
  const maint = allNotebooks.filter((n) => n.status === 'maintenance').length;

  document.getElementById('statTotal').textContent = total;
  document.getElementById('statAvailable').textContent = avail;
  document.getElementById('statInUse').textContent = inUse;
  document.getElementById('statMaint').textContent = maint;
}

function renderActiveBanner() {
  if (!currentActiveSession) {
    activeSessionBanner.classList.add('hidden');
    return;
  }

  activeSessionBanner.classList.remove('hidden');
  document.getElementById('activeAssetTitle').textContent =
    `${currentActiveSession.asset_tag} — ${currentActiveSession.model}`;
  document.getElementById('activeSessionMeta').textContent =
    `เริ่มใช้งาน: ${formatDate(currentActiveSession.checked_in_at)} | วัตถุประสงค์: ${currentActiveSession.purpose}`;
}

function renderNotebooks() {
  const visible =
    activeStatusFilter === 'all'
      ? allNotebooks
      : allNotebooks.filter((n) => n.status === activeStatusFilter);

  if (visible.length === 0) {
    notebooksGrid.innerHTML = `
      <div class="empty-state" style="grid-column: 1 / -1;">
        <div class="empty-icon">💻</div>
        <h2>ไม่พบเครื่อง Notebook ตามเงื่อนไขที่เลือก</h2>
        <p>ลองเปลี่ยนตัวกรองสถานะหรือคำค้นหาดูนะครับ</p>
      </div>
    `;
    return;
  }

  const isAdmin = currentUser.role === 'admin';

  notebooksGrid.innerHTML = visible
    .map((nb) => {
      const statusMap = {
        available: { label: '🟢 ว่าง (AVAILABLE)', cardClass: 'color-default' },
        in_use: { label: '🟣 กำลังใช้งาน', cardClass: 'color-lavender' },
        maintenance: { label: '🟡 ส่งซ่อม', cardClass: 'color-amber' },
      };
      const st = statusMap[nb.status] || statusMap.available;
      const isMine = nb.active_user_id === currentUser.id;

      let usageInfo = '';
      if (nb.status === 'in_use') {
        const expText = nb.active_expires_at
          ? `หมดเวลา: ${formatDate(nb.active_expires_at)}`
          : '∞ ADMIN UNLIMITED';
        usageInfo = `
          <div class="nb-holder-box">
            <strong>👤 ${escapeHtml(nb.active_employee_id)} · ${escapeHtml(nb.active_user_name)}</strong>
            <small>${escapeHtml(nb.active_department)} | ${escapeHtml(expText)}</small>
            <small>งาน: ${escapeHtml(nb.active_purpose || '-')}</small>
          </div>
        `;
      }

      let actionBtns = '';
      if (nb.status === 'available') {
        actionBtns = `<button type="button" class="nb-btn nb-btn-lime btn-sm checkin-btn" data-id="${nb.id}">เข้าใช้งานเครื่อง -&gt;</button>`;
      } else if (nb.status === 'in_use' && isMine) {
        actionBtns = `<button type="button" class="nb-btn nb-btn-pink btn-sm checkout-btn" data-id="${nb.id}">คืนเครื่องของฉัน -&gt;</button>`;
      } else if (nb.status === 'in_use' && isAdmin) {
        actionBtns = `<button type="button" class="nb-btn nb-btn-pink btn-sm checkout-btn" data-id="${nb.id}">FORCE CHECK-OUT</button>`;
      }

      let adminControls = '';
      if (isAdmin && nb.status !== 'in_use') {
        const nextStatus = nb.status === 'maintenance' ? 'available' : 'maintenance';
        const toggleLabel = nb.status === 'maintenance' ? 'เปิดใช้งาน' : 'ส่งซ่อม';
        adminControls = `
          <div class="nb-admin-mini">
            <button type="button" class="note-action-btn maint-btn" data-id="${nb.id}" data-next="${nextStatus}">${toggleLabel}</button>
            <button type="button" class="note-action-btn delete del-nb-btn" data-id="${nb.id}" title="ลบเครื่อง">🗑</button>
          </div>
        `;
      }

      return `
        <article class="note-card ${st.cardClass}">
          <div>
            <div class="note-card-head">
              <span class="nb-asset-tag">${escapeHtml(nb.asset_tag)}</span>
              <span class="pin-tag">${st.label}</span>
            </div>
            <h3 class="note-title">${escapeHtml(nb.model)}</h3>
            <p class="nb-spec-line">SN: ${escapeHtml(nb.serial_number)}</p>
            <p class="nb-spec-line">${escapeHtml(nb.specs || 'Standard Enterprise Spec')}</p>
            ${usageInfo}
          </div>
          <div class="note-footer">
            <div class="nb-card-cta-wrap">
              ${actionBtns}
              ${adminControls}
            </div>
          </div>
        </article>
      `;
    })
    .join('');
}

async function loadLogs() {
  const q = searchInput.value.trim();
  const { logs } = await apiFetch(
    q ? `/api/notebooks/logs?q=${encodeURIComponent(q)}` : '/api/notebooks/logs'
  );

  if (logs.length === 0) {
    logsTableBody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:24px;">ยังไม่มีประวัติการใช้งาน</td></tr>`;
    return;
  }

  const statusLabels = {
    active: '<span class="log-badge bg-lime">ACTIVE</span>',
    completed: '<span class="log-badge bg-white">COMPLETED</span>',
    expired: '<span class="log-badge bg-pink">EXPIRED (4H)</span>',
    forced_out: '<span class="log-badge bg-purple">FORCED OUT</span>',
  };

  logsTableBody.innerHTML = logs
    .map(
      (l) => `
      <tr>
        <td><strong>${escapeHtml(l.asset_tag)}</strong><br/><small>${escapeHtml(l.model)}</small></td>
        <td><strong>${escapeHtml(l.employee_id)}</strong><br/>${escapeHtml(l.full_name)}</td>
        <td>${escapeHtml(l.department)}</td>
        <td>${escapeHtml(l.purpose || '-')}</td>
        <td>${escapeHtml(formatDate(l.checked_in_at))}</td>
        <td>${escapeHtml(formatDate(l.checked_out_at))}</td>
        <td>${statusLabels[l.status] || escapeHtml(l.status)}</td>
      </tr>
    `
    )
    .join('');
}

async function loadAdminUsers() {
  const { users } = await apiFetch('/api/admin/users');
  usersTableBody.innerHTML = users
    .map((u) => {
      const isSelf = u.id === currentUser.id;
      const nextRole = u.role === 'admin' ? 'user' : 'admin';
      return `
        <tr>
          <td><strong>${escapeHtml(u.employee_id)}</strong></td>
          <td>${escapeHtml(u.full_name)}<br/><small>${escapeHtml(u.email)}</small></td>
          <td><span class="log-badge ${u.role === 'admin' ? 'bg-lime' : 'bg-white'}">${u.role === 'admin' ? 'ADMIN ∞' : 'USER 4H'}</span></td>
          <td>
            ${
              isSelf
                ? '<small>บัญชีของคุณ</small>'
                : `<button type="button" class="note-action-btn role-toggle-btn" data-id="${u.id}" data-role="${nextRole}">เปลี่ยนเป็น ${nextRole.toUpperCase()}</button>`
            }
          </td>
        </tr>
      `;
    })
    .join('');
}

// View switching
viewButtons.forEach((btn) => {
  btn.addEventListener('click', async () => {
    activeView = btn.dataset.view;
    viewButtons.forEach((b) => b.classList.toggle('active', b === btn));

    viewNotebooks.classList.toggle('hidden', activeView !== 'notebooks');
    viewLogs.classList.toggle('hidden', activeView !== 'logs');
    viewAdmin.classList.toggle('hidden', activeView !== 'admin');

    const titles = {
      notebooks: 'ORG NOTEBOOKS',
      logs: 'USAGE AUDIT LOGS',
      admin: 'ADMIN MANAGEMENT',
    };
    sectionHeading.textContent = titles[activeView] || 'ORG NOTEBOOKS';

    if (activeView === 'logs') await loadLogs();
    if (activeView === 'admin' && currentUser.role === 'admin') await loadAdminUsers();
  });
});

// Status filter
miniFilters.forEach((btn) => {
  btn.addEventListener('click', () => {
    activeStatusFilter = btn.dataset.status;
    miniFilters.forEach((b) => b.classList.toggle('active', b === btn));
    renderNotebooks();
  });
});

// Check-in Modal
function openCheckinModal(nb) {
  checkinNotebookId.value = nb.id;
  checkinAssetLabel.textContent = nb.asset_tag;
  checkinModelLabel.textContent = `${nb.model} (${nb.serial_number})`;
  checkinPurpose.value = '';
  checkinTimeNotice.textContent = isUnlimited
    ? '∞ สิทธิ์ ADMIN: ใช้งานได้ไม่จำกัดเวลา'
    : `⏱ สิทธิ์ USER ทั่วไป: ใช้งานได้จนถึง ${formatDate(sessionExpiresAt)} (ครบ 4 ชม. จะคืนเครื่องอัตโนมัติ)`;
  checkinModal.classList.remove('hidden');
  checkinPurpose.focus();
}

function closeCheckinModal() {
  checkinModal.classList.add('hidden');
}

document.getElementById('closeCheckinModal').addEventListener('click', closeCheckinModal);
document.getElementById('cancelCheckinBtn').addEventListener('click', closeCheckinModal);
checkinModal.addEventListener('click', (e) => {
  if (e.target === checkinModal) closeCheckinModal();
});

checkinForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const id = Number(checkinNotebookId.value);
  const purpose = checkinPurpose.value.trim();

  try {
    const res = await apiFetch(`/api/notebooks/${id}/checkin`, {
      method: 'POST',
      body: JSON.stringify({ purpose }),
    });
    closeCheckinModal();
    showToast(res.message);
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
});

// Active banner check-out button
document.getElementById('checkoutActiveBtn').addEventListener('click', async () => {
  if (!currentActiveSession) return;
  try {
    const res = await apiFetch(`/api/notebooks/${currentActiveSession.notebook_id}/checkout`, {
      method: 'POST',
    });
    showToast(res.message);
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
});

// Notebook grid actions
notebooksGrid.addEventListener('click', async (e) => {
  const checkinBtn = e.target.closest('.checkin-btn');
  const checkoutBtn = e.target.closest('.checkout-btn');
  const maintBtn = e.target.closest('.maint-btn');
  const delBtn = e.target.closest('.del-nb-btn');

  if (checkinBtn) {
    const id = Number(checkinBtn.dataset.id);
    const nb = allNotebooks.find((n) => n.id === id);
    if (nb) openCheckinModal(nb);
    return;
  }

  if (checkoutBtn) {
    const id = Number(checkoutBtn.dataset.id);
    try {
      const res = await apiFetch(`/api/notebooks/${id}/checkout`, { method: 'POST' });
      showToast(res.message);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
    return;
  }

  if (maintBtn) {
    const id = Number(maintBtn.dataset.id);
    const status = maintBtn.dataset.next;
    try {
      const res = await apiFetch(`/api/admin/notebooks/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      showToast(res.message);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
    return;
  }

  if (delBtn) {
    const id = Number(delBtn.dataset.id);
    if (!confirm('ต้องการลบเครื่อง Notebook นี้ออกจากระบบใช่หรือไม่?')) return;
    try {
      const res = await apiFetch(`/api/admin/notebooks/${id}`, { method: 'DELETE' });
      showToast(res.message);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  }
});

// Admin Add Notebook
document.getElementById('addNotebookForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    asset_tag: document.getElementById('nbAssetTag').value.trim(),
    serial_number: document.getElementById('nbSerial').value.trim(),
    model: document.getElementById('nbModel').value.trim(),
    specs: document.getElementById('nbSpecs').value.trim(),
  };

  try {
    const res = await apiFetch('/api/admin/notebooks', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    e.target.reset();
    showToast(res.message);
    await refreshAll();
  } catch (err) {
    showToast(err.message);
  }
});

// Admin Role Toggle
usersTableBody.addEventListener('click', async (e) => {
  const btn = e.target.closest('.role-toggle-btn');
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const role = btn.dataset.role;

  try {
    const res = await apiFetch(`/api/admin/users/${id}/role`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    });
    showToast(res.message);
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message);
  }
});

// Search
searchInput.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    refreshAll();
  }, 220);
});

// Logout
logoutBtn.addEventListener('click', async () => {
  try {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
  } finally {
    window.location.href = '/';
  }
});

init();
