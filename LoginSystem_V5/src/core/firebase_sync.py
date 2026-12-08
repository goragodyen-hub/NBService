import json
import os
import re
import threading
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from src.core.database import DatabaseManager

try:
    import psutil
except Exception:
    psutil = None

FIREBASE_DB_URL = "https://cds-notebook-kiosk-default-rtdb.asia-southeast1.firebasedatabase.app"


def safe_fb_key(raw: str) -> str:
    return re.sub(r'[.#$\[\]/\s]+', '_', str(raw or 'Unknown').strip())


def get_battery_percent():
    if not psutil:
        return None
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            return int(round(batt.percent))
    except Exception:
        pass
    return None


class FirebaseSync:
    """Drop-in Firebase Realtime Database sync engine for LoginSystem V5."""

    def __init__(self, db_manager: DatabaseManager, db_url: str = FIREBASE_DB_URL):
        self.db = db_manager
        self.db_url = db_url.rstrip("/")

    def _request(self, path: str, method: str = "GET", payload=None, timeout: int = 10):
        url = f"{self.db_url}/{path.lstrip('/')}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    def log_remote_event(self, user, action, detail, status="OK", target_device_id=None, update_device=True):
        machine_id = target_device_id if target_device_id else os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        batt = None if target_device_id else get_battery_percent()

        def send_log():
            try:
                if update_device:
                    device_patch = {
                        "deviceId": machine_id,
                        "name": machine_id,
                        "action": action,
                        "status": status,
                        "username": user,
                        "detail": detail,
                        "lastSeen": now_iso,
                        "lastHeartbeat": now_iso,
                    }
                    if batt is not None:
                        device_patch["battery"] = batt

                    self._request(f"devices/{dev_key}.json", method="PATCH", payload=device_patch)

                log_entry = {
                    "timestamp": now_iso,
                    "deviceId": machine_id,
                    "user": user,
                    "action": action,
                    "status": status,
                    "detail": detail,
                }
                self._request("activity_logs.json", method="POST", payload=log_entry)
            except Exception as e:
                if not target_device_id:
                    print(f"[FirebaseSync] Sync failed. Caching offline: {e}")
                    self.db.add_offline_log(user, action, detail, status=status)
                else:
                    print(f"[FirebaseSync] Remote sync failed for {machine_id}: {e}")

        threading.Thread(target=send_log, daemon=True).start()

    def log_remote_event_sync(self, user, action, detail, status="OK", timeout=3):
        """Synchronous fast event sender used during Windows Shutdown/Restart."""
        machine_id = os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        batt = get_battery_percent()
        try:
            device_patch = {
                "deviceId": machine_id,
                "name": machine_id,
                "action": action,
                "status": status,
                "username": user,
                "detail": detail,
                "lastSeen": now_iso,
                "lastHeartbeat": now_iso,
            }
            if batt is not None:
                device_patch["battery"] = batt
            self._request(f"devices/{dev_key}.json", method="PATCH", payload=device_patch, timeout=timeout)

            log_entry = {
                "timestamp": now_iso,
                "deviceId": machine_id,
                "user": user,
                "action": action,
                "status": status,
                "detail": detail,
            }
            self._request("activity_logs.json", method="POST", payload=log_entry, timeout=timeout)
            return True
        except Exception as e:
            print(f"[FirebaseSync] Sync shutdown logout failed. Caching offline: {e}")
            try:
                self.db.add_offline_log(user, action, detail, status=status)
            except Exception:
                pass
            return False

    def _flush_offline_logs_sync(self):
        logs = self.db.get_offline_logs()
        if not logs:
            return

        machine_id = os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        last_flushed = None
        for log in logs:
            try:
                now_iso = datetime.now(timezone.utc).isoformat()
                detail_txt = f"{log['detail']} (Offline: {log['timestamp']})"
                log_entry = {
                    "timestamp": now_iso,
                    "deviceId": machine_id,
                    "user": log["user"],
                    "action": log["action"],
                    "status": log.get("status", "OK"),
                    "detail": detail_txt,
                }
                self._request("activity_logs.json", method="POST", payload=log_entry)
                self.db.delete_offline_log(log["id"])
                last_flushed = log_entry
                print(f"[FirebaseSync] Flushed offline log ID {log['id']} successfully.")
            except Exception:
                break

        # Also update device current status so Dashboard reflects the latest offline login/logout
        if last_flushed:
            try:
                patch = {
                    "deviceId": machine_id,
                    "name": machine_id,
                    "action": last_flushed["action"],
                    "status": last_flushed["status"],
                    "username": last_flushed["user"],
                    "detail": last_flushed["detail"],
                    "lastSeen": last_flushed["timestamp"],
                    "lastHeartbeat": last_flushed["timestamp"],
                }
                batt = get_battery_percent()
                if batt is not None:
                    patch["battery"] = batt
                self._request(f"devices/{dev_key}.json", method="PATCH", payload=patch)
            except Exception:
                pass

    def start_flush_poller(self, interval=30):
        def poller():
            while True:
                self._flush_offline_logs_sync()
                time.sleep(interval)

        threading.Thread(target=poller, daemon=True).start()
        print(f"[System] Firebase offline flush poller started (Interval: {interval}s)")

    def sync_users_background(self):
        threading.Thread(target=self._do_sync_users, daemon=True).start()

    def _do_sync_users(self):
        try:
            time.sleep(2)
            print("[FirebaseSync] Fetching users from Firebase RTDB...")
            data = self._request("users.json", method="GET", timeout=15)
            if not isinstance(data, dict):
                return

            users_list = []
            for _, u in data.items():
                if not isinstance(u, dict):
                    continue
                uname = str(u.get("username", "")).strip()
                pw_hash = str(u.get("password_hash", "")).strip()
                if not uname or not pw_hash:
                    continue
                users_list.append(
                    {
                        "username": uname,
                        "password_hash": pw_hash,
                        "bypass": bool(u.get("bypass", False)),
                        "is_active": bool(u.get("is_active", True)),
                    }
                )

            if users_list:
                count = self.db.update_users_batch(users_list)
                print(f"[FirebaseSync] Synced {count} users into local cache DB.")
        except Exception as e:
            print(f"[FirebaseSync] User sync error: {e}")

    def send_heartbeat(self):
        machine_id = os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "deviceId": machine_id,
            "lastHeartbeat": now_iso,
        }
        batt = get_battery_percent()
        if batt is not None:
            payload["battery"] = batt

        try:
            self._request(f"devices/{dev_key}.json", method="PATCH", payload=payload, timeout=8)
        except Exception:
            pass

    def check_remote_command(self):
        machine_id = os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        try:
            cmd = self._request(f"devices/{dev_key}/command.json", method="GET", timeout=8)
            if isinstance(cmd, str) and cmd not in ("", "none"):
                return cmd
        except Exception:
            pass
        return "none"

    def set_remote_command(self, target_id, command):
        dev_key = safe_fb_key(target_id)
        try:
            self._request(
                f"devices/{dev_key}.json",
                method="PATCH",
                payload={"deviceId": target_id, "command": command},
                timeout=8,
            )
            return True
        except Exception as e:
            print(f"[FirebaseSync] set_remote_command error: {e}")
            return False

    def check_remote_message(self):
        machine_id = os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        try:
            msg = self._request(f"devices/{dev_key}/remoteMessage.json", method="GET", timeout=8)
            if isinstance(msg, str) and msg.strip():
                return msg.strip()
        except Exception:
            pass
        return None

    def clear_remote_message(self, target_id=None):
        machine_id = target_id if target_id else os.environ.get("COMPUTERNAME", "Unknown")
        dev_key = safe_fb_key(machine_id)
        try:
            self._request(
                f"devices/{dev_key}.json",
                method="PATCH",
                payload={"remoteMessage": ""},
                timeout=8,
            )
            return True
        except Exception:
            return False

    def start_command_poller(self, callback, interval=30, message_callback=None):
        def poller():
            while True:
                try:
                    self.send_heartbeat()
                    cmd = self.check_remote_command()
                    if cmd and cmd != "none":
                        print(f"[FirebaseSync] Received remote command: {cmd}")
                        callback(cmd)
                    if message_callback:
                        msg = self.check_remote_message()
                        if msg:
                            print(f"[FirebaseSync] Received remote message: {msg}")
                            self.clear_remote_message()
                            message_callback(msg)
                except Exception as e:
                    print(f"[FirebaseSync] Poller error: {e}")
                time.sleep(interval)

        threading.Thread(target=poller, daemon=True).start()
        print(f"[System] Firebase Heartbeat & Remote Command poller started (Interval: {interval}s)")

    def fetch_live_statuses(self):
        try:
            data = self._request("devices.json", method="GET", timeout=10)
            if not isinstance(data, dict):
                return {}
            result = {}
            for key, dev in data.items():
                if key == "__v5_checklist":
                    continue
                if not isinstance(dev, dict):
                    continue
                mid = dev.get("deviceId") or key
                result[mid] = {
                    "name": dev.get("name") or mid,
                    "action": dev.get("action") or "Logout",
                    "status": dev.get("status") or "OK",
                    "lastSeen": dev.get("lastSeen") or dev.get("lastHeartbeat") or "",
                    "lastHeartbeat": dev.get("lastHeartbeat") or "",
                    "battery": dev.get("battery"),
                    "username": dev.get("username") or "Unknown",
                }
            return result
        except Exception as e:
            print(f"[FirebaseSync] fetch_live_statuses error: {e}")
            return {}
