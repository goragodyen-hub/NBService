"""
uninstall.py — Kiosk Login System V3 PRO Uninstaller
สคริปต์ถอนการติดตั้งแบบ GUI พร้อม UAC Elevation อัตโนมัติ
"""

import ctypes
import sys
import os
import subprocess
import winreg
import shutil
import threading
import tkinter as tk
from tkinter import ttk


# ─── UAC: ขอสิทธิ์ Admin ถ้ายังไม่ได้รับ ─────────────────────────────────────
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except:
        return False


def elevate():
    """Re-launch ตัวเองพร้อม UAC elevation"""
    script = os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else sys.argv[0])
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", script, None, None, 1
    )
    sys.exit(0)


# ─── Uninstall Steps ──────────────────────────────────────────────────────────

def step_kill_process(log):
    log("🔴 [1/6] ปิดโปรเซสที่ทำงานอยู่...")
    targets = [
        "LoginSystem_V5.exe",
        "LoginSystem_V5",
        "LoginSystem_V4.exe",
        "LoginSystem_V4",
        "LoginSystem_V3_PRO.exe",
    ]
    for name in targets:
        subprocess.run(
            ["taskkill", "/f", "/im", name],
            capture_output=True
        )
    log("     ✓ Done\n")


def step_remove_registry_run(log):
    log("📋 [2/6] ลบ Registry Auto-Run Keys...")
    run_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    keys_to_delete = ["LoginSystem", "ComCenterClient", "KioskLoginSystem"]

    for hive_name, hive in [("HKCU", winreg.HKEY_CURRENT_USER), ("HKLM", winreg.HKEY_LOCAL_MACHINE)]:
        try:
            key = winreg.OpenKey(hive, run_path, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
            for val in keys_to_delete:
                try:
                    winreg.DeleteValue(key, val)
                    log(f"     ✓ ลบ {hive_name}\\Run\\{val}")
                except FileNotFoundError:
                    log(f"     ℹ️  {hive_name}\\Run\\{val} — ไม่พบ (ข้ามไป)")
                except Exception as e:
                    log(f"     ⚠️  {hive_name}\\Run\\{val} — {e}")
            winreg.CloseKey(key)
        except FileNotFoundError:
            log(f"     ℹ️  {hive_name}\\Run — ไม่พบ key (ข้ามไป)")
        except Exception as e:
            log(f"     ⚠️  {hive_name}\\Run — {e}")
    log("")


def step_remove_policy_registry(log):
    log("🔓 [3/6] คืนค่า Policy Registry (Task Manager, etc.)...")
    entries = [
        # (hive, hive_name, path, value_name)
        (winreg.HKEY_CURRENT_USER,  "HKCU",
         r"Software\Microsoft\Windows\CurrentVersion\Policies\System",
         "DisableTaskMgr"),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM",
         r"Software\Microsoft\Windows\CurrentVersion\Policies\System",
         "DisableTaskMgr"),
    ]

    for hive, hive_name, path, val_name in entries:
        try:
            key = winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
            try:
                winreg.DeleteValue(key, val_name)
                log(f"     ✓ ลบ {hive_name}\\...\\{val_name} (Task Manager คืนค่าปกติแล้ว)")
            except FileNotFoundError:
                log(f"     ℹ️  {hive_name}\\...\\{val_name} — ไม่พบ (ข้ามไป)")
            except Exception as e:
                log(f"     ⚠️  {hive_name}\\...\\{val_name} — {e}")
            winreg.CloseKey(key)
        except FileNotFoundError:
            log(f"     ℹ️  {hive_name}\\...Policies\\System — ไม่พบ key (ข้ามไป)")
        except Exception as e:
            log(f"     ⚠️  {hive_name}\\...Policies\\System — {e}")
    log("")


