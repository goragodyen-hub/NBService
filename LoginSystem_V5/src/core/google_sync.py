import urllib.request
import urllib.parse
import csv
import io
import threading
import time
import os
import bcrypt
import logging
import json
from src.core.database import DatabaseManager

SHEET_CSV_URL = 'https://docs.google.com/spreadsheets/d/1HLZrbQWCaO_DngdbLmA87yklixChyjj1aK3FbbjksXU/export?format=csv'
LOG_SCRIPT_URL = 'https://script.google.com/macros/s/AKfycbwTHEnz86gbbqxqkuHfb2PV5m_JkboLwzPYfcV5YW1m_DHTWNnNZBQNcpLfkhZsEwZVdQ/exec'

class GoogleSync:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def log_remote_event(self, user, action, detail, status="OK", target_device_id=None):
        """ส่ง Log ไป Google Sheets (รองรับระบบ V2.3 ใหม่)"""
        machine_id = target_device_id if target_device_id else os.environ.get('COMPUTERNAME', 'Unknown')
        def send_log():
            try:
                params = {
                    'deviceId': machine_id,
                    'user': user,
                    'action': action,
                    'status': status,
                    'detail': detail
                }
                query_string = urllib.parse.urlencode(params)
                full_url = f"{LOG_SCRIPT_URL}?{query_string}"
                # print(f"[RemoteLog] Sending: {action} ({status})")
                urllib.request.urlopen(full_url, timeout=10)
            except Exception as e:
                if not target_device_id: # Only cache locally if it's for this device
                    print(f"[RemoteLog] Sync failed. Caching offline: {e}")
                    self.db.add_offline_log(user, action, detail, status=status)
                else:
                    print(f"[RemoteLog] Remote sync failed for {machine_id}: {e}")
        threading.Thread(target=send_log, daemon=True).start()

    def _flush_offline_logs_sync(self):
        """ดึงข้อมูลที่ค้างอยู่ในเครื่องยิงขึ้น Google Sheets เมื่อมีเน็ต"""
        logs = self.db.get_offline_logs()
        if not logs:
            return
            
        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        for log in logs:
            try:
                params = {
                    'deviceId': machine_id,
                    'user': log['user'],
                    'action': log['action'],
                    'status': log.get('status', 'OK'),
                    'detail': f"{log['detail']} (Offline: {log['timestamp']})"
                }
                query_string = urllib.parse.urlencode(params)
                full_url = f"{LOG_SCRIPT_URL}?{query_string}"
                urllib.request.urlopen(full_url, timeout=10)
                
                self.db.delete_offline_log(log['id'])
                print(f"[GoogleSync] Flushed log ID {log['id']} successfully.")
            except Exception as e:
                break 

    def start_flush_poller(self, interval=30):
        """เริ่มขบวนการสายลับแอบเช็คเน็ตเพื่อยิงข้อมูลที่อั้นไว้ตลอดเวลา"""
        def poller():
            while True:
                self._flush_offline_logs_sync()
                time.sleep(interval)
        
        thread = threading.Thread(target=poller, daemon=True)
        thread.start()
        print(f"[System] Active offline flush poller started (Interval: {interval}s)")

    def sync_users_background(self):
        """เริ่มรัน Thread ดึงรายชื่อจาก CSV มาเข้า DB แบบไม่ล็อกจอ"""
        thread = threading.Thread(target=self._do_sync, daemon=True)
        thread.start()

    def _do_sync(self):
        try:
            # รอ 3 วิให้หน้าต่างทำงานก่อน
            time.sleep(3)
            print("[GoogleSync] Fetching users from Google Sheets...")
            response = urllib.request.urlopen(SHEET_CSV_URL, timeout=15)
            content = response.read().decode('utf-8')
            lines = content.splitlines()
            reader = csv.DictReader(lines)

            users_to_sync = []
            for row in reader:
                user = row.get('user', '').strip()
                password = row.get('password', '').strip()
                bypass_str = row.get('bypass', '').strip().lower()
                
                if not user or not password:
                    continue
                
                bypass = bypass_str == 'true'
                # Generate hash
                salt = bcrypt.gensalt(rounds=4)
                hashed = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
                
                users_to_sync.append({
                    'username': user,
                    'password_hash': hashed,
                    'bypass': bypass,
                    'is_active': True 
                })

            if users_to_sync:
                added = self.db.update_users_batch(users_to_sync)
                print(f"[GoogleSync] Success! Synced {added} users to SQLite DB.")
        except Exception as e:
            print(f"[GoogleSync] Error during sync: {e}")

    def set_remote_command(self, target_id, command):
        """ส่งคำสั่งไปยังเครื่องเป้าหมายผ่าน Apps Script (สำหรับ Admin)"""
        params = {
            'action': 'set_command',
            'targetId': target_id,
            'command': command
        }
        try:
            query_string = urllib.parse.urlencode(params)
            full_url = f"{LOG_SCRIPT_URL}?{query_string}"
            print(f"[RemoteCmd] Sending {command} to {target_id}...")
            urllib.request.urlopen(full_url, timeout=10)
        except Exception as e:
            print(f"[RemoteCmd] Set failed: {e}")

    def check_remote_commands(self):
        """เช็คว่าเครื่องตัวเองโดนสั่งอะไรมาบ้าง (Background Poller)"""
        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        params = {
            'action': 'get_command',
            'deviceId': machine_id
        }
        try:
            query_string = urllib.parse.urlencode(params)
            full_url = f"{LOG_SCRIPT_URL}?{query_string}"
            response = urllib.request.urlopen(full_url, timeout=10)
            data = json.loads(response.read().decode('utf-8'))
            command = data.get('command', 'none')
            
            if command == 'shutdown':
                print("[RemoteCmd] SHUTDOWN COMMAND RECEIVED! Executing...")
                self.log_remote_event("SYSTEM", "Remote Shutdown", "Received command from server")
                # เคลียร์คำสั่งบน server ทันทีเพื่อป้องกันปัญหา Boot loop
                self.set_remote_command(machine_id, 'none')
                os.system("shutdown /s /t 3")
                return 'shutdown'
            
            elif command == 'logout':
                print("[RemoteCmd] LOGOUT COMMAND RECEIVED!")
                return 'logout'
            
            return command
        except Exception as e:
            # print(f"[RemoteCmd] Poll failed: {e}")
            return None

    def fetch_live_statuses(self):
        """ดึงสถานะล่าสุดของทุกเครื่องจาก Google Sheets (Devices Sheet)"""
        params = {'action': 'get_statuses'}
        try:
            query_string = urllib.parse.urlencode(params)
            full_url = f"{LOG_SCRIPT_URL}?{query_string}"
            response = urllib.request.urlopen(full_url, timeout=10)
            return json.loads(response.read().decode('utf-8'))
        except Exception as e:
            print(f"[GoogleSync] Status fetch failed: {e}")
            return {}

    def fetch_device_statuses(self):
        """Shortcut for fetching live statuses."""
        return self.fetch_live_statuses()

    def start_command_poller(self, callback=None, interval=60):
        """เริ่มขบวนการแอบเช็คคำสั่งแบบเงียบๆ"""
        def poller():
            while True:
                result = self.check_remote_commands()
                if result == 'shutdown':
                    break # หยุดเช็คเพราะเครื่องกำลังจะดับ
                elif result == 'logout' and callback:
                    callback('logout')
                time.sleep(interval)
        
        thread = threading.Thread(target=poller, daemon=True)
        thread.start()
        print(f"[System] Remote command poller started (Interval: {interval}s)")
