import sys
import os
import ctypes
from ctypes import wintypes
import atexit
import threading
import logging
from logging.handlers import RotatingFileHandler

# --- เริ่ม: บังคับให้โปรแกรมใช้โฟลเดอร์ปัจจุบันของตัวเองเป็น Working Directory ---
if getattr(sys, 'frozen', False):
    application_path = os.path.dirname(sys.executable)
else:
    application_path = os.path.dirname(os.path.abspath(__file__))
os.chdir(application_path)
# --- จบ: การตั้งค่าโฟลเดอร์ ---

# Ensure the scratch dir is in PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.core.database import DatabaseManager
from src.core.firebase_sync import FirebaseSync
from src.ui.login_window import LoginWindow

from src.ui.timer_window import TimerWindow
from src.ui.dashboard_window import DashboardWindow
from src.ui.mode_selection_window import ModeSelectionWindow
from src.core.security_utils import SecurityManager
from src.core.updater import Updater

class LoggerWriter:
    """
    คลาสสำหรับรับข้อมูลจาก stdout/stderr และส่งต่อไปยังระบบ logging ควบคู่กับการแสดงผลบน Console จริง
    """
    def __init__(self, logger, level, original_stream):
        self.logger = logger
        self.level = level
        self.original_stream = original_stream
        self._line_buffer = ""

    def write(self, message):
        if self.original_stream:
            self.original_stream.write(message)
            self.original_stream.flush()

        if message == '\n':
            if self._line_buffer:
                self.logger.log(self.level, self._line_buffer.rstrip('\r\n'))
                self._line_buffer = ""
            return
        
        lines = message.split('\n')
        for i, line in enumerate(lines):
            if i == len(lines) - 1:
                self._line_buffer += line
            else:
                full_line = self._line_buffer + line
                self.logger.log(self.level, full_line.rstrip('\r\n'))
                self._line_buffer = ""

    def flush(self):
        if self.original_stream:
            self.original_stream.flush()
        if self._line_buffer:
            self.logger.log(self.level, self._line_buffer.rstrip('\r\n'))
            self._line_buffer = ""

def setup_logging():
    """
    ตั้งค่าการบันทึก Log ลงไฟล์ .sys_data/app.log แบบหมุนเวียน (Rotating File Handler)
    และทำการ redirect stdout / stderr ทั้งหมดเข้าสู่ระบบ Log
    """
    log_dir = ".sys_data"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
        
    log_file = os.path.join(log_dir, "app.log")
    
    logger = logging.getLogger("KioskSystem")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    
    # กำหนด Rotating File Handler ขนาดสูงสุด 1MB จำนวนสูงสุด 3 ไฟล์
    file_handler = RotatingFileHandler(log_file, maxBytes=1024*1024, backupCount=3, encoding="utf-8")
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    # Redirect sys.stdout และ sys.stderr
    sys.stdout = LoggerWriter(logger, logging.INFO, sys.__stdout__)
    sys.stderr = LoggerWriter(logger, logging.ERROR, sys.__stderr__)

def get_screen_center():
    """
    คำนวณหาจุดกึ่งกลางของหน้าจอ (Windows)
    """
    user32 = ctypes.windll.user32
    screen_width = user32.GetSystemMetrics(0)
    screen_height = user32.GetSystemMetrics(1)
    return screen_width // 2, screen_height // 2