def step_remove_task_scheduler(log):
    log("🗓️  [4/6] ลบ Scheduled Task (Auto-Startup)...")
    task_names = ["KioskLoginSystem"]
    for task in task_names:
        # ตรวจสอบก่อนว่า task มีอยู่จริง
        check = subprocess.run(
            ["schtasks", "/query", "/tn", task],
            capture_output=True, text=True
        )
        if check.returncode != 0:
            log(f"     ℹ️  Task '{task}' — ไม่พบ (ข้ามไป)")
            continue

        result = subprocess.run(
            ["schtasks", "/delete", "/tn", task, "/f"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            log(f"     ✓ ลบ Task '{task}' สำเร็จ")
        else:
            log(f"     ⚠️  ลบ Task '{task}' ล้มเหลว: {result.stderr.strip()}")
    log("")


def step_remove_firewall(log):
    log("🛡️  [5/6] ลบ Firewall Rules...")
    rule_names = ["KioskLoginSystem"]
    for rule in rule_names:
        # ตรวจสอบก่อนว่า rule มีอยู่จริง
        check = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule}"],
            capture_output=True, text=True
        )
        # ถ้าไม่เจอ rule จะ return ข้อความ "No rules match the specified criteria"
        if "No rules match" in check.stdout or check.returncode != 0:
            log(f"     ℹ️  Rule '{rule}' — ไม่พบ (ข้ามไป)")
            continue

        result = subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rule}"],
            capture_output=True, text=True
        )
        if "Ok." in result.stdout:
            log(f"     ✓ ลบ Rule '{rule}' สำเร็จ")
        else:
            log(f"     ⚠️  ลบ Rule '{rule}' ล้มเหลว: {result.stdout.strip()}")
    log("")


def step_remove_local_data(log):
    log("🗑️  [6/6] ลบข้อมูล Cache และฐานข้อมูลท้องถิ่น...")

    # รากของโปรแกรม — ต้องใช้ sys.executable เมื่อ frozen (.exe)
    # แต่ถ้า run จาก .py ให้ใช้ argv[0] แทน
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base_dir = os.path.dirname(os.path.abspath(sys.argv[0]))

    targets = [
        os.path.join(base_dir, ".sys_data"),
        os.path.join(base_dir, "config.json"),
        os.path.join(base_dir, "src", "core", "database.db"),
    ]

    for path in targets:
        if os.path.isdir(path):
            try:
                shutil.rmtree(path)
                log(f"     ✓ ลบโฟลเดอร์ {os.path.basename(path)}/")
            except Exception as e:
                log(f"     ⚠️  ลบ {os.path.basename(path)}/ ล้มเหลว: {e}")
        elif os.path.isfile(path):
            try:
                os.remove(path)
                log(f"     ✓ ลบไฟล์ {os.path.basename(path)}")
            except Exception as e:
                log(f"     ⚠️  ลบ {os.path.basename(path)} ล้มเหลว: {e}")
        else:
            log(f"     ℹ️  {os.path.basename(path)} — ไม่พบ (ข้ามไป)")
    log("")


# ─── GUI ──────────────────────────────────────────────────────────────────────

class UninstallerApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Kiosk Login System V5 — Uninstaller")
        self.geometry("620x520")
        self.resizable(False, False)
        self.configure(bg="#0f172a")

        # ── Header ──────────────────────────────────────────────────────────
        header = tk.Frame(self, bg="#1e293b", pady=18)
        header.pack(fill="x")

        tk.Label(
            header,
            text="🗑️  Kiosk Login System V5 (V3/V4/V5 Cleaner)",
            font=("Segoe UI", 16, "bold"),
            bg="#1e293b", fg="#f8fafc"
        ).pack()

        tk.Label(
            header,
            text="Uninstaller — ถอนการติดตั้งและล้างข้อมูลทั้งหมด",
            font=("Segoe UI", 10),
            bg="#1e293b", fg="#94a3b8"
        ).pack()

        # ── Buttons ─────────────────────────────────────────────────────────
        btn_frame = tk.Frame(self, bg="#0f172a", pady=12)
        btn_frame.pack(side="bottom", fill="x", padx=16)

        self.btn_start = tk.Button(
            btn_frame,
            text="🚀  เริ่มถอนการติดตั้ง",
            font=("Segoe UI", 11, "bold"),
            bg="#ef4444", fg="white",
            activebackground="#b91c1c", activeforeground="white",
            relief="flat", cursor="hand2", padx=20, pady=10,
            command=self.start_uninstall
        )
        self.btn_start.pack(side="left")

        self.btn_close = tk.Button(
            btn_frame,
            text="✖  ปิด",
            font=("Segoe UI", 10),
            bg="#334155", fg="#cbd5e1",
            activebackground="#1e293b", activeforeground="white",
            relief="flat", cursor="hand2", padx=16, pady=10,
            command=self.destroy
        )
        self.btn_close.pack(side="right")

        # ── Progress Bar ────────────────────────────────────────────────────
        pb_frame = tk.Frame(self, bg="#0f172a", padx=16, pady=4)
        pb_frame.pack(side="bottom", fill="x")

        self.progress = ttk.Progressbar(pb_frame, orient="horizontal", mode="determinate", length=588)
        self.progress.pack()

        style = ttk.Style(self)
        style.theme_use("default")
        style.configure(
            "TProgressbar",
            troughcolor="#1e293b",
            background="#10b981",
            thickness=8
        )

        # ── Log Box ─────────────────────────────────────────────────────────
        log_frame = tk.Frame(self, bg="#0f172a", padx=16, pady=12)
        log_frame.pack(side="top", fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame,
            bg="#0d1117", fg="#e2e8f0",
            font=("Consolas", 10),
            bd=0, relief="flat",
            state="disabled",
            wrap="word",
            insertbackground="white"
        )
        scrollbar = tk.Scrollbar(log_frame, command=self.log_text.yview, bg="#1e293b")
        self.log_text.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)

        # ── Message queue สำหรับ thread-safe UI update ──────────────────────
        self._msg_queue = []
        self._poll_messages()

        # ── Initial log ──────────────────────────────────────────────────────
        self.log("=" * 58)
        self.log("  Kiosk Login System V3 PRO — Uninstaller")
        self.log("  กดปุ่ม 'เริ่มถอนการติดตั้ง' เพื่อดำเนินการ")
        self.log("=" * 58)
        self.log("")
        self.log("รายการที่จะดำเนินการ:")
        self.log("  [1] ปิดโปรเซสที่ทำงานอยู่")
        self.log("  [2] ลบ Registry Auto-Run Keys")
        self.log("  [3] คืนค่า Policy Registry (Task Manager)")
        self.log("  [4] ลบ Scheduled Task (KioskLoginSystem)")
        self.log("  [5] ลบ Firewall Rules (KioskLoginSystem)")
        self.log("  [6] ลบ .sys_data/, config.json, database.db")
        self.log("")

    def _poll_messages(self):
        """
        [Bug Fix] Thread-safe UI update — tkinter ต้องอัปเดต UI จาก main thread เท่านั้น
        ใช้ after() loop poll message queue ที่ background thread เขียนไว้แทน
        """
        while self._msg_queue:
            msg_type, payload = self._msg_queue.pop(0)
            if msg_type == "log":
                self._write_log(payload)
            elif msg_type == "progress":
                self.progress["value"] = payload
            elif msg_type == "done":
                self._write_log("=" * 58)
                self._write_log("  ✅ ถอนการติดตั้งสำเร็จ!")
                self._write_log("  คุณสามารถลบโฟลเดอร์นี้ทิ้งได้ทันทีครับ")
                self._write_log("=" * 58)
                self.btn_start.configure(state="disabled", text="✅  เสร็จสิ้น", bg="#10b981")
                self.btn_close.configure(text="✖  ปิดหน้าต่าง", bg="#10b981", fg="white")
        self.after(50, self._poll_messages)

    def _write_log(self, msg: str):
        """เขียน log ลง Text widget — เรียกได้จาก main thread เท่านั้น"""
        self.log_text.configure(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def log(self, msg: str):
        """Thread-safe log — background thread ใช้ตัวนี้ได้อย่างปลอดภัย"""
        if threading.current_thread() is threading.main_thread():
            self._write_log(msg)
        else:
            self._msg_queue.append(("log", msg))

    def start_uninstall(self):
        self.btn_start.configure(state="disabled", text="⏳  กำลังดำเนินการ...")
        threading.Thread(target=self._run_steps, daemon=True).start()

    def _run_steps(self):
        steps = [
            step_kill_process,
            step_remove_registry_run,
            step_remove_policy_registry,
            step_remove_task_scheduler,
            step_remove_firewall,
            step_remove_local_data,
        ]

        total = len(steps)
        for i, step_fn in enumerate(steps):
            step_fn(self.log)  # log() เป็น thread-safe แล้ว
            self._msg_queue.append(("progress", int((i + 1) / total * 100)))

        self._msg_queue.append(("done", None))


# ─── Entry Point ─────────────────────────────────────────────────────────────

def main():
    if not is_admin():
        elevate()
        return

    app = UninstallerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
