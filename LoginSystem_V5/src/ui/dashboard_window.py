import customtkinter as ctk
import tkinter.messagebox as messagebox
from datetime import datetime, timedelta
import os
import threading
from tkinter import filedialog
from src.core.security_utils import SecurityManager
from src.ui import theme as T

ctk.set_appearance_mode("Light")


class DashboardWindow(ctk.CTk):
    def __init__(self, user_data, db_manager, google_sync):
        super().__init__()
        self.user_data = user_data
        self.db = db_manager
        self.google_sync = google_sync
        self.username = user_data.get('username', 'Admin')

        self.title("CD Login V5 — Cozy Admin Dashboard 🌸")
        self.geometry("1160x740")
        self.configure(fg_color=T.CANVAS)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.action = None
        self.auto_refresh_id = None
        self.current_tab = None

        self._create_sidebar()
        self._create_main_content()
        self._set_tab("Overview")

    def _create_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(
            self, width=230, fg_color=T.SURFACE, border_color=T.BORDER_SOFT, border_width=2, corner_radius=0
        )
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_propagate(False)
        self.sidebar_frame.grid_rowconfigure(5, weight=1)

        brand_box = ctk.CTkFrame(
            self.sidebar_frame, fg_color=T.PURPLE, corner_radius=18
        )
        brand_box.grid(row=0, column=0, padx=16, pady=(20, 14), sticky="ew")

        ctk.CTkLabel(
            brand_box, text="🌸 Admin Panel",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=18, weight="bold"),
            text_color=T.SURFACE
        ).pack(pady=(14, 2))
        ctk.CTkLabel(
            brand_box, text=f"{self.username} · Unlimited ✨",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=11),
            text_color="#EAE4FF"
        ).pack(pady=(0, 14))

        self.btn_overview = ctk.CTkButton(
            self.sidebar_frame, text="📊  Overview",
            command=lambda: self._set_tab("Overview"),
            anchor="w", fg_color=T.LAVENDER_TINT, hover_color=T.PURPLE_SOFT,
            text_color=T.PLUM, height=44, corner_radius=14,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold")
        )
        self.btn_overview.grid(row=2, column=0, padx=16, pady=6, sticky="ew")

        self.btn_users = ctk.CTkButton(
            self.sidebar_frame, text="👥  User Management",
            command=lambda: self._set_tab("Users"),
            anchor="w", fg_color=T.SURFACE_SOFT, hover_color=T.PURPLE_SOFT,
            text_color=T.MUTED, height=44, corner_radius=14,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold")
        )
        self.btn_users.grid(row=3, column=0, padx=16, pady=6, sticky="ew")

        self.btn_switch = ctk.CTkButton(
            self.sidebar_frame, text="🕒  Switch to Timer",
            command=self._on_switch_to_timer,
            anchor="w", fg_color=T.MINT_SOFT, hover_color=T.MINT,
            text_color=T.PLUM, height=44, corner_radius=14,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold")
        )
        self.btn_switch.grid(row=4, column=0, padx=16, pady=6, sticky="ew")

        self.btn_logout = ctk.CTkButton(
            self.sidebar_frame, text="ออกจากระบบ",
            command=self._on_logout,
            fg_color=T.SAKURA, hover_color=T.SAKURA_HOVER,
            text_color=T.SURFACE, height=44, corner_radius=22,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold")
        )
        self.btn_logout.grid(row=6, column=0, padx=16, pady=22, sticky="ew")

    def _on_switch_to_timer(self):
        self._stop_auto_refresh()
        self.action = 'switch_to_timer'
        self.destroy()

    def _on_logout(self):
        if messagebox.askyesno("Logout", "ต้องการออกจากระบบใช่หรือไม่?"):
            self._stop_auto_refresh()
            self.action = 'logout'
            self.destroy()

    def _create_main_content(self):
        self.main_content = ctk.CTkFrame(self, fg_color="transparent")
        self.main_content.grid(row=0, column=1, padx=26, pady=22, sticky="nsew")
        self.main_content.grid_columnconfigure(0, weight=1)
        self.main_content.grid_rowconfigure(0, weight=1)

    def _set_tab(self, name):
        if self.current_tab == name and name != "Overview":
            return

        self._stop_auto_refresh()
        self.current_tab = name

        for child in self.main_content.winfo_children():
            child.destroy()

        if hasattr(self, 'btn_overview') and self.btn_overview.winfo_exists():
            self.btn_overview.configure(
                fg_color=T.PURPLE if name == "Overview" else T.SURFACE_SOFT,
                text_color=T.SURFACE if name == "Overview" else T.MUTED
            )
        if hasattr(self, 'btn_users') and self.btn_users.winfo_exists():
            self.btn_users.configure(
                fg_color=T.PURPLE if name == "Users" else T.SURFACE_SOFT,
                text_color=T.SURFACE if name == "Users" else T.MUTED
            )

        if name == "Overview":
            self._draw_overview()
            self._start_auto_refresh()
        elif name == "Users":
            self._draw_users()

    def _start_auto_refresh(self):
        if self.auto_refresh_id:
            self.after_cancel(self.auto_refresh_id)
        self.auto_refresh_id = self.after(300000, self._tick_refresh)

    def _stop_auto_refresh(self):
        if self.auto_refresh_id:
            self.after_cancel(self.auto_refresh_id)
            self.auto_refresh_id = None

    def _tick_refresh(self):
        if self.current_tab == "Overview":
            self._set_tab("Overview")
        self.auto_refresh_id = self.after(300000, self._tick_refresh)

    def _draw_overview(self):
        stats = self.db.get_stats()

        top_hdr = ctk.CTkFrame(self.main_content, fg_color="transparent")
        top_hdr.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(
            top_hdr, text=f"Hi, {self.username}! 👋",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=26, weight="bold"),
            text_color=T.PLUM
        ).pack(side="left")

        # Pastel KPI Cards Row
        stats_frame = ctk.CTkFrame(self.main_content, fg_color="transparent")
        stats_frame.pack(fill="x", pady=(0, 14))
        stats_frame.grid_columnconfigure((0, 1, 2), weight=1)

        total_card, self.lbl_total_users = self._create_stat_card(
            stats_frame, "👥 Total Users", str(stats['total_users']), T.PURPLE, T.SURFACE, "#EAE4FF"
        )
        total_card.grid(row=0, column=0, padx=(0, 12), sticky="ew")

        active_card, self.lbl_active_now = self._create_stat_card(
            stats_frame, "🟢 Active Now", "...", T.SURFACE, T.MINT_HOVER, T.MUTED
        )
        active_card.grid(row=0, column=1, padx=6, sticky="ew")

        machine_id = os.environ.get('COMPUTERNAME', 'Unknown')
        machine_card, self.lbl_machine = self._create_stat_card(
            stats_frame, "💻 This Machine", machine_id, T.SURFACE, T.SAKURA_HOVER, T.MUTED
        )
        machine_card.grid(row=0, column=2, padx=(12, 0), sticky="ew")

        # Active Sessions Header
        session_header = ctk.CTkFrame(self.main_content, fg_color="transparent")
        session_header.pack(fill="x", pady=(12, 8))

        ctk.CTkLabel(
            session_header, text="Live Active Sessions ✨",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=17, weight="bold"),
            text_color=T.PLUM
        ).pack(side="left")

        self.btn_logout_all = ctk.CTkButton(
            session_header, text="Logout All Devices", height=34, width=165,
            fg_color=T.ROSE, hover_color=T.ROSE_HOVER,
            text_color=T.SURFACE, corner_radius=17,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
            command=self._on_logout_all
        )
        self.btn_logout_all.pack(side="right")
        self.btn_logout_all.configure(state="disabled")

        self.session_scroll = ctk.CTkScrollableFrame(
            self.main_content, height=340, fg_color=T.SURFACE_SOFT,
            border_color=T.BORDER_SOFT, border_width=2, corner_radius=20
        )
        self.session_scroll.pack(fill="both", expand=True)
        self.session_scroll.grid_columnconfigure((0, 1, 2), weight=1)

        self.loading_label = ctk.CTkLabel(
            self.session_scroll, text="🌸 กำลังดึงข้อมูลอุปกรณ์สดจากระบบคลาวด์...",
            text_color=T.MUTED, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13)
        )
        self.loading_label.pack(pady=45)

        # Management Tools Bar
        tools_frame = ctk.CTkFrame(
            self.main_content, fg_color=T.SURFACE, border_color=T.BORDER_SOFT, border_width=2, corner_radius=18
        )
        tools_frame.pack(fill="x", pady=(14, 0))

        status = "Active" if SecurityManager.check_startup_status() else "Not Set"
        badge_bg = T.MINT_SOFT if status == "Active" else T.BUTTER_SOFT
        badge_fg = T.MINT_HOVER if status == "Active" else "#B47B00"
        st_pill = ctk.CTkFrame(tools_frame, fg_color=badge_bg, corner_radius=12)
        st_pill.pack(side="left", padx=14, pady=12)
        ctk.CTkLabel(
            st_pill, text=f"Startup: {status}", text_color=badge_fg,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(padx=10, pady=4)

        ctk.CTkButton(
            tools_frame, text="Toggle Startup", command=self._on_toggle_startup,
            width=115, height=34, corner_radius=17, fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
            text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            tools_frame, text="Clear Logs", command=self._on_clear_logs,
            fg_color=T.LAVENDER_TINT, hover_color=T.PURPLE_SOFT,
            text_color=T.PLUM, width=95, height=34, corner_radius=17,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            tools_frame, text="Full Cleanup", command=self._on_full_cleanup,
            fg_color=T.SAKURA_SOFT, hover_color=T.SAKURA,
            text_color=T.PLUM, width=105, height=34, corner_radius=17,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            tools_frame, text="Check Update", command=self._on_check_update,
            fg_color=T.SKY_SOFT, hover_color=T.SKY,
            text_color=T.PLUM, width=110, height=34, corner_radius=17,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            tools_frame, text="Shutdown Local", command=self._on_force_shutdown,
            fg_color=T.ROSE, hover_color=T.ROSE_HOVER,
            text_color=T.SURFACE, width=120, height=34, corner_radius=17,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="right", padx=14)

        def fetch_live():
            try:
                live_statuses = self.google_sync.fetch_live_statuses()
            except Exception as e:
                print(f"[Dashboard] Error fetching live statuses: {e}")
                live_statuses = {}
            self.after(0, self._finish_draw_overview, live_statuses)

        threading.Thread(target=fetch_live, daemon=True).start()

    def _finish_draw_overview(self, live_statuses):
        if self.current_tab != "Overview":
            return

        if hasattr(self, 'loading_label') and self.loading_label.winfo_exists():
            self.loading_label.destroy()

        if hasattr(self, 'btn_logout_all') and self.btn_logout_all.winfo_exists():
            self.btn_logout_all.configure(state="normal")

        sessions = []
        for m_id, data in live_statuses.items():
            if data.get('action') == 'Login':
                last_seen_str = data.get('lastSeen', '')
                try:
                    dt = datetime.strptime(last_seen_str.split('.')[0], "%Y-%m-%dT%H:%M:%S")
                    dt = dt + timedelta(hours=7)
                    login_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    login_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                uname = (
                    data.get('username')
                    or (data.get('name') if data.get('name') and data.get('name') != 'Unknown' else 'User Login')
                )
                sessions.append({
                    'machine_id': m_id,
                    'username': uname,
                    'login_time': login_time,
                    'bypass': 'Admin' in uname or 'Teacher' in uname
                })

        if hasattr(self, 'lbl_active_now') and self.lbl_active_now.winfo_exists():
            self.lbl_active_now.configure(text=str(len(sessions)))

        self.timer_widgets = {}

        if not sessions:
            ctk.CTkLabel(
                self.session_scroll, text="ยังไม่มีเครื่องที่กำลังใช้งานในขณะนี้ 🌸",
                text_color=T.MUTED, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=14)
            ).grid(row=0, column=1, pady=50)
        else:
            for i, s in enumerate(sessions):
                row = i // 3
                col = i % 3
                m_id = s.get('machine_id', 'Unknown')
                m_status = live_statuses.get(m_id, {}).get('status', 'OK')
                card, timer_label, login_dt = self._create_session_card(self.session_scroll, s, m_status)
                card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
                self.timer_widgets[s['username']] = {
                    'card': card, 'label': timer_label, 'login_time': login_dt
                }

    def _create_session_card(self, parent, session, device_status="OK"):
        limit_minutes = 240
        login_time_str = session['login_time']
        is_alarm = device_status == "ALARM"
        accent_bg = T.ROSE_SOFT if is_alarm else T.MINT_SOFT
        accent_fg = T.ROSE if is_alarm else T.MINT_HOVER

        login_time = datetime.now()
        try:
            login_time = datetime.strptime(login_time_str, "%Y-%m-%d %H:%M:%S")
            elapsed = datetime.now() - login_time
            remaining_seconds = max(0, (limit_minutes * 60) - int(elapsed.total_seconds()))
            rem_h, rem_rest = divmod(remaining_seconds, 3600)
            rem_m, rem_s = divmod(rem_rest, 60)
            remaining_str = f"{rem_h:02}:{rem_m:02}:{rem_s:02}"
            if not is_alarm:
                if remaining_seconds < 300:
                    accent_bg = T.BUTTER_SOFT
                    accent_fg = "#B47B00"
                if remaining_seconds == 0:
                    accent_bg = T.ROSE_SOFT
                    accent_fg = T.ROSE
        except Exception:
            remaining_str = "--:--:--"

        card = ctk.CTkFrame(
            parent, border_width=2, border_color=T.ROSE if is_alarm else T.BORDER_SOFT,
            fg_color=T.SURFACE, corner_radius=18
        )

        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(12, 4))

        machine_name = session['machine_id'] or "Unknown"
        ctk.CTkLabel(
            header, text=f"{'🚨 ' if is_alarm else '💻 '}{machine_name}",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, weight="bold", size=14),
            text_color=T.PLUM
        ).pack(side="left")

        pill = ctk.CTkFrame(header, fg_color=accent_bg, corner_radius=10)
        pill.pack(side="right")
        ctk.CTkLabel(
            pill, text="ALARM" if is_alarm else "IN USE",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=10, weight="bold"),
            text_color=accent_fg
        ).pack(padx=8, pady=2)

        ctk.CTkLabel(
            card, text=f"👤 {session['username']}",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13),
            text_color=T.MUTED
        ).pack(anchor="w", padx=14, pady=(2, 6))

        timer_frame = ctk.CTkFrame(card, fg_color=T.LAVENDER_TINT, corner_radius=14)
        timer_frame.pack(fill="x", padx=14, pady=(4, 10))

        ctk.CTkLabel(
            timer_frame, text="เวลาคงเหลือ",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=10),
            text_color=T.MUTED
        ).pack(pady=(6, 0))

        timer_label = ctk.CTkLabel(
            timer_frame, text=remaining_str,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=20, weight="bold"),
            text_color=T.ROSE if is_alarm else T.PURPLE
        )
        timer_label.pack(pady=(0, 6))

        current_machine = os.environ.get('COMPUTERNAME', 'Unknown')
        if session['machine_id'] and session['machine_id'] != current_machine:
            ctk.CTkButton(
                card, text="Remote Off", height=32,
                fg_color=T.SAKURA, hover_color=T.SAKURA_HOVER, corner_radius=16,
                text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
                command=lambda mid=session['machine_id']: self._on_remote_shutdown(mid)
            ).pack(fill="x", padx=14, pady=(0, 12))
        else:
            ctk.CTkLabel(
                card, text="(Local Machine)",
                font=ctk.CTkFont(family=T.FONT_DISPLAY, size=11),
                text_color=T.LILAC_GRAY
            ).pack(pady=(0, 12))

        return card, timer_label, login_time

    def _create_stat_card(self, parent, title, value, bg_color, val_color, title_color):
        card = ctk.CTkFrame(
            parent, height=96, fg_color=bg_color, border_width=2,
            border_color=T.PURPLE if bg_color == T.PURPLE else T.BORDER_SOFT,
            corner_radius=20
        )
        card.grid_propagate(False)
        ctk.CTkLabel(
            card, text=title,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
            text_color=title_color
        ).pack(anchor="w", padx=18, pady=(16, 2))
        value_label = ctk.CTkLabel(
            card, text=value,
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=26, weight="bold"),
            text_color=val_color
        )
        value_label.pack(anchor="w", padx=18, pady=(0, 10))
        return card, value_label

    def _draw_users(self):
        header = ctk.CTkFrame(self.main_content, fg_color="transparent")
        header.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(
            header, text="User Management 👥",
            font=ctk.CTkFont(family=T.FONT_DISPLAY, size=26, weight="bold"),
            text_color=T.PLUM
        ).pack(side="left")

        btn_frame = ctk.CTkFrame(header, fg_color="transparent")
        btn_frame.pack(side="right")

        ctk.CTkButton(
            btn_frame, text="Import CSV", command=self._on_import_csv,
            width=120, height=38, corner_radius=19, fg_color=T.LAVENDER_TINT, hover_color=T.PURPLE_SOFT,
            text_color=T.PURPLE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            btn_frame, text="+ Add User", command=self._on_add_user,
            width=130, height=38, corner_radius=19, fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
            text_color=T.SURFACE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold")
        ).pack(side="left", padx=6)

        users_list_frame = ctk.CTkScrollableFrame(
            self.main_content, fg_color=T.SURFACE_SOFT, border_color=T.BORDER_SOFT, border_width=2, corner_radius=20
        )
        users_list_frame.pack(fill="both", expand=True)

        for u in self.db.get_all_users():
            row = ctk.CTkFrame(
                users_list_frame, fg_color=T.SURFACE, border_color=T.BORDER_SOFT, border_width=1, corner_radius=14
            )
            row.pack(fill="x", pady=4, padx=6)
            ctk.CTkLabel(
                row, text=u['username'], width=250, anchor="w",
                font=ctk.CTkFont(family=T.FONT_DISPLAY, size=13, weight="bold"), text_color=T.PLUM
            ).pack(side="left", padx=16, pady=10)

            role_txt = "✨ Admin (Unlimited)" if u.get('bypass') else "🌸 User (4h)"
            ctk.CTkLabel(
                row, text=role_txt, width=180, anchor="w",
                font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
                text_color=T.PURPLE if u.get('bypass') else T.MUTED
            ).pack(side="left", padx=12)

            ctk.CTkButton(
                row, text="ลบ", width=72, height=30, corner_radius=15,
                fg_color=T.ROSE_SOFT, hover_color=T.ROSE,
                text_color=T.ROSE, font=ctk.CTkFont(family=T.FONT_DISPLAY, size=12, weight="bold"),
                command=lambda un=u['username']: self._on_delete_user(un)
            ).pack(side="right", padx=14, pady=6)

    def _on_add_user(self):
        dialog = ctk.CTkInputDialog(text="Enter new Username:", title="Add User")
        username = dialog.get_input()
        if username:
            if self.db.add_user(username, "123456"):
                messagebox.showinfo("Success", f"User {username} created with default password '123456'")
                self._set_tab("Users")
            else:
                messagebox.showerror("Error", "Username already exists or database error")

    def _on_delete_user(self, username):
        if messagebox.askyesno("Confirm", f"Are you sure you want to delete user '{username}'?"):
            self.db.delete_user(username)
            self._set_tab("Users")

    def _on_import_csv(self):
        file_path = filedialog.askopenfilename(
            title="Select Student List CSV", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if file_path:
            success, result = self.db.import_students_csv(file_path)
            if success:
                messagebox.showinfo("Success", f"Successfully imported {result} users!")
                self._set_tab("Users")
            else:
                messagebox.showerror("Error", f"Failed to import: {result}")

    def _on_full_cleanup(self):
        if messagebox.askyesno(
            "Full Cleanup",
            "🚨 คำเตือน: ระบบจะทำการคืนค่าสถานะปกติทั้งหมด\nคุณแน่ใจหรือไม่ที่จะถอนการติดตั้งระบบ?"
        ):
            SecurityManager.unregister_startup()
            SecurityManager.disable_all_security()
            messagebox.showinfo("Success", "ระบบคืนค่าสถานะปกติเรียบร้อยแล้ว!")
            self.action = 'kill_switch'
            self.destroy()

    def _on_clear_logs(self):
        if messagebox.askyesno("Confirm Clear", "คุณต้องการล้างประวัติการใช้งานทั้งหมดใช่หรือไม่?"):
            self.db.clear_all_sessions()
            self._on_logout_all(confirm=False)
            self._set_tab("Overview")

    def _on_logout_all(self, confirm=True):
        if confirm:
            if not messagebox.askyesno("Confirm", "คุณต้องการสั่ง Logout ทุกเครื่องที่กำลังออนไลน์อยู่ในระบบใช่หรือไม่?"):
                return

        live_statuses = self.google_sync.fetch_live_statuses()
        count = 0
        for m_id, data in live_statuses.items():
            if data.get('action') == 'Login':
                self.google_sync.set_remote_command(m_id, 'logout')
                username = data.get('username') or data.get('name', 'Unknown')
                self.google_sync.log_remote_event(
                    username, "Logout", "Forced clear from admin dashboard", target_device_id=m_id
                )
                count += 1

        if confirm:
            if count > 0:
                messagebox.showinfo("Success", f"ส่งคำสั่ง Logout ไปยัง {count} เครื่องเรียบร้อยแล้ว")
            else:
                messagebox.showinfo("Info", "ไม่พบเครื่องที่กำลังออนไลน์อยู่ในขณะนี้")

        self.after(2000, lambda: self._set_tab("Overview"))

    def _on_toggle_startup(self):
        if not SecurityManager.check_startup_status():
            if SecurityManager.register_startup():
                messagebox.showinfo("Success", "Auto-startup enabled!")
            else:
                messagebox.showerror("Error", "Failed to enable. Admin required.")
        else:
            if SecurityManager.unregister_startup():
                messagebox.showinfo("Success", "Auto-startup disabled.")
            else:
                messagebox.showerror("Error", "Failed to disable.")
        self._set_tab("Overview")

    def _on_remote_shutdown(self, target_id):
        if messagebox.askyesno("Confirm Remote Shutdown", f"ส่งคำสั่งปิดเครื่องไปยัง '{target_id}' ใช่หรือไม่?"):
            self.google_sync.set_remote_command(target_id, 'shutdown')
            messagebox.showinfo("Command Sent", f"ส่งคำสั่ง Shutdown ไปยัง {target_id} แล้ว")

    def _on_force_shutdown(self):
        if messagebox.askyesno("Force Shutdown", "🚨 WARNING: ปิดเครื่องทันที?"):
            os.system("shutdown /s /t 3")
            self.action = 'shutdown'
            self.destroy()

    def _on_check_update(self):
        from src.core.updater import Updater

        def check_task():
            has_update, new_version, release_data = Updater.check_for_updates(Updater.CURRENT_VERSION)
            self.after(0, lambda: self._handle_update_result(has_update, new_version, release_data))

        threading.Thread(target=check_task, daemon=True).start()

    def _handle_update_result(self, has_update, new_version, release_data):
        from src.core.updater import Updater
        if has_update:
            msg = f"พบเวอร์ชันใหม่: {new_version}\n\nคุณต้องการดาวน์โหลดและติดตั้งเดี๋ยวนี้หรือไม่?"
            if messagebox.askyesno("Update Available", msg):
                threading.Thread(target=lambda: Updater.download_and_update(release_data), daemon=True).start()
        else:
            messagebox.showinfo("Up to date", f"โปรแกรมของคุณเป็นเวอร์ชันล่าสุดแล้ว ({Updater.CURRENT_VERSION})")

    def run(self):
        self.mainloop()
        return self.action