def main():
    # 📝 ตั้งค่าระบบบันทึก Log
    setup_logging()
    
    # 📢 เริ่มต้นการทำงานของโปรแกรม
    print(f"[System] Starting Kiosk Modern Login System (Version: {Updater.CURRENT_VERSION})...")
    
    # 🛡️ เริ่มระบบ Auto-Update เงียบๆ (Silent Update)
    def bg_update_check():
        print(f"[System] Checking for updates in background...")
        has_update, new_version, release_data = Updater.check_for_updates(Updater.CURRENT_VERSION)
        if has_update:
            print(f"[System] New version {new_version} found! Downloading and updating...")
            Updater.download_and_update(release_data)
            
    update_thread = threading.Thread(target=bg_update_check, daemon=True)
    update_thread.start()
    
    # 📏 คำนวณหาจุดกึ่งกลางหน้าจอเพื่อความสวยงามในการแสดงผล
    center_x, center_y = get_screen_center()
    print(f"[System] Screen center coordinate: X={center_x}, Y={center_y}")
    
    # ฐานข้อมูลและระบบซิงค์ข้อมูล (Firebase Realtime Database)
    db_manager = DatabaseManager()
    google_sync = FirebaseSync(db_manager)
    
    # 🆙 ตั้งค่าให้โปรแกรมรันอัตโนมัติเมื่อเปิดเครื่อง (Register Auto-Startup)
    SecurityManager.register_startup()
    
    active_app = None
    active_session = {"username": None, "session_id": None, "logged_out": False}
    session_lock = threading.Lock()

    def flush_shutdown_logout(reason="Windows Shutdown/Restart"):
        with session_lock:
            uname = active_session.get("username")
            sid = active_session.get("session_id")
            if not uname or active_session.get("logged_out"):
                return
            active_session["logged_out"] = True
        print(f"[ShutdownHook] Auto-logging out {uname} ({reason})...")
        try:
            if sid is not None:
                db_manager.end_session(sid)
        except Exception:
            pass
        google_sync.log_remote_event_sync(
            uname,
            "Logout",
            f"Auto-logged out on {reason}",
            status="OK",
            timeout=3,
        )

    def start_windows_shutdown_listener():
        """Hidden Win32 window listening for WM_QUERYENDSESSION / WM_ENDSESSION."""
        def _msg_loop():
            try:
                WM_QUERYENDSESSION = 0x0011
                WM_ENDSESSION = 0x0016
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                WNDPROC = ctypes.WINFUNCTYPE(
                    ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long,
                    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
                )

                def wnd_proc(hwnd, msg, wparam, lparam):
                    if msg in (WM_QUERYENDSESSION, WM_ENDSESSION):
                        flush_shutdown_logout("Windows Shutdown/Logoff")
                        return 1
                    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

                class WNDCLASSW(ctypes.Structure):
                    _fields_ = [
                        ("style", wintypes.UINT),
                        ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE),
                        ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR),
                        ("lpszClassName", wintypes.LPCWSTR),
                    ]

                hinst = kernel32.GetModuleHandleW(None)
                cls_name = "KioskV5ShutdownWatcher"
                proc_ref = WNDPROC(wnd_proc)
                wc = WNDCLASSW()
                wc.lpfnWndProc = proc_ref
                wc.hInstance = hinst
                wc.lpszClassName = cls_name
                user32.RegisterClassW(ctypes.byref(wc))

                hwnd = user32.CreateWindowExW(
                    0, cls_name, cls_name, 0, 0, 0, 0, 0, None, None, hinst, None
                )
                if not hwnd:
                    return
                # Tell Windows we prefer to be notified early during shutdown
                try:
                    kernel32.SetProcessShutdownParameters(0x3FF, 0)
                except Exception:
                    pass
                msg = wintypes.MSG()
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            except Exception as exc:
                print(f"[ShutdownHook] Listener error: {exc}")

        threading.Thread(target=_msg_loop, daemon=True).start()

    atexit.register(lambda: flush_shutdown_logout("App Exit"))
    start_windows_shutdown_listener()

    def handle_remote_command(command):
        nonlocal active_app
        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        if command == 'logout':
            print("[RemoteCmd] Executing remote logout...")
            google_sync.set_remote_command(machine_id, 'none')
            if active_app and not isinstance(active_app, LoginWindow):
                def do_logout():
                    active_app.action = 'logout'
                    active_app.destroy()
                try:
                    active_app.after(0, do_logout)
                except Exception:
                    pass
            else:
                print("[RemoteCmd] Already on LoginWindow; skipping destroy to keep kiosk locked.")
        elif command == 'shutdown':
            print("[RemoteCmd] Executing remote shutdown...")
            google_sync.set_remote_command(machine_id, 'none')
            google_sync.log_remote_event("SYSTEM", "Logout", f"Remote Shutdown executed on {machine_id}", status="OK", target_device_id=machine_id)
            SecurityManager.disable_all_security()
            SecurityManager.disconnect_wifi()
            SecurityManager.forget_wifi("SPCx")
            os.system("shutdown /s /t 5")
            if active_app:
                def do_shutdown():
                    active_app.user_data = {'action': 'shutdown'}
                    active_app.action = 'shutdown'
                    active_app.destroy()
                try:
                    active_app.after(0, do_shutdown)
                except Exception:
                    pass
        elif command == 'update':
            print("[RemoteCmd] Executing remote update check...")
            google_sync.set_remote_command(machine_id, 'none')
            
            def remote_update_task():
                has_update, new_version, release_data = Updater.check_for_updates(Updater.CURRENT_VERSION)
                if has_update:
                    print(f"[RemoteCmd] New version {new_version} found! Downloading and updating...")
                    Updater.download_and_update(release_data)
                else:
                    print("[RemoteCmd] System is already on the latest version.")
            
            threading.Thread(target=remote_update_task, daemon=True).start()

    def handle_remote_message(message):
        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        def _show_popup():
            try:
                title = f"🚨 แจ้งเตือนจากผู้ดูแลระบบ ({machine_id})"
                body = f"{message}\n\n— ระบบติดตามเครื่องโน้ตบุ๊ก วิชาการ —"
                # MB_OK (0x0) | MB_ICONWARNING (0x30) | MB_SYSTEMMODAL (0x1000) | MB_SETFOREGROUND (0x10000) | MB_TOPMOST (0x40000)
                ctypes.windll.user32.MessageBoxW(0, body, title, 0x00051030)
                google_sync.log_remote_event(
                    "SYSTEM",
                    "Message Read",
                    f"User acknowledged alert: {message[:80]}",
                    status="OK",
                    target_device_id=machine_id,
                    update_device=False,
                )
            except Exception as e:
                print(f"[RemoteMsg] Failed to show popup: {e}")
        threading.Thread(target=_show_popup, daemon=True).start()

    # เปิดระบบ Heartbeat + รอรับคำสั่งรีโมท (logout/shutdown/update) + ข้อความ Popup ทุกๆ 30 วินาที
    google_sync.start_command_poller(callback=handle_remote_command, interval=30, message_callback=handle_remote_message)
    
    # เปิดระบบสายลับ ดักยิงข้อมูลค้างท่อเมื่อมีเน็ตทุกๆ 30 วินาที
    google_sync.start_flush_poller(interval=30)
    
    # 🧹 เคลียร์สถานะค้าง (เผื่อกรณีเครื่องดับผิดปกติ) ก่อนเข้าสู่หน้า Login วนลูป
    machine_id_now = os.environ.get('COMPUTERNAME', 'Unknown')
    google_sync.log_remote_event("SYSTEM", "System Ready", "App started. Cleared stuck sessions.", status="OK", target_device_id=machine_id_now)
    
    session_status = "OK"
    network_check_thread = None

    def bg_network_check():
        nonlocal session_status
        print("[System] Background network bootstrap and geofence scan started...")
        SecurityManager.ensure_network()
        is_at_school = SecurityManager.is_near_school_wifi()
        if not is_at_school:
            session_status = "ALARM"
            connected_ssid = SecurityManager.get_connected_ssid()
            google_sync.log_remote_event("SYSTEM", "!!! LOCATION ALERT !!!", f"OUTSIDE SCHOOL. Connected to: {connected_ssid}", status="ALARM")
        else:
            session_status = "OK"
        print(f"[System] Background network check completed. Status: {session_status}")

    while True:
        # 📡 ทุกครั้งที่เริ่มรอบใหม่ ให้ทำสแกนเครือข่ายและ Geofencing แบบอิงเบื้องหลัง (Background thread)
        session_status = "OK"
        network_check_thread = threading.Thread(target=bg_network_check, daemon=True)
        network_check_thread.start()
        
        # ดึงรายชื่อนักศึกษาจาก Google Sheets มาเก็บไว้ในเครื่อง (ทำงานเบื้องหลัง)
        google_sync.sync_users_background()
        
        # 🔑 แสดงหน้าต่าง Login ให้ผู้ใช้กรอกชื่อ/รหัส
        login_app = LoginWindow(db_manager, google_sync)
        active_app = login_app
        login_app.mainloop()
        
        # รับข้อมูลผู้ใช้หลังจากปิดหน้า Login
        user = login_app.user_data
        if not user:
            print("Application closed with no login.")
            break
            
        action = user.get('action')
        
        # ⚠️ กรณีแอดมินใช้คำสั่งพิเศษ (ปิดเครื่อง/ปิดโปรแกรมด่วน)
        if action == 'shutdown':
            print("System shutting down...")
            break
        elif action == 'kill_switch':
            print("System killed. Exiting.")
            break
        else:
            # ✅ กรณีล็อกอินสำเร็จ (แอดมินหรือนักศึกษา)
            username = user.get('username')
            print(f"Logged in: {username}")
            
            # บันทึกเวลาเริ่มใช้งานลงในฐานข้อมูลเครื่อง
            machine_id = os.environ.get('COMPUTERNAME', 'Local-PC')
            session_id = db_manager.start_session(username, machine_id)
            with session_lock:
                active_session["username"] = username
                active_session["session_id"] = session_id
                active_session["logged_out"] = False
            
            def _clear_active_session():
                with session_lock:
                    active_session["username"] = None
                    active_session["session_id"] = None
                    active_session["logged_out"] = True

            # 🛣️ การแยกเส้นทาง: แอดมิน VS นักศึกษา
            if user.get('bypass'):
                # 🛠️ สำหรับแอดมิน: ให้เลือกโหมด Dashboard หรือ Timer
                print(f"[Admin] User {username} detected. Choosing mode...")
                
                # ส่ง Log อย่างเดียว ไม่ต้องตัดเน็ตแอดมิน
                google_sync.log_remote_event(username, "Login", f"Admin logged in on {machine_id}", status=session_status)
                
                selector = ModeSelectionWindow(username)
                active_app = selector
                selected_mode = selector.run()
                
                if selected_mode == 'logout':
                    google_sync.log_remote_event(username, "Logout", f"Admin logged out from mode selection on {machine_id}", status="OK")
                    db_manager.end_session(session_id); _clear_active_session()
                    continue
                
                if selected_mode == 'dashboard':
                    # เข้าหน้าจอมอนิเตอร์ของแอดมิน
                    print(f"[Admin] Entering Dashboard")
                    dash_app = DashboardWindow(user, db_manager, google_sync)
                    active_app = dash_app
                    dash_action = dash_app.run()
                    
                    # กรณีแอดมินกดปุ่มสลับไปโหมดจับเวลา (Timer) จาก Dashboard
                    if dash_action == 'switch_to_timer':
                        print(f"[Admin] Switching to Timer Mode from Dashboard")
                        timer_app = TimerWindow(user, google_sync)
                        active_app = timer_app
                        timer_action = timer_app.run()
                        db_manager.end_session(session_id); _clear_active_session()
                        if timer_action in ['logout', 'timeout']:
                            continue
                        break
                    
                    db_manager.end_session(session_id); _clear_active_session()
                    if dash_action == 'logout':
                        continue
                    break
                else:
                    # แอดมินเลือกโหมดจับเวลาปกติ
                    print(f"[Admin] Entering Timer Mode")
                    timer_app = TimerWindow(user, google_sync)
                    active_app = timer_app
                    timer_action = timer_app.run()
                    db_manager.end_session(session_id); _clear_active_session()
                    if timer_action in ['logout', 'timeout']:
                        continue
                    break
            else:
                # 👨‍🎓 สำหรับนักศึกษา: บังคับใช้ระบบสลับ WiFi
                print(f"[User] User {username} detected. Disconnecting from SPCx...")
                
                # 1. ส่ง Log ล็อกอินไป Google ก่อน (ต้องรีบทำก่อนเน็ตตัด)
                google_sync.log_remote_event(username, "Login", f"Student logged in on {machine_id}", status=session_status)
                
                # 2. เริ่มนับถอยหลัง 30 วิเบื้องหลังเพื่อตัดเน็ต SPCx (ให้นักศึกษาต่อ staff_1X เอง)
                SecurityManager.delayed_forget_wifi("SPCx", delay=30)
                
                print(f"[User] Opening Timer for {username}")
                # 3. เปิดหน้าจอจับเวลานักศึกษา
                timer_app = TimerWindow(user, google_sync)
                active_app = timer_app
                timer_action = timer_app.run()
                
                # บันทึกเวลาเลิกใช้งาน
                db_manager.end_session(session_id); _clear_active_session()
                
                if timer_action in ['logout', 'timeout']:
                    print("Logging out, reopening login screen...")
                    continue
                else:
                    break

if __name__ == "__main__":
    main()
