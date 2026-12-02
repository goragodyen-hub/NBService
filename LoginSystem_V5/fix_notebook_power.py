"""
Fix_Notebook_Power.py — 1-Click Windows Power & WiFi Fixer for LoginSystem V5
Automatically disables:
  1. Device Manager WiFi Power Management ("Allow the computer to turn off this device to save power")
  2. Windows Power Plan WiFi Power Saving & AC Sleep Timeout
  3. Task Scheduler "KioskLoginSystem" AC-Only / Stop-on-Battery / 3-day Execution Limit
"""

import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
import winreg


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def elevate():
    script = os.path.abspath(sys.executable if getattr(sys, "frozen", False) else sys.argv[0])
    ctypes.windll.shell32.ShellExecuteW(None, "runas", script, None, None, 1)
    sys.exit(0)


def run_cmd(cmd):
    return subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def step_disable_wifi_power_mgmt(log):
    log("📶 [1/3] ปิดโหมดประหยัดไฟการ์ด WiFi ใน Device Manager...")
    # Method A: PowerShell NetAdapterPowerManagement
    ps = (
        'powershell -NoProfile -Command "'
        "Get-NetAdapter -Physical | Where-Object { $_.InterfaceDescription -match 'Wi-Fi|Wireless|WLAN|802\\.11' -or $_.Name -match 'Wi-Fi|WLAN' } | "
        "ForEach-Object { "
        "  try { Set-NetAdapterPowerManagement -Name $_.Name -WakeOnMagicPacket Disabled -DeviceSleepOnDisconnect Disabled -ErrorAction SilentlyContinue } catch {}; "
        "  Write-Output ('ADAPTER:' + $_.Name + ' (' + $_.InterfaceDescription + ')') "
        '}"'
    )
    res = run_cmd(ps)
    found_any = False
    for line in (res.stdout or "").splitlines():
        if line.startswith("ADAPTER:"):
            found_any = True
            log(f"     ✓ พบการ์ด WiFi: {line.replace('ADAPTER:', '')}")

    # Method B: Registry PnPCapabilities = 24 (0x18 = Disable "Allow the computer to turn off this device to save power")
    class_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}"
    patched_reg = 0
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, class_path, 0, winreg.KEY_READ)
        sub_count = winreg.QueryInfoKey(root)[0]
        for i in range(sub_count):
            sub_name = winreg.EnumKey(root, i)
            if not sub_name.isdigit():
                continue
            try:
                sub = winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    f"{class_path}\\{sub_name}",
                    0,
                    winreg.KEY_READ | winreg.KEY_SET_VALUE,
                )
                desc = ""
                try:
                    desc = str(winreg.QueryValueEx(sub, "DriverDesc")[0])
                except FileNotFoundError:
                    pass
                lower_desc = desc.lower()
                if any(k in lower_desc for k in ("wi-fi", "wifi", "wireless", "wlan", "802.11", "ax2", "ac-")):
                    winreg.SetValueEx(sub, "PnPCapabilities", 0, winreg.REG_DWORD, 24)
                    patched_reg += 1
                    found_any = True
                    log(f"     ✓ ปิด Power Management (PnPCapabilities=24): {desc}")
                winreg.CloseKey(sub)
            except Exception:
                pass
        winreg.CloseKey(root)
    except Exception as e:
        log(f"     ⚠️ อ่าน Registry ไม่สำเร็จ: {e}")

    if not found_any:
        log("     ℹ️ ไม่พบการ์ด WiFi ในเครื่องนี้ (ข้ามไป)")
    else:
        log(f"     ✓ ตั้งค่าการ์ด WiFi เรียบร้อย ({patched_reg} รายการใน Registry)\n")


def step_configure_power_plan(log):
    log("🔋 [2/3] ตั้งค่า Windows Power Plan (WiFi Max Performance + ปิด AC Sleep)...")
    cmds = [
        ("ปิด Sleep ตอนเสียบปลั๊ก (AC = Never)", "powercfg /change standby-timeout-ac 0"),
        ("ปิด Hibernate ตอนเสียบปลั๊ก (AC = Never)", "powercfg /change hibernate-timeout-ac 0"),
        (
            "WiFi Power Saving (AC) = Maximum Performance",
            "powercfg /setacvalueindex SCHEME_CURRENT 19cbb8fa-5279-450e-9fac-8a3d5fedd0c1 12bbebe6-58d6-4636-95bb-3217ef867c1a 0",
        ),
        (
            "WiFi Power Saving (Battery) = Maximum Performance",
            "powercfg /setdcvalueindex SCHEME_CURRENT 19cbb8fa-5279-450e-9fac-8a3d5fedd0c1 12bbebe6-58d6-4636-95bb-3217ef867c1a 0",
        ),
        ("บันทึกและเปิดใช้งาน Power Plan ปัจจุบัน", "powercfg /setactive SCHEME_CURRENT"),
    ]
    for label, cmd in cmds:
        r = run_cmd(cmd)
        if r.returncode == 0:
            log(f"     ✓ {label}")
        else:
            log(f"     ⚠️ {label} ({r.stderr.strip() or 'skipped'})")
    log("")


