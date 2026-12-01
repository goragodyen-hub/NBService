const themeToggle = document.getElementById('themeToggle');
const tabButtons = document.querySelectorAll('.tab-btn');
const loginForm = document.getElementById('loginForm');
const registerForm = document.getElementById('registerForm');
const authAlert = document.getElementById('authAlert');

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

// Show expired banner if redirected due to 4h timeout
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get('expired') === '1') {
  showAlert('ครบกำหนดเวลาใช้งาน 4 ชั่วโมงแล้ว กรุณาเข้าสู่ระบบใหม่อีกครั้ง', 'error');
}

// Redirect if already signed in
async function checkSession() {
  try {
    const res = await fetch('/api/auth/me', { credentials: 'include' });
    if (res.ok) {
      window.location.href = '/dashboard.html';
    }
  } catch {
    // Stay on login gate
  }
}
checkSession();

function showAlert(message, type = 'error') {
  authAlert.textContent = message;
  authAlert.className = `alert ${type}`;
}

function clearAlert() {
  authAlert.className = 'alert hidden';
  authAlert.textContent = '';
}

function switchAuthTab(target) {
  tabButtons.forEach((b) => {
    const isActive = b.dataset.tab === target;
    b.classList.toggle('active', isActive);
    b.setAttribute('aria-selected', String(isActive));
  });
  loginForm.classList.toggle('hidden', target !== 'login');
  registerForm.classList.toggle('hidden', target !== 'register');
  clearAlert();
}

tabButtons.forEach((btn) => {
  btn.addEventListener('click', () => switchAuthTab(btn.dataset.tab));
});

// 1-Click Demo Fill Buttons
const demoStaffBtn = document.getElementById('demoStaffBtn');
const demoAdminBtn = document.getElementById('demoAdminBtn');

if (demoStaffBtn) {
  demoStaffBtn.addEventListener('click', () => {
    switchAuthTab('login');
    document.getElementById('loginIdentifier').value = 'EMP-1001';
    document.getElementById('loginPassword').value = 'staff1234';
    showAlert('กรอกข้อมูลบัญชีพนักงานทั่วไป (จำกัด 4 ชม.) ให้แล้ว กด "เข้าสู่ระบบ" ได้เลย', 'success');
  });
}

if (demoAdminBtn) {
  demoAdminBtn.addEventListener('click', () => {
    switchAuthTab('login');
    document.getElementById('loginIdentifier').value = 'EMP-0001';
    document.getElementById('loginPassword').value = 'admin1234';
    showAlert('กรอกข้อมูลบัญชี ADMIN (ไม่จำกัดเวลา ∞) ให้แล้ว กด "เข้าสู่ระบบ" ได้เลย', 'success');
  });
}

// Password visibility toggle
document.querySelectorAll('.toggle-pw').forEach((btn) => {
  btn.addEventListener('click', () => {
    const input = document.getElementById(btn.dataset.target);
    if (!input) return;
    const isPassword = input.type === 'password';
    input.type = isPassword ? 'text' : 'password';
    btn.textContent = isPassword ? '🙈' : '👁';
  });
});

// Login submit
loginForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  clearAlert();

  const identifier = document.getElementById('loginIdentifier').value.trim();
  const password = document.getElementById('loginPassword').value;
  const submitBtn = document.getElementById('loginSubmitBtn');

  if (!identifier || !password) {
    showAlert('กรุณากรอกรหัสพนักงาน/อีเมล และรหัสผ่านให้ครบถ้วน');
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = 'กำลังตรวจสอบสิทธิ์...';

  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ identifier, password }),
    });
    const data = await res.json();

    if (!res.ok) {
      showAlert(data.error || 'เข้าสู่ระบบไม่สำเร็จ');
      return;
    }

    showAlert(data.message || 'เข้าสู่ระบบสำเร็จ', 'success');
    window.location.href = '/dashboard.html';
  } catch {
    showAlert('ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้');
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = 'เข้าสู่ระบบ ->';
  }
});

// Register submit
registerForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  clearAlert();

  const employee_id = document.getElementById('regEmpId').value.trim().toUpperCase();
  const department = document.getElementById('regDept').value.trim();
  const full_name = document.getElementById('regFullName').value.trim();
  const email = document.getElementById('regEmail').value.trim();
  const password = document.getElementById('regPassword').value;
  const confirmPassword = document.getElementById('regConfirm').value;
  const submitBtn = document.getElementById('registerSubmitBtn');

  if (employee_id.length < 3) {
    showAlert('กรุณากรอกรหัสพนักงานอย่างน้อย 3 ตัวอักษร (เช่น EMP-1002)');
    return;
  }
  if (full_name.length < 2) {
    showAlert('กรุณากรอกชื่อ-นามสกุล');
    return;
  }
  if (password.length < 6) {
    showAlert('รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร');
    return;
  }
  if (password !== confirmPassword) {
    showAlert('รหัสผ่านและการยืนยันรหัสผ่านไม่ตรงกัน');
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = 'กำลังลงทะเบียน...';

  try {
    const res = await fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ employee_id, department, full_name, email, password }),
    });
    const data = await res.json();

    if (!res.ok) {
      showAlert(data.error || 'ลงทะเบียนไม่สำเร็จ');
      return;
    }

    showAlert(data.message || 'ลงทะเบียนสำเร็จ', 'success');
    window.location.href = '/dashboard.html';
  } catch {
    showAlert('ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้');
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = 'ลงทะเบียนและเข้าใช้งาน (4 ชม.) ->';
  }
});
