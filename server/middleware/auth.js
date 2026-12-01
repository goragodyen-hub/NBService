const jwt = require('jsonwebtoken');
const { expireOverdueSessions } = require('../db');

const JWT_SECRET = process.env.JWT_SECRET || 'fallback-dev-secret-change-me';
const USER_SESSION_HOURS = 4;
const USER_SESSION_MS = USER_SESSION_HOURS * 60 * 60 * 1000;
const ADMIN_COOKIE_MS = 30 * 24 * 60 * 60 * 1000; // 30 days persistent for unlimited admin

function requireAuth(req, res, next) {
  expireOverdueSessions();

  const cookieToken = req.cookies && req.cookies.token;
  const authHeader = req.headers.authorization;
  const bearerToken =
    authHeader && authHeader.startsWith('Bearer ') ? authHeader.slice(7) : null;

  const token = cookieToken || bearerToken;

  if (!token) {
    return res.status(401).json({ error: 'กรุณาเข้าสู่ระบบก่อนใช้งาน' });
  }

  try {
    const payload = jwt.verify(token, JWT_SECRET);

    // Enforce 4-hour hard limit for standard users
    if (payload.role !== 'admin' && payload.session_expires_at) {
      if (Date.now() >= Date.parse(payload.session_expires_at)) {
        res.clearCookie('token', { httpOnly: true, sameSite: 'lax' });
        return res.status(401).json({
          error: 'ครบกำหนดเวลาใช้งาน 4 ชั่วโมงแล้ว กรุณาเข้าสู่ระบบใหม่',
          code: 'SESSION_EXPIRED',
        });
      }
    }

    req.user = {
      id: payload.id,
      employee_id: payload.employee_id,
      full_name: payload.full_name,
      email: payload.email,
      department: payload.department,
      role: payload.role,
      session_expires_at: payload.session_expires_at || null,
    };

    return next();
  } catch (err) {
    res.clearCookie('token', { httpOnly: true, sameSite: 'lax' });
    return res.status(401).json({
      error: 'เซสชันหมดอายุหรือไม่ถูกต้อง กรุณาเข้าสู่ระบบใหม่',
      code: 'SESSION_EXPIRED',
    });
  }
}

function requireAdmin(req, res, next) {
  if (!req.user || req.user.role !== 'admin') {
    return res.status(403).json({ error: 'สิทธิ์ไม่เพียงพอ (เฉพาะผู้ดูแลระบบ Admin เท่านั้น)' });
  }
  return next();
}

module.exports = {
  requireAuth,
  requireAdmin,
  JWT_SECRET,
  USER_SESSION_HOURS,
  USER_SESSION_MS,
  ADMIN_COOKIE_MS,
};