def step_fix_task_scheduler(log):
    log("🗓️ [3/3] ปลดล็อกเงื่อนไขแบตเตอรี่ Task Scheduler (KioskLoginSystem)...")
    ps = (
        'powershell -NoProfile -Command "'
        "$t = Get-ScheduledTask -TaskName 'KioskLoginSystem' -ErrorAction SilentlyContinue; "
        "if ($t) { "
        "  $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 0); "
        "  Set-ScheduledTask -TaskName 'KioskLoginSystem' -Settings $s | Out-Null; "
        "  Write-Output 'TASK_OK' "
        "} else { Write-Output 'TASK_NOT_FOUND' }\""
    )
    r = run_cmd(ps)
    if "TASK_OK" in (r.stdout or ""):
        log("     ✓ ปลดล็อก AllowStartIfOnBatteries + DontStopIfGoingOnBatteries + ไม่จำกัด 3 วัน สำเร็จ!")
    elif "TASK_NOT_FOUND" in (r.stdout or ""):
        log("     ℹ️ ยังไม่พบ Task 'KioskLoginSystem' (ให้รัน LoginSystem_V5.exe 1 ครั้งก่อน)")
    else:
        log(f"     ⚠️ ไม่สามารถตั้งค่า Task ได้: {r.stderr.strip()}")
    log("")


class FixPowerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Fix Notebook Power & WiFi — LoginSystem V5")
        self.geometry("620x480")
        self.resizable(False, False)
        self.configure(bg="#2d54b8")

        header = tk.Frame(self, bg="#164bd8", pady=16)
        header.pack(fill="x")

        tk.Label(
            header,
            text="⚡ Fix Notebook Power & WiFi (V5 Tool)",
            font=("Segoe UI", 15, "bold"),
            bg="#164bd8",
            fg="#ffffff",
        ).pack()

        tk.Label(
            header,
            text="ปิดโหมดตัดไฟ WiFi ใน Device Manager + ปิด Sleep ตอนชาร์จ + ปลดล็อกแบต Task Scheduler",
            font=("Segoe UI", 9),
            bg="#164bd8",
            fg="#dcebff",
        ).pack(pady=(2, 0))

        body = tk.Frame(self, bg="#f5f7fc", padx=18, pady=14)
        body.pack(fill="both", expand=True, padx=14, pady=14)

        self.log_box = tk.Text(
            body,
            font=("Consolas", 10),
            bg="#ffffff",
            fg="#1e293b",
            relief="flat",
            padx=12,
            pady=10,
            height=15,
            state="disabled",
        )
        self.log_box.pack(fill="both", expand=True)

        btn_row = tk.Frame(body, bg="#f5f7fc")
        btn_row.pack(fill="x", pady=(12, 0))

        self.run_btn = tk.Button(
            btn_row,
            text="▶ เริ่มตั้งค่าอัตโนมัติ (1-Click Fix)",
            font=("Segoe UI", 11, "bold"),
            bg="#1455e6",
            fg="#ffffff",
            activebackground="#0e43c5",
            activeforeground="#ffffff",
            relief="flat",
            padx=18,
            pady=8,
            cursor="hand2",
            command=self._start_fix,
        )
        self.run_btn.pack(side="left")

        tk.Button(
            btn_row,
            text="ปิดหน้าต่าง",
            font=("Segoe UI", 10, "bold"),
            bg="#e2e8f0",
            fg="#334155",
            relief="flat",
            padx=16,
            pady=8,
            cursor="hand2",
            command=self.destroy,
        ).pack(side="right")

        self._log("พร้อมทำงาน! กดปุ่ม 'เริ่มตั้งค่าอัตโนมัติ' เพื่อแก้ทั้ง Device Manager, Power Plan และ Task Scheduler\n")

    def _log(self, msg):
        def append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, append)

    def _start_fix(self):
        self.run_btn.configure(state="disabled", text="⏳ กำลังตั้งค่า...")

        def worker():
            try:
                step_disable_wifi_power_mgmt(self._log)
                step_configure_power_plan(self._log)
                step_fix_task_scheduler(self._log)
                self._log("✅ เสร็จสมบูรณ์! แนะนำให้รีสตาร์ทเครื่อง 1 ครั้งเพื่อให้ค่า Device Manager มีผล 100%")
            except Exception as e:
                self._log(f"❌ เกิดข้อผิดพลาด: {e}")
            finally:
                self.after(0, lambda: self.run_btn.configure(state="normal", text="✓ ตั้งค่าเรียบร้อย (รันซ้ำได้)"))

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    if not is_admin():
        elevate()
    app = FixPowerApp()
    app.mainloop()
