import customtkinter as ctk
from src.ui import theme as T

ctk.set_appearance_mode("Light")


class ModeSelectionWindow(ctk.CTk):
    """Soft Pastel Lavender & Sakura Admin Mode Selector"""

    def __init__(self, username):
        super().__init__()

        self.title("Select Mode 🌸")
        self.configure(fg_color=T.CANVAS)
        window_width = 440
        window_height = 310
        self.resizable(False, False)

        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width // 2) - (window_width // 2)
        y = (screen_height // 2) - (window_height // 2)
        self.geometry(f"{window_width}x{window_height}+{x}+{y}")

        self.result = "dashboard"

        self.main_frame = ctk.CTkFrame(
            self, fg_color=T.SURFACE, border_color=T.BORDER_SOFT, border_width=2, corner_radius=24
        )
        self.main_frame.pack(padx=18, pady=18, fill="both", expand=True)

        pill = ctk.CTkFrame(self.main_frame, fg_color=T.PURPLE_SOFT, corner_radius=12)
        pill.pack(pady=(22, 8))
        ctk.CTkLabel(
            pill, text=f"✨ Admin · {username} (Unlimited)",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
            text_color=T.PURPLE
        ).pack(padx=14, pady=4)

        ctk.CTkLabel(
            self.main_frame, text="เลือกโหมดการใช้งาน 🌸",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=22, weight="bold"),
            text_color=T.PLUM
        ).pack(pady=(4, 4))

        ctk.CTkLabel(
            self.main_frame, text="คุณต้องการเปิดหน้า Admin Dashboard หรือโหมดจับเวลาปกติ?",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12),
            text_color=T.MUTED
        ).pack(pady=(0, 20))

        btn_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=22)
        btn_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_frame, text="📊 Dashboard",
            command=lambda: self._set_result("dashboard"),
            height=46, corner_radius=23,
            fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
            text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=14, weight="bold")
        ).grid(row=0, column=0, padx=(0, 8), sticky="ew")

        ctk.CTkButton(
            btn_frame, text="🕒 Timer Mode",
            command=lambda: self._set_result("timer"),
            height=46, corner_radius=23,
            fg_color=T.MINT, hover_color=T.MINT_HOVER,
            text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=14, weight="bold")
        ).grid(row=0, column=1, padx=(8, 0), sticky="ew")

        ctk.CTkButton(
            self.main_frame, text="ยกเลิก / ออกจากระบบ",
            command=lambda: self._set_result("logout"),
            height=34, width=160, corner_radius=17,
            fg_color=T.LAVENDER_TINT, hover_color=T.SAKURA_SOFT,
            text_color=T.MUTED, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(pady=(18, 0))

        self.attributes("-topmost", True)

    def _set_result(self, res):
        self.result = res
        self.destroy()

    def run(self):
        self.mainloop()
        return self.result
