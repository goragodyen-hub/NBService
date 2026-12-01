import customtkinter as ctk
import tkinter.messagebox as messagebox
from datetime import datetime
from src.ui import theme as T

ctk.set_appearance_mode("Light")


class TimerWindow(ctk.CTk):
    def __init__(self, user_data, google_sync):
        super().__init__()
        self.user_data = user_data
        self.google_sync = google_sync
        self.username = user_data.get('username', 'Unknown')
        self.is_bypass = user_data.get('bypass', False)

        self.start_time = datetime.now()
        if self.username.lower() == 'guest':
            self.total_seconds = 3 * 3600
        else:
            self.total_seconds = 4 * 3600
        self.remaining_seconds = self.total_seconds

        self.action = None

        self.title("StudyMate Timer 🌸")
        self.configure(fg_color=T.CANVAS)
        self.geometry("300x210")
        self.resizable(False, False)
        self.attributes('-topmost', True)

        self.warned_10m = False
        self.warned_5m = False

        self._position_window()
        self._create_widgets()
        self._update_timer()

        self.protocol("WM_DELETE_WINDOW", self._on_logout)

    def _position_window(self):
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = 300
        window_height = 210
        x = screen_width - window_width - 20
        y = screen_height - window_height - 60
        self.geometry(f'{window_width}x{window_height}+{x}+{y}')

    def _create_widgets(self):
        self.main_frame = ctk.CTkFrame(
            self, fg_color=T.SURFACE, border_color=T.BORDER_SOFT, border_width=2, corner_radius=22
        )
        self.main_frame.pack(padx=10, pady=10, fill="both", expand=True)

        badge_bg = T.MINT_SOFT if self.is_bypass else T.PURPLE_SOFT
        badge_fg = T.MINT_HOVER if self.is_bypass else T.PURPLE
        badge_txt = f"✨ Admin · {self.username}" if self.is_bypass else f"🌸 {self.username}"

        pill = ctk.CTkFrame(self.main_frame, fg_color=badge_bg, corner_radius=12)
        pill.pack(pady=(12, 6))
        ctk.CTkLabel(
            pill, text=badge_txt,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
            text_color=badge_fg
        ).pack(padx=12, pady=3)

        self.timer_box = ctk.CTkFrame(
            self.main_frame, fg_color=T.MINT_SOFT if self.is_bypass else T.LAVENDER_TINT,
            corner_radius=16
        )
        self.timer_box.pack(fill="x", padx=16, pady=(4, 10))

        self.timer_label = ctk.CTkLabel(
            self.timer_box,
            text="Unlimited ✨" if self.is_bypass else "04:00:00",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=24 if self.is_bypass else 30, weight="bold"),
            text_color=T.MINT_HOVER if self.is_bypass else T.PLUM
        )
        self.timer_label.pack(pady=8)

        self.logout_btn = ctk.CTkButton(
            self.main_frame, text="ออกจากระบบ", height=38,
            corner_radius=19, fg_color=T.SAKURA, hover_color=T.SAKURA_HOVER,
            text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold"),
            command=self._on_logout
        )
        self.logout_btn.pack(fill="x", padx=20, pady=(2, 12))

    def _update_timer(self):
        if self.is_bypass:
            return

        elapsed = datetime.now() - self.start_time
        self.remaining_seconds = max(0, self.total_seconds - int(elapsed.total_seconds()))

        if self.remaining_seconds <= 0:
            self._auto_logout()
            return

        hours, remainder = divmod(self.remaining_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        self.timer_label.configure(text=time_str)

        if self.remaining_seconds <= 600 and not self.warned_10m:
            self.warned_10m = True
            messagebox.showwarning("Time Warning", "เหลือเวลาใช้งานอีก 10 นาทีครับ!")

        if self.remaining_seconds <= 300 and not self.warned_5m:
            self.warned_5m = True
            messagebox.showwarning("Time Warning", "เหลือเวลาใช้งาน 5 นาทีสุดท้ายแล้วครับ!")

        if self.remaining_seconds < 300:
            self.timer_box.configure(fg_color=T.ROSE_SOFT)
            self.timer_label.configure(text_color=T.ROSE)
        elif self.remaining_seconds < 600:
            self.timer_box.configure(fg_color=T.BUTTER_SOFT)
            self.timer_label.configure(text_color="#B47B00")

        if self.winfo_exists():
            self.after(1000, self._update_timer)

    def _auto_logout(self):
        reason = "3h" if self.username.lower() == 'guest' else "4h"
        self.google_sync.log_remote_event(
            self.username, "Logout", f"Auto logout: session timeout ({reason})"
        )
        messagebox.showinfo("Time Up", "หมดเวลาใช้งานแล้ว ระบบจะทำการ Logout อัตโนมัติ")
        self.action = 'timeout'
        self.destroy()

    def _on_logout(self):
        if messagebox.askyesno("Confirm Logout", "ต้องการออกจากระบบใช่หรือไม่?"):
            self.google_sync.log_remote_event(self.username, "Logout", "User manually logged out")
            self.action = 'logout'
            self.destroy()

    def run(self):
        self.mainloop()
        return self.action
