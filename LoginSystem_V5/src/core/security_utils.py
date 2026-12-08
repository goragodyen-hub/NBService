import ctypes
import ctypes.wintypes
import winreg
import os
import sys
import subprocess
import threading
import time

# Windows Constants
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
LLKHF_ALTDOWN = 0x20

# Virtual Keys
VK_TAB = 0x09
VK_ESCAPE = 0x1B
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_F4 = 0x73
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_F1 = 0x70

# Structures
class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.wintypes.DWORD),
        ("scanCode", ctypes.wintypes.DWORD),
        ("flags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.wintypes.ULONG)),
    ]

# Callback Type
LowLevelKeyboardProc = ctypes.WINFUNCTYPE(
    ctypes.c_int, ctypes.c_int, ctypes.wintypes.WPARAM, ctypes.POINTER(KBDLLHOOKSTRUCT)
)

class SecurityManager:
    """ส่วนจัดการระบบความปลอดภัย: ทั้งการล็อกคีย์บอร์ด และการตั้งค่าระบบ Windows"""
    
    _hook = None # เก็บค่าตัวดักจับคีย์บอร์ด
    _proc = None # เก็บกระบวนการทำงานของ Callback
    
    @staticmethod
    def is_admin():
        try:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except:
            return False

    @staticmethod
    def set_task_manager_state(disabled=True):
        """🔧 สั่งปิด/เปิด Task Manager (Ctrl+Alt+Del) ผ่าน Registry ของ Windows"""
        if not SecurityManager.is_admin():
            print("[Security] Warning: Not running as Admin. Task Manager blocking may fail.")
        
        path = r"Software\Microsoft\Windows\CurrentVersion\Policies\System"
        value_name = "DisableTaskMgr"
        value_data = 1 if disabled else 0
        
        try:
            key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, value_name, 0, winreg.REG_DWORD, value_data)
            winreg.CloseKey(key)
        except Exception as e:
            print(f"[Security] Failed to update Registry: {e}")

    @staticmethod
    def setup_firewall():
        """🛡️ ตั้งค่า Firewall ของเครื่องให้ยอมรับโปรแกรมนี้ (เพื่อให้ส่งข้อมูลหา Google Sheets ได้)"""
        if not SecurityManager.is_admin():
            return False
            
        try:
            app_name = "KioskLoginSystem"
            exe_path = sys.executable
            
            # Add rule
            cmd = f'netsh advfirewall firewall add rule name="{app_name}" dir=in action=allow program="{exe_path}" enable=yes'
            subprocess.run(cmd, shell=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            print(f"[Security] Firewall rule '{app_name}' configured.")
            return True
        except Exception as e:
            print(f"[Security] Firewall setup failed: {e}")
            return False

    @staticmethod
    def connect_wifi():
        """📡 สั่งเชื่อมต่อ WiFi ชื่อ 'SPCx'
        
        ทำงานได้ 2 กรณี:
        - เครื่อง Admin: มีโปรไฟล์บันทึกอยู่แล้ว → connect ตรงได้เลย
        - เครื่องนักเรียน: ไม่มีโปรไฟล์ (ถูกลบไปแล้ว) → สร้าง XML + password ก่อน แล้วค่อย connect
        """
        ssid = "SPCx"
        password = "Powersupply"  # จำเป็นสำหรับเครื่องนักเรียนที่ไม่มีโปรไฟล์บันทึกไว้
        
        try:
            # ตรวจสอบว่ามีโปรไฟล์ SPC บันทึกอยู่ในเครื่องนี้ไหม
            check = subprocess.run(
                f'netsh wlan show profile name="{ssid}"',
                shell=True, capture_output=True, text=True
            , creationflags=subprocess.CREATE_NO_WINDOW)
            profile_exists = check.returncode == 0
            
            if not profile_exists:
                # ไม่มีโปรไฟล์ → สร้างใหม่พร้อม password (กรณีเครื่องนักเรียน)
                print(f"[Security] Profile '{ssid}' not found. Creating from template...")
                profile_xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{ssid}</name>
    <SSIDConfig>
        <SSID><name>{ssid}</name></SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{password}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""
                
                temp_path = os.path.join(os.environ.get('TEMP', '.'), 'spc_wifi.xml')
                with open(temp_path, 'w', encoding='utf-8') as f:
                    f.write(profile_xml)
                
                subprocess.run(
                    f'netsh wlan add profile filename="{temp_path}" user=all',
                    shell=True, capture_output=True
                , creationflags=subprocess.CREATE_NO_WINDOW)
                
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            else:
                # มีโปรไฟล์อยู่แล้ว → connect ตรงได้เลย (เร็วกว่า)
                print(f"[Security] Profile '{ssid}' already exists. Connecting directly...")
            
            # เชื่อมต่อ WiFi
            result = subprocess.run(
                f'netsh wlan connect name="{ssid}"',
                shell=True, capture_output=True, text=True
            , creationflags=subprocess.CREATE_NO_WINDOW)
            
            if result.returncode == 0:
                print(f"[Security] Connecting to WiFi '{ssid}'...")
                return True
            else:
                print(f"[Security] WiFi connect command failed: {result.stderr.strip()}")
                return False
                
        except Exception as e:
            print(f"[Security] WiFi connection failed: {e}")
            return False

    @staticmethod
    def disconnect_wifi():
        """🔌 สั่งตัดการเชื่อมต่อ WiFi ในปัจจุบัน"""
        try:
            result = subprocess.run('netsh wlan disconnect', shell=True, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                print("[Security] WiFi disconnected.")
                return True
            else:
                print(f"[Security] WiFi disconnect failed: {result.stderr.strip()} | {result.stdout.strip()}")
                return False
        except Exception as e:
            print(f"[Security] WiFi disconnect error: {e}")
            return False

    @staticmethod
    def forget_wifi(ssid="SPCx"):
        """🧹 สั่งให้ Windows 'ลืม' โปรไฟล์ WiFi (เพื่อให้นักศึกษาไปต่อ WiFi ตัวอื่นเอง)"""
        try:
            result = subprocess.run(f'netsh wlan delete profile name="{ssid}"', shell=True, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                print(f"[Security] WiFi profile '{ssid}' forgotten.")
                return True
            else:
                print(f"[Security] WiFi forget failed for '{ssid}': {result.stderr.strip()} | {result.stdout.strip()}")
                return False
        except Exception as e:
            print(f"[Security] WiFi forget error: {e}")
            return False

    @staticmethod
    def delayed_forget_wifi(ssid="SPCx", delay=30, notify_user=True):
        """⏳ ลบโปรไฟล์ WiFi แบบหน่วงเวลา (ทำงานอยู่เบื้องหลัง)
        
        ⚠️ ลบโปรไฟล์ SPCx เสมอ และถ้าเครื่องกำลังเกาะ SPCx อยู่ (หรือไม่ได้ต่อ WiFi)
        จะตัดการเชื่อมต่อและเด้ง Popup แจ้งผู้ใช้ให้ไปต่อ WiFi อื่น (เช่น staff_1X)
        """
        def _task():
            print(f"[Security] [{delay}s cleanup] Will disconnect & forget '{ssid}'...")
            time.sleep(delay)
            current_ssid = ""
            try:
                current_ssid = str(SecurityManager.get_connected_ssid() or "").strip()
            except Exception:
                pass

            on_target = current_ssid.lower() == str(ssid).strip().lower()
            no_wifi = current_ssid in ("", "Unknown", "None")

            if on_target or no_wifi:
                SecurityManager.disconnect_wifi()
            SecurityManager.forget_wifi(ssid)  # ลบโปรไฟล์ SPCx ทิ้งเสมอ
            print(f"[Security] Cleanup complete. '{ssid}' profile removed from this machine.")

            if notify_user and (on_target or no_wifi):
                try:
                    title = "📶 แจ้งเตือนการเชื่อมต่อ WiFi"
                    body = (
                        f"ระบบได้ตัดการเชื่อมต่อ WiFi ({ssid}) อัตโนมัติแล้ว\n\n"
                        "กรุณาเชื่อมต่อ WiFi อื่น (เช่น staff_1X หรือ Hotspot ส่วนตัว)\n"
                        "เพื่อใช้งานอินเทอร์เน็ตต่อครับ"
                    )
                    # MB_OK (0x0) | MB_ICONINFORMATION (0x40) | MB_SETFOREGROUND (0x10000) | MB_TOPMOST (0x40000)
                    ctypes.windll.user32.MessageBoxW(0, body, title, 0x00050040)
                except Exception as exc:
                    print(f"[Security] WiFi notify popup error: {exc}")
            
        thread = threading.Thread(target=_task, daemon=True)
        thread.start()

    @staticmethod
    def ensure_network():
        """⚙️ ขั้นตอนเตรียมความปลอดภัย: ตั้งค่า Firewall และต่อ WiFi SPCx"""
        print("[Security] Bootstrapping network and security rules...")
        SecurityManager.setup_firewall()
        
        # เฉพาะอยู่ในโรงเรียนค่อยพยายามต่อ WiFi SPCx (เพื่อไม่ให้เน็ตบ้านหลุด)
        if SecurityManager.is_near_school_wifi():
            SecurityManager.connect_wifi()
        else:
            print("[Security] Skipped connecting to SPCx. Machine is outside school area.")
            
        return True

    @classmethod
    def start_keyboard_hook(cls):
        """⌨️ เริ่มระบบดักจับคีย์บอร์ด (เพื่อบล็อก Alt+Tab, Win, Alt+F4)"""
        if cls._hook is not None:
            return

        def hook_callback(nCode, wParam, lParam):
            if nCode >= 0:
                kb = lParam.contents
                vk = kb.vkCode
                alt_down = kb.flags & LLKHF_ALTDOWN
                ctrl_down = (ctypes.windll.user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                shift_down = (ctypes.windll.user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)

                # --- EMERGENCY EXIT EXCEPTION ---
                # Allow Ctrl + Shift + F1 to pass through for the Kill Switch
                if vk == VK_F1 and ctrl_down and shift_down:
                    return ctypes.windll.user32.CallNextHookEx(cls._hook, nCode, wParam, lParam)

                # --- BLOCK LIST ---
                block = False
                
                # 1. Windows Keys
                if vk in (VK_LWIN, VK_RWIN):
                    block = True
                
                # 2. Alt + Tab
                if vk == VK_TAB and alt_down:
                    block = True
                
                # 3. Alt + F4
                if vk == VK_F4 and alt_down:
                    block = True
                
                # 4. Alt + Esc (Cycle windows)
                if vk == VK_ESCAPE and alt_down:
                    block = True
                
                # 5. Ctrl + Esc (Start menu)
                if vk == VK_ESCAPE and ctrl_down:
                    block = True

                if block:
                    return 1 # Consume the event

            return ctypes.windll.user32.CallNextHookEx(cls._hook, nCode, wParam, lParam)

        cls._proc = LowLevelKeyboardProc(hook_callback)
        cls._hook = ctypes.windll.user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, cls._proc, ctypes.windll.kernel32.GetModuleHandleW(None), 0
        )
        
        if cls._hook:
            print("[Security] Keyboard Hook installed (Blocking Alt+Tab, Win, Alt+F4, etc.)")
        else:
            print("[Security] Failed to install Keyboard Hook")

    @classmethod
    def stop_keyboard_hook(cls):
        """Removes the keyboard hook."""
        if cls._hook:
            ctypes.windll.user32.UnhookWindowsHookEx(cls._hook)
            cls._hook = None
            cls._proc = None
            print("[Security] Keyboard Hook removed")

    @classmethod
    def enable_all_security(cls):
        """Full hardening: Hook keys and disable Task Manager."""
        cls.start_keyboard_hook()
        cls.set_task_manager_state(disabled=True)

    @classmethod
    def disable_all_security(cls):
        """Restore system: Unhook keys and enable Task Manager."""
        cls.stop_keyboard_hook()
        cls.set_task_manager_state(disabled=False)
    @classmethod
    def register_startup(cls):
        """🆙 ตั้งค่าให้โปรแกรมรันอัตโนมัติเมื่อเปิดเครื่อง (ใช้ Task Scheduler เพื่อรองรับสิทธิ์ Admin)"""
        task_name = "KioskLoginSystem"
        
        # จัดการ Path ให้ถูกต้อง ทั้งกรณีรันผ่าน Python (source) และรันผ่านไฟล์ .exe (compiled)
        if getattr(sys, 'frozen', False):
            # กรณีรันผ่าน .exe
            app_path = os.path.abspath(sys.executable)
            tr_command = f'\\"{app_path}\\"'
        else:
            # กรณีรันผ่าน source (ต้องใช้ python.exe นำหน้า)
            python_exe = os.path.abspath(sys.executable)
            script_path = os.path.abspath(sys.argv[0])
            tr_command = f'\\"{python_exe}\\" \\"{script_path}\\"'

        try:
            # ลบ Task เก่าก่อน (ถ้ามี) เพื่อป้องกัน path ซ้ำ
            subprocess.run(
                f'schtasks /delete /tn "{task_name}" /f',
                shell=True, capture_output=True
            , creationflags=subprocess.CREATE_NO_WINDOW)
            
            # สร้าง Task ใหม่: รันตอน Logon ด้วยสิทธิ์สูงสุด (Admin)
            cmd = (
                f'schtasks /create /tn "{task_name}" '
                f'/tr "{tr_command}" '
                f'/sc onlogon /rl highest /f'
            )
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            
            if result.returncode == 0:
                # แก้ไขปัญหา Notebook/Laptop: ยกเลิกข้อจำกัด "ต้องเสียบสายชาร์จ (AC Power) ถึงจะรัน" โดยใช้ PowerShell
                ps_cmd = (
                    f'powershell -Command "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; '
                    f'Set-ScheduledTask -TaskName \'{task_name}\' -Settings $settings"'
                )
                subprocess.run(ps_cmd, shell=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
                
                print(f"[Security] Auto-startup (Task Scheduler) enabled for: {app_path}")
                # ลบ Registry Run key เก่าด้วย (เก็บกวาดของเวอร์ชั่นก่อนหน้า)
                try:
                    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
                    winreg.DeleteValue(key, task_name)
                    winreg.CloseKey(key)
                except:
                    pass
                return True
            else:
                print(f"[Security] Task Scheduler setup failed: {result.stderr.strip()}")
                return False
        except Exception as e:
            print(f"[Security] Failed to register startup: {e}")
            return False

    @staticmethod
    def unregister_startup():
        """Removes the auto-startup task from Task Scheduler."""
        task_name = "KioskLoginSystem"
        try:
            result = subprocess.run(
                f'schtasks /delete /tn "{task_name}" /f',
                shell=True, capture_output=True, text=True
            , creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                print("[Security] Auto-startup disabled (Task removed)")
            # ลบ Registry Run key เก่าด้วย (เผื่อค้างจากเวอร์ชั่นเก่า)
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
                winreg.DeleteValue(key, task_name)
                winreg.CloseKey(key)
            except:
                pass
            return True
        except Exception as e:
            print(f"[Security] Failed to unregister startup: {e}")
            return False

    @staticmethod
    def check_startup_status():
        """Checks if the auto-startup task is currently registered in Task Scheduler."""
        task_name = "KioskLoginSystem"
        try:
            result = subprocess.run(
                f'schtasks /query /tn "{task_name}"',
                shell=True, capture_output=True, text=True
            , creationflags=subprocess.CREATE_NO_WINDOW)
            return result.returncode == 0
        except Exception:
            return False
    @staticmethod
    def get_nearby_ssids():
        """🔍 สแกนหา SSID ของ WiFi ทั้งหมดรอบข้างเครื่อง"""
        try:
            # ใช้ encoding='cp874' สำหรับ Windows ภาษาไทย หรือ fallback เป็น utf-8
            try:
                result = subprocess.run(
                    'netsh wlan show networks', 
                    shell=True, capture_output=True, text=True, encoding='cp874'
                , creationflags=subprocess.CREATE_NO_WINDOW)
            except:
                result = subprocess.run(
                    'netsh wlan show networks', 
                    shell=True, capture_output=True, text=True
                , creationflags=subprocess.CREATE_NO_WINDOW)
            
            output = result.stdout
            ssids = []
            for line in output.splitlines():
                if "SSID" in line and ":" in line:
                    ssid = line.split(":", 1)[1].strip()
                    if ssid:
                        ssids.append(ssid)
            return ssids
        except Exception as e:
            print(f"[Security] WiFi scan failed: {e}")
            return []

    @staticmethod
    def get_connected_ssid():
        """🔗 ตรวจสอบชื่อ SSID ของ WiFi ที่กำลังเชื่อมต่ออยู่ในปัจจุบัน"""
        try:
            # ใช้ encoding='cp874' สำหรับ WiFi ภาษาไทย หรือ fallback เป็น utf-8
            try:
                result = subprocess.run(
                    'netsh wlan show interfaces', 
                    shell=True, capture_output=True, text=True, encoding='cp874'
                , creationflags=subprocess.CREATE_NO_WINDOW)
            except:
                result = subprocess.run(
                    'netsh wlan show interfaces', 
                    shell=True, capture_output=True, text=True
                , creationflags=subprocess.CREATE_NO_WINDOW)
            
            output = result.stdout
            for line in output.splitlines():
                if " SSID" in line and ":" in line and "BSSID" not in line:
                    ssid = line.split(":", 1)[1].strip()
                    return ssid if ssid else "None (Ethernet?)"
            return "Disconnected"
        except:
            return "Unknown"

    @staticmethod
    def is_near_school_wifi():
        """🏫 ตรวจสอบว่าเครื่องอยู่ในระยะของ WiFi โรงเรียนหรือไม่ (Geo-fencing)"""
        school_ssids = ["SPCx", "CD_Staff_1x", "cdstaff", "support"]
        nearby = SecurityManager.get_nearby_ssids()
        connected = SecurityManager.get_connected_ssid()
        
        # 1. ตรวจสอบจาก SSID รอบข้างที่สแกนเจอ
        found_nearby = [ssid for ssid in nearby if ssid in school_ssids]
        
        # 2. ตรวจสอบจากตัวที่กำลังเชื่อมต่ออยู่ (เผื่อกรณีเป็น Hidden SSID เช่น 'support')
        is_connected_to_school = connected in school_ssids
        
        if found_nearby or is_connected_to_school:
            found_names = list(set(found_nearby + ([connected] if is_connected_to_school else [])))
            print(f"[Security] School WiFi detected: {found_names}")
            return True
        else:
            print(f"[Security] WARNING: No school WiFi detected in range.")
            return False

# End of file
