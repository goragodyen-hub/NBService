const express = require('express');
const { db, expireOverdueSessions } = require('../db');
const { requireAuth } = require('../middleware/auth');

const router = express.Router();

router.use(requireAuth);

// GET /api/notebooks?q=search
router.get('/', (req, res) => {
  try {
    expireOverdueSessions();
    const q = String(req.query.q || '').trim();

    let rows;
    const baseQuery = `
      SELECT
        n.id, n.asset_tag, n.model, n.serial_number, n.specs, n.status, n.created_at,
        s.id AS active_session_id,
        s.user_id AS active_user_id,
        s.purpose AS active_purpose,
        s.checked_in_at AS active_checked_in_at,
        s.expires_at AS active_expires_at,
        u.employee_id AS active_employee_id,
        u.full_name AS active_user_name,
        u.department AS active_department,
        u.role AS active_user_role
      FROM notebooks n
      LEFT JOIN usage_sessions s ON s.notebook_id = n.id AND s.status = 'active'
      LEFT JOIN users u ON u.id = s.user_id
    `;

    if (q) {
      const pattern = `%${q}%`;
      rows = db
        .prepare(
          `${baseQuery}
           WHERE n.asset_tag LIKE ? OR n.model LIKE ? OR n.serial_number LIKE ? OR n.specs LIKE ?
           ORDER BY n.asset_tag ASC`
        )
        .all(pattern, pattern, pattern, pattern);
    } else {
      rows = db.prepare(`${baseQuery} ORDER BY n.asset_tag ASC`).all();
    }

    return res.json({ notebooks: rows });
  } catch (err) {
    console.error('List notebooks error:', err);
    return res.status(500).json({ error: 'ไม่สามารถโหลดรายการเครื่อง Notebook ได้' });
  }
});

// GET /api/notebooks/my-session
router.get('/my-session', (req, res) => {
  try {
    expireOverdueSessions();
    const session = db
      .prepare(
        `SELECT
           s.id, s.notebook_id, s.purpose, s.checked_in_at, s.expires_at, s.status,
           n.asset_tag, n.model, n.serial_number, n.specs
         FROM usage_sessions s
         JOIN notebooks n ON n.id = s.notebook_id
         WHERE s.user_id = ? AND s.status = 'active'
         LIMIT 1`
      )
      .get(req.user.id);

    return res.json({ session: session || null });
  } catch (err) {
    console.error('My session error:', err);
    return res.status(500).json({ error: 'ไม่สามารถตรวจสอบสถานะการใช้งานได้' });
  }
});

// POST /api/notebooks/:id/checkin
router.post('/:id/checkin', (req, res) => {
  try {
    expireOverdueSessions();
    const notebookId = Number(req.params.id);
    if (!Number.isInteger(notebookId) || notebookId <= 0) {
      return res.status(400).json({ error: 'รหัสเครื่อง Notebook ไม่ถูกต้อง' });
    }

    const purpose = String(req.body.purpose || '').trim().slice(0, 200);

    // Prevent user from holding more than 1 notebook at a time
    const existingActive = db
      .prepare(
        `SELECT s.id, n.asset_tag
         FROM usage_sessions s
         JOIN notebooks n ON n.id = s.notebook_id
         WHERE s.user_id = ? AND s.status = 'active'`
      )
      .get(req.user.id);

    if (existingActive) {
      return res.status(400).json({
        error: `คุณกำลังใช้งานเครื่อง ${existingActive.asset_tag} อยู่ กรุณาคืนเครื่องเดิมก่อนเลือกเครื่องใหม่`,
      });
    }

    const notebook = db
      .prepare('SELECT id, asset_tag, model, status FROM notebooks WHERE id = ?')
      .get(notebookId);

    if (!notebook) {
      return res.status(404).json({ error: 'ไม่พบเครื่อง Notebook นี้ในระบบ' });
    }
    if (notebook.status !== 'available') {
      return res.status(409).json({
        error:
          notebook.status === 'maintenance'
            ? 'เครื่องนี้อยู่ระหว่างส่งซ่อมบำรุง'
            : 'เครื่องนี้กำลังถูกใช้งานโดยพนักงานท่านอื่น',
      });
    }

    const nowIso = new Date().toISOString();
    // Standard users inherit their 4-hour login expiration; Admin has NULL (unlimited)
    const expiresAt = req.user.role === 'admin' ? null : req.user.session_expires_at;

    const result = db
      .prepare(
        `INSERT INTO usage_sessions (user_id, notebook_id, purpose, checked_in_at, expires_at, status)
         VALUES (?, ?, ?, ?, ?, 'active')`
      )
      .run(req.user.id, notebookId, purpose || 'ใช้งานทั่วไปในองค์กร', nowIso, expiresAt);

    db.prepare(`UPDATE notebooks SET status = 'in_use' WHERE id = ?`).run(notebookId);

    return res.status(201).json({
      message: `เริ่มใช้งานเครื่อง ${notebook.asset_tag} เรียบร้อยแล้ว`,
      session: {
        id: Number(result.lastInsertRowid),
        notebook_id: notebookId,
        asset_tag: notebook.asset_tag,
        model: notebook.model,
        purpose: purpose || 'ใช้งานทั่วไปในองค์กร',
        checked_in_at: nowIso,
        expires_at: expiresAt,
      },
    });
  } catch (err) {
    console.error('Check-in error:', err);
    return res.status(500).json({ error: 'ไม่สามารถลงชื่อเข้าใช้งานเครื่องได้' });
  }
});

