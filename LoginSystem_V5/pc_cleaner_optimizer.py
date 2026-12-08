"""
PC Cleaner & Optimizer (1-Click GUI Tool)
Safely cleans Temp files, Delivery Optimization cache, Windows Update components (DISM),
and applies safe Windows 10/11 UI performance tweaks (Transparency, Widgets, Animations, Game DVR).
Never touches user Documents, Desktop, Downloads, browser passwords, or LoginSystem files.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext
import winreg


APP_TITLE = "PC Cleaner & Optimizer (1-Click)"
ROYAL_BG = "#eef3fc"
ROYAL_BLUE = "#2d54b8"
ROYAL_DARK = "#1c367c"
GREEN_BTN = "#16a34a"


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin():
    """Relaunch this executable/script with Administrator (UAC) privileges."""
    try:
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            exe = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv)
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        if ret > 32:
            sys.exit(0)
    except Exception:
        pass


def get_c_free_gb() -> float:
    try:
        usage = shutil.disk_usage("C:\\")
        return usage.free / (1024 ** 3)
    except Exception:
        return 0.0


def clean_folder(folder_path: str) -> tuple[int, int, int]:
    """Safely delete files/subdirs inside folder_path, skipping locked items."""
    deleted_files = 0
    deleted_bytes = 0
    skipped = 0
    if not folder_path or not os.path.exists(folder_path):
        return 0, 0, 0

    try:
        entries = list(os.scandir(folder_path))
    except Exception:
        return 0, 0, 0

    for entry in entries:
        try:
            if entry.is_file(follow_symlinks=False) or entry.is_symlink():
                sz = entry.stat(follow_symlinks=False).st_size
                os.unlink(entry.path)
                deleted_files += 1
                deleted_bytes += sz
            elif entry.is_dir(follow_symlinks=False):
                for root, dirs, files in os.walk(entry.path, topdown=False):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        try:
                            sz = os.path.getsize(fpath)
                            os.unlink(fpath)
                            deleted_files += 1
                            deleted_bytes += sz
                        except Exception:
                            skipped += 1
                    for dname in dirs:
                        try:
                            os.rmdir(os.path.join(root, dname))
                        except Exception:
                            pass
                try:
                    os.rmdir(entry.path)
                except Exception:
                    pass
        except Exception:
            skipped += 1
    return deleted_files, deleted_bytes, skipped


def set_reg_dword(hive, path: str, name: str, value: int) -> bool:
    try:
        key = winreg.CreateKey(hive, path)
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


def set_reg_sz(hive, path: str, name: str, value: str) -> bool:
    try:
        key = winreg.CreateKey(hive, path)
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


class CleanerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("620x610")
        self.root.resizable(False, False)
        self.root.configure(bg=ROYAL_BG)

        self.running = False

        # Header Banner
        header = tk.Frame(root, bg=ROYAL_BLUE, height=84)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="🧹 PC Cleaner & Optimizer",
            font=("Segoe UI", 17, "bold"),
            fg="white",
            bg=ROYAL_BLUE,
        ).pack(anchor="w", padx=20, pady=(14, 2))

        admin_txt = "🛡️ สิทธิ์ผู้ดูแลระบบ (Admin พร้อมทำงาน)" if is_admin() else "⚠️ ไม่มีสิทธิ์ Admin (บางรายการอาจข้าม)"
        tk.Label(
            header,
            text=f"ล้างไฟล์ขยะ + ปรับความลื่น Windows 10/11 ปลอดภัย 100%  |  {admin_txt}",
            font=("Segoe UI", 9),
            fg="#dbeafe",
            bg=ROYAL_BLUE,
        ).pack(anchor="w", padx=20)

        # Disk Info Card
        info_frame = tk.Frame(root, bg="white", highlightbackground="#cbd5e1", highlightthickness=1)
        info_frame.pack(fill="x", padx=18, pady=(14, 8))

        self.lbl_disk = tk.Label(
            info_frame,
            text=f"💾 พื้นที่ว่างไดรฟ์ C: ปัจจุบัน  {get_c_free_gb():.2f} GB",
            font=("Segoe UI", 11, "bold"),
            fg=ROYAL_DARK,
            bg="white",
            pady=10,
        )
        self.lbl_disk.pack(anchor="w", padx=14)

        # Options Card
        opt_frame = tk.LabelFrame(
            root,
            text=" เลือกรายการที่ต้องการทำ ",
            font=("Segoe UI", 10, "bold"),
            fg=ROYAL_DARK,
            bg="white",
            padx=14,
            pady=10,
        )
        opt_frame.pack(fill="x", padx=18, pady=6)

        self.var_temp = tk.BooleanVar(value=True)
        self.var_delivery = tk.BooleanVar(value=True)
        self.var_dism = tk.BooleanVar(value=True)
        self.var_tweaks = tk.BooleanVar(value=True)
        self.var_recycle = tk.BooleanVar(value=False)

        options = [
            (self.var_temp, "1. ล้างไฟล์ขยะ User Temp & Windows Temp (ปลอดภัย ข้ามไฟล์ที่ใช้งานอยู่)"),
            (self.var_delivery, "2. ล้างแคช Delivery Optimization (ไฟล์แบ่งปันอัปเดต Windows)"),
            (self.var_dism, "3. ล้างไฟล์อัปเดต Windows เก่า (DISM Component Cleanup · ใช้เวลา 1–4 นาที)"),
            (self.var_tweaks, "4. ปรับความลื่นไหล UI (ปิด Transparency, Widgets, Animations, Game DVR)"),
            (self.var_recycle, "5. ล้างถังขยะ (Empty Recycle Bin)  [ไม่ติ๊กไว้เป็นค่าเริ่มต้น]"),
        ]
        for var, text in options:
            tk.Checkbutton(
                opt_frame,
                text=text,
                variable=var,
                font=("Segoe UI", 9.5),
                bg="white",
                activebackground="white",
                fg="#1e293b",
                anchor="w",
            ).pack(fill="x", pady=2)

        # Action Button
        btn_frame = tk.Frame(root, bg=ROYAL_BG)
        btn_frame.pack(fill="x", padx=18, pady=(10, 6))

        self.btn_run = tk.Button(
            btn_frame,
            text="🚀 เริ่มล้างเครื่องและปรับแต่งเลย",
            font=("Segoe UI", 11, "bold"),
            bg=GREEN_BTN,
            fg="white",
            activebackground="#15803d",
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            pady=10,
            command=self.start_cleanup,
        )
        self.btn_run.pack(fill="x")

        # Log Box
        log_label = tk.Label(
            root,
            text="📋 บันทึกการทำงาน (Live Log):",
            font=("Segoe UI", 9.5, "bold"),
            fg=ROYAL_DARK,
            bg=ROYAL_BG,
        )
        log_label.pack(anchor="w", padx=18, pady=(4, 2))

        self.log_box = scrolledtext.ScrolledText(
            root,
            height=11,
            font=("Consolas", 9),
            bg="#0f172a",
            fg="#e2e8f0",
            insertbackground="white",
            relief="flat",
            padx=10,
            pady=8,
        )
        self.log_box.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self.log("พร้อมทำงาน! ไม่ลบเอกสาร (Documents/Desktop/Downloads) และไม่กระทบ LoginSystem ครับ")

    def log(self, msg: str):
        def _append():
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
        self.root.after(0, _append)

    def update_disk_label(self, text: str):
        self.root.after(0, lambda: self.lbl_disk.config(text=text))

    def start_cleanup(self):
        if self.running:
            return
        if not any([
            self.var_temp.get(),
            self.var_delivery.get(),
            self.var_dism.get(),
            self.var_tweaks.get(),
            self.var_recycle.get(),
        ]):
            messagebox.showwarning(APP_TITLE, "กรุณาเลือกอย่างน้อย 1 รายการครับ")
            return

        self.running = True
        self.btn_run.config(state="disabled", text="⏳ กำลังดำเนินการ... กรุณารอสักครู่", bg="#64748b")
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        before_gb = get_c_free_gb()
        self.log("=" * 56)
        self.log(f"เริ่มทำงาน | พื้นที่ว่าง C: ก่อนทำ = {before_gb:.2f} GB")

        # 1. Temp files
        if self.var_temp.get():
            self.log("\n[1] กำลังล้าง User Temp & Windows Temp...")
            user_temp = os.environ.get("TEMP", "")
            f1, b1, s1 = clean_folder(user_temp)
            self.log(f"  ✓ User Temp: ลบ {f1:,} ไฟล์ ({b1 / (1024**2):.1f} MB), ข้าม {s1:,}")

            f2, b2, s2 = clean_folder(r"C:\Windows\Temp")
            self.log(f"  ✓ Windows Temp: ลบ {f2:,} ไฟล์ ({b2 / (1024**2):.1f} MB), ข้าม {s2:,}")

        # 2. Delivery Optimization cache
        if self.var_delivery.get():
            self.log("\n[2] กำลังล้าง Delivery Optimization Cache...")
            f3, b3, s3 = clean_folder(r"C:\Windows\SoftwareDistribution\DeliveryOptimization\Cache")
            self.log(f"  ✓ Delivery Optimization: ลบ {f3:,} ไฟล์ ({b3 / (1024**2):.1f} MB)")

        # 3. DISM Component Cleanup
        if self.var_dism.get():
            self.log("\n[3] กำลังรัน DISM Windows Update Cleanup (อาจใช้เวลา 1–4 นาที)...")
            try:
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.run(
                    ["dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"],
                    capture_output=True,
                    text=True,
                    creationflags=creationflags,
                    timeout=900,
                )
                if proc.returncode == 0:
                    self.log("  ✓ DISM Cleanup สำเร็จสมบูรณ์!")
                elif proc.returncode in (-2146498554, 2148468742):
                    self.log("  ⚠️ ข้ามชั่วคราว: เครื่องนี้มี Windows Update รอ Restart (รีสตาร์ทแล้วค่อยรันใหม่ได้)")
                else:
                    self.log(f"  ⚠️ DISM จบด้วยรหัส {proc.returncode}")
            except Exception as exc:
                self.log(f"  ⚠️ DISM ไม่สามารถรันได้: {exc}")

        # 4. Safe Windows 10/11 Performance Tweaks
        if self.var_tweaks.get():
            self.log("\n[4] กำลังปรับแต่งความลื่นไหล Windows...")
            ok1 = set_reg_dword(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "EnableTransparency",
                0,
            )
            ok2 = set_reg_dword(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
                "TaskbarAnimations",
                0,
            )
            ok3 = set_reg_sz(
                winreg.HKEY_CURRENT_USER,
                r"Control Panel\Desktop\WindowMetrics",
                "MinAnimate",
                "0",
            )
            ok4 = set_reg_dword(
                winreg.HKEY_CURRENT_USER,
                r"System\GameConfigStore",
                "GameDVR_Enabled",
                0,
            )
            ok5 = set_reg_dword(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\GameDVR",
                "AppCaptureEnabled",
                0,
            )
            ok6 = set_reg_dword(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Policies\Microsoft\Dsh",
                "AllowNewsAndInterests",
                0,
            )
            try:
                ctypes.windll.user32.SendMessageTimeoutW(
                    0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 1000, None
                )
            except Exception:
                pass
            self.log(
                f"  ✓ Transparency={'OK' if ok1 else 'Skip'}, Animations={'OK' if (ok2 and ok3) else 'Skip'}, "
                f"GameDVR={'OK' if (ok4 and ok5) else 'Skip'}, Widgets={'OK' if ok6 else 'Skip'}"
            )

        # 5. Recycle Bin (Optional)
        if self.var_recycle.get():
            self.log("\n[5] กำลังล้างถังขยะ (Recycle Bin)...")
            try:
                # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND = 0x7
                ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x00000007)
                self.log("  ✓ ล้างถังขยะเรียบร้อย!")
            except Exception as exc:
                self.log(f"  ⚠️ ล้างถังขยะไม่สำเร็จ: {exc}")

        after_gb = get_c_free_gb()
        gained_gb = max(0.0, after_gb - before_gb)
        self.log("=" * 56)
        self.log(f"🎉 เสร็จสมบูรณ์! พื้นที่ว่าง C: {before_gb:.2f} GB → {after_gb:.2f} GB (+{gained_gb:.2f} GB)")
        self.update_disk_label(
            f"💾 พื้นที่ว่าง C: {before_gb:.2f} GB → {after_gb:.2f} GB  (ได้คืน +{gained_gb:.2f} GB 🎉)"
        )

        def _finish_ui():
            self.running = False
            self.btn_run.config(state="normal", text="✅ เสร็จสมบูรณ์! (กดเพื่อรันอีกครั้ง)", bg=ROYAL_BLUE)
            messagebox.showinfo(
                APP_TITLE,
                f"ล้างเครื่องและปรับแต่งเสร็จเรียบร้อย!\n\n"
                f"พื้นที่ว่างไดรฟ์ C:\n"
                f"ก่อนทำ: {before_gb:.2f} GB\n"
                f"หลังทำ: {after_gb:.2f} GB\n"
                f"ได้พื้นที่คืน: +{gained_gb:.2f} GB\n\n"
                f"แนะนำ Restart เครื่อง 1 รอบเพื่อให้การตั้งค่ามีผลครบถ้วนครับ",
            )

        self.root.after(0, _finish_ui)


def main():
    if not is_admin():
        relaunch_as_admin()
    root = tk.Tk()
    app = CleanerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
