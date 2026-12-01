const express = require('express');
const { db, expireOverdueSessions } = require('../db');
const { requireAuth, requireAdmin } = require('../middleware/auth');

const router = express.Router();

router.use(requireAuth, requireAdmin);

// POST /api/admin/notebooks
router.post('/notebooks', (req, res) => {
  try {
    const assetTag = String(req.body.asset_tag || '').trim().toUpperCase();
    const model = String(req.body.model || '').trim();
    const serialNumber = String(req.body.serial_number || '').trim().toUpperCase();
    const specs = String(req.body.specs || '').trim();

    if (!assetTag || !model || !serialNumber) {
      return res.status(400).json({ error: 'กรุณากรอก Asset Tag, รุ่นเครื่อง และ Serial Number ให้ครบถ้วน' });
    }

    const dup = db
      .prepare('SELECT id FROM notebooks WHERE UPPER(asset_tag) = ? OR UPPER(serial_number) = ?')
      .get(assetTag, serialNumber);

    if (dup) {
      return res.status(409).json({ error: 'Asset Tag หรือ Serial Number นี้มีอยู่ในระบบแล้ว' });
    }

    const result = db
      .prepare(
        `INSERT INTO notebooks (asset_tag, model, serial_number, specs, status)
         VALUES (?, ?, ?, ?, 'available')`
      )
      .run(assetTag, model, serialNumber, specs);

    const notebook = db
      .prepare('SELECT * FROM notebooks WHERE id = ?')
      .get(Number(result.lastInsertRowid));

    return res.status(201).json({ message: `เพิ่มเครื่อง ${assetTag} เรียบร้อยแล้ว`, notebook });
  } catch (err) {
    console.error('Admin add notebook error:', err);
    return res.status(500).json({ error: 'ไม่สามารถเพิ่มเครื่อง Notebook ได้' });
  }
});

// PATCH /api/admin/notebooks/:id (Toggle available <-> maintenance)
router.patch('/notebooks/:id', (req, res) => {
  try {
    expireOverdueSessions();
    const id = Number(req.params.id);
    const status = String(req.body.status || '');

    if (!['available', 'maintenance'].includes(status)) {
      return res.status(400).json({ error: 'สถานะไม่ถูกต้อง (เลือกได้เฉพาะ available หรือ maintenance)' });
    }

    const nb = db.prepare('SELECT id, asset_tag, status FROM notebooks WHERE id = ?').get(id);
    if (!nb) {
      return res.status(404).json({ error: 'ไม่พบเครื่อง Notebook นี้' });
    }
    if (nb.status === 'in_use') {
      return res.status(409).json({ error: 'เครื่องนี้กำลังถูกใช้งานอยู่ กรุณาบังคับคืนเครื่องก่อนเปลี่ยนสถานะ' });
    }

    db.prepare('UPDATE notebooks SET status = ? WHERE id = ?').run(status, id);
    return res.json({ message: `อัปเดตสถานะ ${nb.asset_tag} เป็น ${status} แล้ว` });
  } catch (err) {
    console.error('Admin patch notebook error:', err);
    return res.status(500).json({ error: 'ไม่สามารถอัปเดตสถานะเครื่องได้' });
  }
});

// DELETE /api/admin/notebooks/:id
router.delete('/notebooks/:id', (req, res) => {
  try {
    expireOverdueSessions();
    const id = Number(req.params.id);
    const nb = db.prepare('SELECT id, asset_tag, status FROM notebooks WHERE id = ?').get(id);

    if (!nb) {
      return res.status(404).json({ error: 'ไม่พบเครื่อง Notebook นี้' });
    }
    if (nb.status === 'in_use') {
      return res.status(409).json({ error: 'ไม่สามารถลบเครื่องที่กำลังถูกใช้งานอยู่ได้' });
    }

    db.prepare('DELETE FROM notebooks WHERE id = ?').run(id);
    return res.json({ message: `ลบเครื่อง ${nb.asset_tag} ออกจากระบบแล้ว` });
  } catch (err) {
    console.error('Admin delete notebook error:', err);
    return res.status(500).json({ error: 'ไม่สามารถลบเครื่องได้' });
  }
});

// GET /api/admin/users
router.get('/users', (req, res) => {
  try {
    const users = db
      .prepare(
        `SELECT id, employee_id, full_name, email, department, role, created_at
         FROM users
         ORDER BY role ASC, employee_id ASC`
      )
      .all();
    return res.json({ users });
  } catch (err) {
    console.error('Admin list users error:', err);
    return res.status(500).json({ error: 'ไม่สามารถโหลดรายชื่อพนักงานได้' });
  }
});

// PATCH /api/admin/users/:id/role
router.patch('/users/:id/role', (req, res) => {
  try {
    const id = Number(req.params.id);
    const role = String(req.body.role || '');

    if (!['user', 'admin'].includes(role)) {
      return res.status(400).json({ error: 'สิทธิ์ไม่ถูกต้อง (user หรือ admin)' });
    }
    if (id === req.user.id && role !== 'admin') {
      return res.status(400).json({ error: 'ไม่สามารถลดสิทธิ์ Admin ของบัญชีตัวเองได้' });
    }

    const result = db.prepare('UPDATE users SET role = ? WHERE id = ?').run(role, id);
    if (result.changes === 0) {
      return res.status(404).json({ error: 'ไม่พบบัญชีพนักงานนี้' });
    }

    return res.json({ message: `เปลี่ยนสิทธิ์ผู้ใช้เป็น ${role.toUpperCase()} เรียบร้อยแล้ว` });
  } catch (err) {
    console.error('Admin patch user role error:', err);
    return res.status(500).json({ error: 'ไม่สามารถเปลี่ยนสิทธิ์ผู้ใช้ได้' });
  }
});

module.exports = router;