// POST /api/notebooks/:id/checkout (Owner or Admin force-checkout)
router.post('/:id/checkout', (req, res) => {
  try {
    expireOverdueSessions();
    const notebookId = Number(req.params.id);
    if (!Number.isInteger(notebookId) || notebookId <= 0) {
      return res.status(400).json({ error: 'รหัสเครื่อง Notebook ไม่ถูกต้อง' });
    }

    const session = db
      .prepare(
        `SELECT s.id, s.user_id, n.asset_tag
         FROM usage_sessions s
         JOIN notebooks n ON n.id = s.notebook_id
         WHERE s.notebook_id = ? AND s.status = 'active'`
      )
      .get(notebookId);

    if (!session) {
      return res.status(404).json({ error: 'ไม่พบสถานะกำลังใช้งานของเครื่องนี้' });
    }

    const isOwner = session.user_id === req.user.id;
    const isAdmin = req.user.role === 'admin';

    if (!isOwner && !isAdmin) {
      return res.status(403).json({ error: 'คุณไม่มีสิทธิ์คืนเครื่องของพนักงานท่านอื่น' });
    }

    const nowIso = new Date().toISOString();
    const nextStatus = isOwner ? 'completed' : 'forced_out';

    db.prepare(
      `UPDATE usage_sessions SET status = ?, checked_out_at = ? WHERE id = ?`
    ).run(nextStatus, nowIso, session.id);

    db.prepare(`UPDATE notebooks SET status = 'available' WHERE id = ?`).run(notebookId);

    return res.json({
      message: isOwner
        ? `คืนเครื่อง ${session.asset_tag} เรียบร้อยแล้ว`
        : `Admin บังคับคืนเครื่อง ${session.asset_tag} เรียบร้อยแล้ว`,
    });
  } catch (err) {
    console.error('Check-out error:', err);
    return res.status(500).json({ error: 'ไม่สามารถคืนเครื่องได้' });
  }
});

// GET /api/notebooks/logs (Admin sees all; User sees own)
router.get('/logs', (req, res) => {
  try {
    expireOverdueSessions();
    const q = String(req.query.q || '').trim();
    const isAdmin = req.user.role === 'admin';

    const baseSelect = `
      SELECT
        s.id, s.purpose, s.checked_in_at, s.expires_at, s.checked_out_at, s.status,
        u.employee_id, u.full_name, u.department, u.role,
        n.asset_tag, n.model
      FROM usage_sessions s
      JOIN users u ON u.id = s.user_id
      JOIN notebooks n ON n.id = s.notebook_id
    `;

    let logs;
    if (isAdmin) {
      if (q) {
        const p = `%${q}%`;
        logs = db
          .prepare(
            `${baseSelect}
             WHERE u.employee_id LIKE ? OR u.full_name LIKE ? OR u.department LIKE ? OR n.asset_tag LIKE ? OR s.purpose LIKE ?
             ORDER BY s.id DESC LIMIT 100`
          )
          .all(p, p, p, p, p);
      } else {
        logs = db.prepare(`${baseSelect} ORDER BY s.id DESC LIMIT 100`).all();
      }
    } else {
      if (q) {
        const p = `%${q}%`;
        logs = db
          .prepare(
            `${baseSelect}
             WHERE s.user_id = ? AND (n.asset_tag LIKE ? OR n.model LIKE ? OR s.purpose LIKE ?)
             ORDER BY s.id DESC LIMIT 100`
          )
          .all(req.user.id, p, p, p);
      } else {
        logs = db
          .prepare(`${baseSelect} WHERE s.user_id = ? ORDER BY s.id DESC LIMIT 100`)
          .all(req.user.id);
      }
    }

    return res.json({ logs });
  } catch (err) {
    console.error('Logs error:', err);
    return res.status(500).json({ error: 'ไม่สามารถโหลดประวัติการใช้งานได้' });
  }
});

module.exports = router;
