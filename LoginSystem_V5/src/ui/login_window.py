import customtkinter as ctk
import tkinter.messagebox as messagebox
import ctypes
from ctypes import wintypes
import os
import sys
from src.core.security_utils import SecurityManager
from src.ui import theme as T

user32 = ctypes.windll.user32
TRANSPARENT_KEY = "#000001"


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


ctk.set_appearance_mode("Light")


class LoginWindow(ctk.CTk):
    def __init__(self, db_manager, google_sync):
        super().__init__()
        self.db = db_manager
        self.google_sync = google_sync
        self.user_data = None
        self._trap_loop_running = False
        self._pw_visible = False

        self.title("CD Login V5")

        # Frameless true-rounded translucent window (~82% opacity)
        self.overrideredirect(True)
        self.configure(fg_color=TRANSPARENT_KEY)
        try:
            self.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
            self.attributes("-alpha", 0.82)
        except Exception:
            self.configure(fg_color=T.CANVAS)

        # Sleek portrait card proportion
        window_width = 430
        window_height = 600
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x_pos = int((screen_width / 2) - (window_width / 2))
        y_pos = max(20, int((screen_height / 2) - (window_height / 2)) - 20)

        self.geometry(f"{window_width}x{window_height}+{x_pos}+{y_pos}")
        self.resizable(False, False)

        self.attributes('-topmost', True)
        self.lift()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Emergency Kill Switch (Ctrl+Shift+F1)
        self.bind("<Control-Shift-F1>", self._on_kill_switch)

        self._create_widgets()

        SecurityManager.enable_all_security()

        self.update_idletasks()
        self.update()
        print(f"[UI] LoginWindow V5 (Translucent Rounded Clay) geometry applied: {self.geometry()}")

        self.after(1500, self._trap_cursor)

        if not getattr(sys, 'frozen', False):
            self.after(15000, self._release_cursor)
            print("[UI] Development mode detected. Cursor will auto-release in 15 seconds.")

    def _trap_cursor(self):
        if not self._trap_loop_running:
            self._trap_loop_running = True
            self._trap_step()

    def _trap_step(self):
        if not self._trap_loop_running:
            return
        try:
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            user32.ClipCursor(ctypes.byref(rect))
            self.after(1000, self._trap_step)
        except Exception as e:
            print(f"[UI] Trap cursor error: {e}")

    def _release_cursor(self):
        self._trap_loop_running = False
        user32.ClipCursor(None)

    def _get_remember_file(self):
        base = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.abspath(".")
        return os.path.join(base, ".sys_data", "last_user.txt")

    def _load_remembered_user(self):
        try:
            path = self._get_remember_file()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    return f.read().strip()
        except Exception:
            pass
        return ""

    def _save_remembered_user(self, username):
        try:
            path = self._get_remember_file()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if self.remember_var.get():
                with open(path, "w", encoding="utf-8") as f:
                    f.write(username)
            elif os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    def _toggle_password(self):
        self._pw_visible = not self._pw_visible
        self.password_entry.configure(show="" if self._pw_visible else "•")
        self.eye_btn.configure(text="🙈" if self._pw_visible else "👁")

    def _create_widgets(self):
        # Smooth Outer Royal Blue Frosted Shell (True 34px Rounded Corners)
        self.shell = ctk.CTkFrame(
            self, fg_color="#2A58C8", border_color="#9EC2FF",
            border_width=2, corner_radius=34, bg_color=TRANSPARENT_KEY
        )
        self.shell.pack(fill="both", expand=True, padx=4, pady=4)

        # Floating Matte Off-White Rounded Clay Card
        self.main_frame = ctk.CTkFrame(
            self.shell, fg_color=T.SURFACE, border_color="#FFFFFF",
            border_width=2, corner_radius=28
        )
        self.main_frame.pack(padx=14, pady=14, fill="both", expand=True)

        # Inner content container with clean horizontal padding
        inner = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=30, pady=(42, 18))

        # 1. Minimalist Left-Aligned Header
        ctk.CTkLabel(
            inner, text="Login",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=32, weight="bold"),
            text_color=T.PLUM
        ).pack(anchor="w")

        ctk.CTkLabel(
            inner, text="Welcome back please login to your account",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12),
            text_color=T.MUTED
        ).pack(anchor="w", pady=(4, 30))

        # 2. Username Rounded Input with Trailing Right User Icon
        self.user_box = ctk.CTkFrame(
            inner, fg_color="#FFFFFF", border_color=T.BORDER_SOFT,
            border_width=2, corner_radius=16, height=48
        )
        self.user_box.pack(fill="x", pady=(0, 14))
        self.user_box.pack_propagate(False)

        self.username_entry = ctk.CTkEntry(
            self.user_box, placeholder_text="User Name",
            fg_color="transparent", border_width=0,
            text_color="#1F2937", placeholder_text_color=T.LILAC_GRAY,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=14)
        )
        self.username_entry.pack(side="left", fill="both", expand=True, padx=(16, 6))
        self.username_entry.bind('<Return>', lambda e: self._on_login())
        self.username_entry.bind('<FocusIn>', lambda e: self.user_box.configure(border_color=T.PURPLE))
        self.username_entry.bind('<FocusOut>', lambda e: self.user_box.configure(border_color=T.BORDER_SOFT))

        ctk.CTkLabel(
            self.user_box, text="👤", width=34,
            font=ctk.CTkFont(size=15), text_color=T.MUTED
        ).pack(side="right", padx=(0, 10))

        # 3. Password Rounded Input with Trailing Right Eye Toggle
        self.pw_box = ctk.CTkFrame(
            inner, fg_color="#FFFFFF", border_color=T.BORDER_SOFT,
            border_width=2, corner_radius=16, height=48
        )
        self.pw_box.pack(fill="x", pady=(0, 14))
        self.pw_box.pack_propagate(False)

        self.password_entry = ctk.CTkEntry(
            self.pw_box, placeholder_text="Password", show="•",
            fg_color="transparent", border_width=0,
            text_color="#1F2937", placeholder_text_color=T.LILAC_GRAY,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=14)
        )
        self.password_entry.pack(side="left", fill="both", expand=True, padx=(16, 6))
        self.password_entry.bind('<Return>', lambda e: self._on_login())
        self.password_entry.bind('<FocusIn>', lambda e: self.pw_box.configure(border_color=T.PURPLE))
        self.password_entry.bind('<FocusOut>', lambda e: self.pw_box.configure(border_color=T.BORDER_SOFT))

        self.eye_btn = ctk.CTkButton(
            self.pw_box, text="👁", width=34, height=34,
            corner_radius=10, fg_color="transparent", hover_color=T.SURFACE_SOFT,
            text_color=T.MUTED, font=ctk.CTkFont(size=14),
            command=self._toggle_password
        )
        self.eye_btn.pack(side="right", padx=(0, 8))

        # 4. Compact Left-Aligned Remember Me Row
        opt_row = ctk.CTkFrame(inner, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 6))

        saved_user = self._load_remembered_user()
        self.remember_var = ctk.BooleanVar(value=bool(saved_user))
        self.remember_cb = ctk.CTkCheckBox(
            opt_row, text="Remember me", variable=self.remember_var,
            checkbox_width=18, checkbox_height=18, corner_radius=6,
            fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
            border_color=T.BORDER_SOFT, text_color=T.MUTED,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12)
        )
        self.remember_cb.pack(side="left")

        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        ctk.CTkLabel(
            opt_row, text=machine_id,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=11, weight="bold"),
            text_color=T.LILAC_GRAY
        ).pack(side="right")

        # Status Message
        self.status_label = ctk.CTkLabel(
            inner, text="", text_color=T.ROSE,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        )
        self.status_label.pack(anchor="w", pady=(2, 12))

        # 5. Full-Width Rounded Royal Blue 3D Clay Login Button
        btn_shadow = ctk.CTkFrame(inner, fg_color="#0E43C5", corner_radius=17)
        btn_shadow.pack(fill="x", pady=(4, 16))

        self.login_btn = ctk.CTkButton(
            btn_shadow, text="Login", height=48,
            corner_radius=16, fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
            text_color="#FFFFFF", font=ctk.CTkFont(family=T.FONT_DISPLAY, size=16, weight="bold"),
            command=self._on_login
        )
        self.login_btn.pack(fill="x", pady=(0, 4))

        # 6. Minimalist Centered Secondary Action (Shutdown)
        sub_row = ctk.CTkFrame(inner, fg_color="transparent")
        sub_row.pack(pady=(2, 0))

        ctk.CTkLabel(
            sub_row, text="Finished using this device? ",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12),
            text_color=T.MUTED
        ).pack(side="left")

        shutdown_link = ctk.CTkLabel(
            sub_row, text="Shutdown",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
            text_color=T.PLUM, cursor="hand2"
        )
        shutdown_link.pack(side="left")
        shutdown_link.bind("<Button-1>", lambda e: self._on_shutdown())

        # 7. Subtle Bottom Micro-Credit
        ctk.CTkLabel(
            inner, text="IT Center · User 4h | Admin Unlimited",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=10),
            text_color=T.LILAC_GRAY
        ).pack(side="bottom", pady=(26, 0))

        if saved_user:
            self.username_entry.insert(0, saved_user)
            self.password_entry.focus()
        else:
            self.username_entry.focus()

    def _on_login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()

        if not username or not password:
            self.status_label.configure(text="กรุณากรอก User Name และ Password", text_color=T.ROSE)
            return

        self.login_btn.configure(state="disabled", text="Checking...")
        self.update()

        user = self.db.verify_user(username, password)

        if user:
            self._save_remembered_user(username)
            self._release_cursor()
            self.status_label.configure(text="✓ Login successful!", text_color=T.MINT)
            self.user_data = user
            SecurityManager.disable_all_security()
            self.after(800, self.destroy)
        else:
            self.status_label.configure(text="✕ Invalid username or password", text_color=T.ROSE)
            self.password_entry.delete(0, 'end')
            self.login_btn.configure(state="normal", text="Login")

    def _on_shutdown(self):
        self._release_cursor()
        answer = messagebox.askyesno("Shutdown", "Are you sure you want to shutdown the computer?")
        if answer:
            SecurityManager.disable_all_security()
            SecurityManager.disconnect_wifi()
            SecurityManager.forget_wifi("SPCx")
            print("[System] Real Shutdown triggered.")
            os.system("shutdown /s /t 3")
            self.user_data = {'action': 'shutdown'}
            self.destroy()
        else:
            self._trap_cursor()

    def _on_kill_switch(self, event=None):
        SecurityManager.disable_all_security()
        SecurityManager.disconnect_wifi()
        SecurityManager.forget_wifi("SPCx")
        self.user_data = {'action': 'kill_switch'}
        self.destroy()
        sys.exit(0)

    def _on_close(self):
        if self._trap_loop_running:
            return
        SecurityManager.disable_all_security()
        SecurityManager.disconnect_wifi()
        SecurityManager.forget_wifi("SPCx")
        self.destroy()
