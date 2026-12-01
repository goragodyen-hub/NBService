const path = require('path');
const bcrypt = require('bcryptjs');
const { DatabaseSync } = require('node:sqlite');

const dbPath = path.join(__dirname, '..', 'org_notebooks.sqlite');
const db = new DatabaseSync(dbPath);

db.exec(`
  PRAGMA foreign_keys = ON;
  PRAGMA journal_mode = WAL;

  CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL DEFAULT 'General',
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
  );

  CREATE TABLE IF NOT EXISTS notebooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_tag TEXT NOT NULL UNIQUE,
    model TEXT NOT NULL,
    serial_number TEXT NOT NULL UNIQUE,
    specs TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'in_use', 'maintenance')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
  );

  CREATE TABLE IF NOT EXISTS usage_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    notebook_id INTEGER NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    checked_in_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT,
    checked_out_at TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'expired', 'forced_out')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (notebook_id) REFERENCES notebooks(id) ON DELETE CASCADE
  );

  CREATE INDEX IF NOT EXISTS idx_sessions_user ON usage_sessions(user_id);
  CREATE INDEX IF NOT EXISTS idx_sessions_notebook ON usage_sessions(notebook_id);
  CREATE INDEX IF NOT EXISTS idx_sessions_status ON usage_sessions(status);
`);

// Seed initial Admin, Staff, and Organization Notebooks on first run
function seedDatabase() {
  const userCount = db.prepare('SELECT COUNT(*) AS count FROM users').get().count;
  if (userCount === 0) {
    const adminHash = bcrypt.hashSync('admin1234', 10);
    const staffHash = bcrypt.hashSync('staff1234', 10);

    const insertUser = db.prepare(`
      INSERT INTO users (employee_id, full_name, email, department, role, password_hash)
      VALUES (?, ?, ?, ?, ?, ?)
    `);

    insertUser.run('EMP-0001', 'System Admin', 'admin@corp.local', 'IT Infrastructure', 'admin', adminHash);
    insertUser.run('EMP-1001', 'Somchai Dev', 'staff@corp.local', 'Engineering', 'user', staffHash);
  }

  const nbCount = db.prepare('SELECT COUNT(*) AS count FROM notebooks').get().count;
  if (nbCount === 0) {
    const insertNb = db.prepare(`
      INSERT INTO notebooks (asset_tag, model, serial_number, specs, status)
      VALUES (?, ?, ?, ?, ?)
    `);

    const defaults = [
      ['NB-001', 'Lenovo ThinkPad X1 Carbon Gen 11', 'SN-LNV-884101', 'Intel i7 / 16GB RAM / 512GB SSD', 'available'],
      ['NB-002', 'Dell Latitude 7440', 'SN-DEL-774202', 'Intel i7 / 16GB RAM / 512GB SSD', 'available'],
      ['NB-003', 'Apple MacBook Pro 14" M3', 'SN-APL-993303', 'Apple M3 / 18GB RAM / 512GB SSD', 'available'],
      ['NB-004', 'HP EliteBook 840 G10', 'SN-HPB-554404', 'Intel i5 / 16GB RAM / 512GB SSD', 'available'],
      ['NB-005', 'Lenovo ThinkPad T14 Gen 4', 'SN-LNV-664505', 'Ryzen 7 / 16GB RAM / 1TB SSD', 'available'],
      ['NB-006', 'ASUS ExpertBook B9', 'SN-ASU-334606', 'Intel i7 / 16GB RAM / 512GB SSD', 'maintenance'],
    ];

    for (const row of defaults) {
      insertNb.run(...row);
    }
  }
}

// Automatically release notebooks whose 4-hour user session has expired
function expireOverdueSessions() {
  const nowIso = new Date().toISOString();
  const overdue = db
    .prepare(
      `SELECT id, notebook_id, expires_at
       FROM usage_sessions
       WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at <= ?`
    )
    .all(nowIso);

  if (overdue.length === 0) return 0;

  const updateSession = db.prepare(
    `UPDATE usage_sessions
     SET status = 'expired', checked_out_at = ?
     WHERE id = ?`
  );
  const releaseNotebook = db.prepare(
    `UPDATE notebooks
     SET status = 'available'
     WHERE id = ? AND status = 'in_use'`
  );

  for (const s of overdue) {
    updateSession.run(s.expires_at, s.id);
    releaseNotebook.run(s.notebook_id);
  }

  return overdue.length;
}

seedDatabase();

module.exports = { db, expireOverdueSessions };
