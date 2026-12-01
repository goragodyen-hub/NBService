import sqlite3
import os
import bcrypt
import logging
import sys
import ctypes
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_path='.sys_data/cache.db'):
        # Resolve path relative to EXE if frozen
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.abspath(".")
            
        self.db_path = os.path.join(base_path, db_path)
        
        # ดึงไฟล์ฐานข้อมูลเก่าที่ฝังไว้ใน exe ออกมาใช้ (ถ้ายังไม่มีในเครื่อง)
        if not os.path.exists(self.db_path) and getattr(sys, 'frozen', False):
            bundled_db = os.path.join(sys._MEIPASS, db_path)
            if os.path.exists(bundled_db):
                os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
                import shutil
                shutil.copy2(bundled_db, self.db_path)
                
        self._init_db()

    def execute_query(self, query, params=()):
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute(query, params)

    def _init_db(self):
        config_dir = os.path.dirname(self.db_path)
        os.makedirs(config_dir, exist_ok=True)
        
        # Hide the folder on Windows
        try:
            FILE_ATTRIBUTE_HIDDEN = 0x02
            ctypes.windll.kernel32.SetFileAttributesW(config_dir, FILE_ATTRIBUTE_HIDDEN)
        except:
            pass
            
        with sqlite3.connect(self.db_path) as conn:
            # Users Table
            conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    bypass BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE
                )
            ''')
            # Sessions Table
            conn.execute('''
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    machine_id TEXT,
                    login_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    logout_time TIMESTAMP,
                    status TEXT DEFAULT 'Active'
                )
            ''')
            # Offline Logs Table
            conn.execute('''
                CREATE TABLE IF NOT EXISTS offline_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT DEFAULT 'OK',
                    detail TEXT NOT NULL,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # --- สร้างบัญชีสำรอง (Local Admin & Guest) ---
            # Admin (bypass=1)
            admin_hash = "$2b$12$4NtjGREnhoDrkEdQ2a95YekRX.J1lGiXloogqUNQzEAdH0sSjjuGK"
            conn.execute('''
                INSERT OR IGNORE INTO users (username, password_hash, bypass, is_active)
                VALUES (?, ?, 1, 1)
            ''', ('admin', admin_hash))
            
            # Guest (bypass=0)
            guest_hash = "$2b$12$Oc8FPeTTu.ywhpArg1j3B.00Em6GofIdcubSboeW/7T5P04uVMPCu"
            conn.execute('''
                INSERT OR IGNORE INTO users (username, password_hash, bypass, is_active)
                VALUES (?, ?, 0, 1)
            ''', ('guest', guest_hash))
            
            conn.commit()

    def verify_user(self, username, password):
        """รับรหัสผ่านเป็น plain text และเทียบกับ hash ใน DB"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE username = ? AND is_active = 1', (username,))
            user = cursor.fetchone()

            if user:
                # check password
                stored_hash = user['password_hash'].encode('utf-8')
                password_bytes = password.encode('utf-8')
                if bcrypt.checkpw(password_bytes, stored_hash):
                    # update last_login
                    cursor.execute('UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?', (user['id'],))
                    conn.commit()
                    return dict(user)
        return None

    def update_users_batch(self, users_data):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            added = 0
            for u in users_data:
                cursor.execute('''
                    INSERT OR IGNORE INTO users (username, password_hash, bypass, is_active)
                    VALUES (?, ?, ?, ?)
                ''', (u['username'], u['password_hash'], u['bypass'], u['is_active']))
                
                cursor.execute('''
                    UPDATE users SET password_hash=?, bypass=?, is_active=? WHERE username=?
                ''', (u['password_hash'], u['bypass'], u['is_active'], u['username']))
                added += 1
            conn.commit()
        return added

    # --- Admin Dashboard Methods ---

    def get_all_users(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users ORDER BY username ASC')
            return [dict(row) for row in cursor.fetchall()]

    def add_user(self, username, password, bypass=False):
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO users (username, password_hash, bypass)
                    VALUES (?, ?, ?)
                ''', (username, hashed, bypass))
                conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_user(self, username):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('DELETE FROM users WHERE username = ?', (username,))
            conn.commit()
        return True

    def start_session(self, username, machine_id):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO sessions (username, machine_id)
                VALUES (?, ?)
            ''', (username, machine_id))
            conn.commit()
            return cursor.lastrowid

    def end_session(self, session_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                UPDATE sessions SET logout_time = CURRENT_TIMESTAMP, status = 'Closed'
                WHERE id = ?
            ''', (session_id,))
            conn.commit()

    def get_active_sessions(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            # Join with users table to get 'bypass' (Teacher) status for timers
            cursor.execute("""
                SELECT s.*, u.bypass 
                FROM sessions s 
                LEFT JOIN users u ON s.username = u.username 
                WHERE s.status = 'Active' 
                ORDER BY s.login_time DESC
            """)
            return [dict(row) for row in cursor.fetchall()]

    def get_stats(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM users")
            total_users = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM sessions WHERE status = 'Active'")
            active_sessions = cursor.fetchone()[0]
            return {
                'total_users': total_users,
                'active_sessions': active_sessions
            }

    def clear_all_sessions(self):
        """ลบประวัติการใช้งาน (Logs) ทั้งหมดในเครื่องนี้"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM sessions")
            conn.commit()
            return True

    # --- Offline Logs Methods ---

    def add_offline_log(self, user, action, detail, status='OK'):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                INSERT INTO offline_logs (user, action, status, detail)
                VALUES (?, ?, ?, ?)
            ''', (user, action, status, detail))
            conn.commit()
            
    def get_offline_logs(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM offline_logs ORDER BY timestamp ASC")
            return [dict(row) for row in cursor.fetchall()]
            
    def delete_offline_log(self, log_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('DELETE FROM offline_logs WHERE id = ?', (log_id,))
            conn.commit()

    def import_students_csv(self, file_path):
        """ นำเข้าข้อมูลนักเรียนจากไฟล์ CSV (user, password, bypass) """
        import csv
        try:
            users_to_sync = []
            with open(file_path, 'r', encoding='utf-8-sig') as f: # Use utf-8-sig to handle BOM
                reader = csv.DictReader(f)
                for row in reader:
                    user = row.get('user', '').strip()
                    password = row.get('password', '').strip()
                    bypass_str = str(row.get('bypass', '')).strip().lower()
                    
                    if not user or not password:
                        continue
                    
                    bypass = bypass_str == 'true'
                    # Use a low round count for speed during import
                    salt = bcrypt.gensalt(rounds=4)
                    hashed = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
                    
                    users_to_sync.append({
                        'username': user,
                        'password_hash': hashed,
                        'bypass': bypass,
                        'is_active': True
                    })
            
            if users_to_sync:
                count = self.update_users_batch(users_to_sync)
                return True, count
            return False, "No valid data found in CSV"
        except Exception as e:
            return False, str(e)

