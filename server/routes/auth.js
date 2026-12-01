const express = require('express');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const { db, expireOverdueSessions } = require('../db');
const {
  requireAuth,
  JWT_SECRET,
  USER_SESSION_HOURS,
  USER_SESSION_MS,
  ADMIN_COOKIE_MS,
} = require('../middleware/auth');

const router = express.Router();
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function issueSessionCookie(res, user) {
  const isAdmin = user.role === 'admin';
  const sessionExpiresAt = isAdmin
    ? null
    : new Date(Date.now() + USER_SESSION_MS).toISOString();

  const payload = {
    id: user.id,
    employee_id: user.employee_id,
    full_name: user.full_name,
    email: user.email,
    department: user.department,
    role: user.role,
    session_expires_at: sessionExpiresAt,
  };

  const signOptions = isAdmin ? {} : { expiresIn: `${USER_SESSION_HOURS}h` };
  const token = jwt.sign(payload, JWT_SECRET, signOptions);

  res.cookie('token', token, {
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production',
    maxAge: isAdmin ? ADMIN_COOKIE_MS : USER_SESSION_MS,
  });

  return { session_expires_at: sessionExpiresAt, is_unlimited: isAdmin };
}

// POST /api/auth/register (New standard employee user — 4-hour session limit)
router.post('/register', async (req, res) => {
  try {
    const employeeId = String(req.body.employee_id || '').trim().toUpperCase();
    const fullName = String(req.body.full_name || '').trim();
    const email = String(req.body.email || '').trim().toLowerCase();
    const department = String(req.body.department || 'General').trim() || 'General';
    const password = String(req.body.password || '');

    if (employeeId.length < 3 || employeeId.length > 30) {
      return res.status(400).json({ error: 'รหัสพนักงานต้องมีความยาว 3–30 ตัวอักษร (เช่น EMP-1002)' });
    }
    if (fullName.length < 2 || fullName.length > 80) {
      return res.status(400).json({ error: 'ชื่อ-นามสกุลต้องมีความยาว 2–80 ตัวอักษร' });
    }
    if (!EMAIL_REGEX.test(email)) {
      return res.status(400).json({ error: 'รูปแบบอีเมลองค์กรไม่ถูกต้อง' });
    }
    if (password.length < 6) {
      return res.status(400).json({ error: 'รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร' });
    }

    const dup = db
      .prepare('SELECT id, employee_id, email FROM users WHERE UPPER(employee_id) = ? OR email = ?')
      .get(employeeId, email);

    if (dup) {
      if (dup.employee_id.toUpperCase() === employeeId) {
        return res.status(409).json({ error: 'รหัสพนักงานนี้มีในระบบแล้ว' });
      }
      return res.status(409).json({ error: 'อีเมลนี้ถูกใช้งานแล้ว' });
    }

    const passwordHash = await bcrypt.hash(password, 10);
    const result = db
      .prepare(
        `INSERT INTO users (employee_id, full_name, email, department, role, password_hash)
         VALUES (?, ?, ?, ?, 'user', ?)`
      )
      .run(employeeId, fullName, email, department, passwordHash);

    const user = {
      id: Number(result.lastInsertRowid),
      employee_id: employeeId,
      full_name: fullName,
      email,
      department,
      role: 'user',
    };

    const sessionMeta = issueSessionCookie(res, user);
    return res.status(201).json({
      message: 'ลงทะเบียนพนักงานสำเร็จ (จำกัดเวลาใช้งาน 4 ชั่วโมงต่อการ Login 1 ครั้ง)',
      user,
      ...sessionMeta,
    });
  } catch (err) {
    console.error('Register error:', err);
    return res.status(500).json({ error: 'เกิดข้อผิดพลาดในการลงทะเบียน' });
  }
});

// POST /api/auth/login (Accepts Employee ID or Email)
router.post('/login', async (req, res) => {
  try {
    expireOverdueSessions();

    const identifier = String(req.body.identifier || req.body.email || '').trim();
    const password = String(req.body.password || '');

    if (!identifier || !password) {
      return res.status(400).json({ error: 'กรุณากรอกรหัสพนักงาน/อีเมล และรหัสผ่าน' });
    }

    const row = db
      .prepare(
        `SELECT id, employee_id, full_name, email, department, role, password_hash
         FROM users
         WHERE UPPER(employee_id) = ? OR LOWER(email) = ?`
      )
      .get(identifier.toUpperCase(), identifier.toLowerCase());

    if (!row) {
      return res.status(401).json({ error: 'รหัสพนักงาน/อีเมล หรือรหัสผ่านไม่ถูกต้อง' });
    }

    const isMatch = await bcrypt.compare(password, row.password_hash);
    if (!isMatch) {
      return res.status(401).json({ error: 'รหัสพนักงาน/อีเมล หรือรหัสผ่านไม่ถูกต้อง' });
    }

    const user = {
      id: row.id,
      employee_id: row.employee_id,
      full_name: row.full_name,
      email: row.email,
      department: row.department,
      role: row.role,
    };

    const sessionMeta = issueSessionCookie(res, user);
    return res.json({
      message:
        user.role === 'admin'
          ? 'เข้าสู่ระบบ Admin สำเร็จ (ไม่จำกัดเวลาการใช้งาน)'
          : 'เข้าสู่ระบบสำเร็จ (ใช้งานได้ 4 ชั่วโมง)',
      user,
      ...sessionMeta,
    });
  } catch (err) {
    console.error('Login error:', err);
    return res.status(500).json({ error: 'เกิดข้อผิดพลาดในการเข้าสู่ระบบ' });
  }
});

// POST /api/auth/logout (Also releases any active notebook held by this user)
router.post('/logout', (req, res) => {
  try {
    const token = req.cookies && req.cookies.token;
    if (token) {
      try {
        const payload = jwt.verify(token, JWT_SECRET);
        const nowIso = new Date().toISOString();
        const activeSessions = db
          .prepare(`SELECT id, notebook_id FROM usage_sessions WHERE user_id = ? AND status = 'active'`)
          .all(payload.id);

        for (const s of activeSessions) {
          db.prepare(
            `UPDATE usage_sessions SET status = 'completed', checked_out_at = ? WHERE id = ?`
          ).run(nowIso, s.id);
          db.prepare(
            `UPDATE notebooks SET status = 'available' WHERE id = ? AND status = 'in_use'`
          ).run(s.notebook_id);
        }
      } catch {
        // Token already expired or invalid
      }
    }
  } finally {
    res.clearCookie('token', {
      httpOnly: true,
      sameSite: 'lax',
      secure: process.env.NODE_ENV === 'production',
    });
  }

  return res.json({ message: 'ออกจากระบบและคืนสถานะเครื่องเรียบร้อยแล้ว' });
});

// GET /api/auth/me
router.get('/me', requireAuth, (req, res) => {
  const user = db
    .prepare(
      `SELECT id, employee_id, full_name, email, department, role, created_at
       FROM users WHERE id = ?`
    )
    .get(req.user.id);

  if (!user) {
    return res.status(401).json({ error: 'ไม่พบบัญชีพนักงาน' });
  }

  return res.json({
    user,
    session_expires_at: req.user.session_expires_at,
    is_unlimited: user.role === 'admin',
  });
});

module.exports = router;
