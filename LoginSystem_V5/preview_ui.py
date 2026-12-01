"""
Safe UI Preview Launcher for LoginSystem V5 (Neo-Brutalism)
Disables cursor trapping, keyboard blocking, WiFi changes, and real shutdown
so you can inspect any V5 window safely on your desktop.

Usage:
  python preview_ui.py login
  python preview_ui.py timer_user
  python preview_ui.py timer_admin
  python preview_ui.py mode
  python preview_ui.py dashboard
"""

import os
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(APP_DIR)
sys.path.insert(0, APP_DIR)

from src.core.security_utils import SecurityManager
from src.core.database import DatabaseManager
from src.core.google_sync import GoogleSync

# Disable all kiosk locks & network side-effects in preview mode
SecurityManager.enable_all_security = staticmethod(lambda: None)
SecurityManager.disable_all_security = staticmethod(lambda: None)
SecurityManager.disconnect_wifi = staticmethod(lambda: None)
SecurityManager.forget_wifi = staticmethod(lambda ssid="SPCx": None)
SecurityManager.delayed_forget_wifi = staticmethod(lambda ssid="SPCx", delay=30: None)


class DummyGoogleSync:
    def log_remote_event(self, *args, **kwargs):
        print("[Preview] log_remote_event skipped")

    def fetch_live_statuses(self):
        return {
            "TRUE-32": {
                "action": "Login",
                "username": "teacher_01",
                "status": "OK",
                "lastSeen": "2026-12-01T03:00:00.000Z",
            },
            "TRUE-14": {
                "action": "Login",
                "username": "staff_02",
                "status": "ALARM",
                "lastSeen": "2026-12-01T02:15:00.000Z",
            },
        }

    def set_remote_command(self, *args, **kwargs):
        print("[Preview] set_remote_command skipped")


def main():
    mode = sys.argv[1].lower() if len(sys.argv) > 1 else "login"

    if mode == "login":
        from src.ui.login_window import LoginWindow
        from src.ui.mode_selection_window import ModeSelectionWindow
        from src.ui.dashboard_window import DashboardWindow
        from src.ui.timer_window import TimerWindow

        db = DatabaseManager()
        sync = DummyGoogleSync()
        app = LoginWindow(db, sync)
        app._trap_cursor = lambda: None
        app._trap_loop_running = False
        app.bind("<Escape>", lambda e: app.destroy())
        app.attributes("-topmost", True)
        app.lift()
        app.focus_force()
        app.after(1500, lambda: app.attributes("-topmost", False))
        app.mainloop()

        user = app.user_data
        if not user or user.get("action") in ("shutdown", "kill_switch"):
            return

        if user.get("bypass"):
            selector = ModeSelectionWindow(user.get("username", "Admin"))
            selected = selector.run()
            if selected == "dashboard":
                dash = DashboardWindow(user, db, sync)
                dash_action = dash.run()
                if dash_action == "switch_to_timer":
                    TimerWindow(user, sync).run()
            elif selected == "timer":
                TimerWindow(user, sync).run()
        else:
            TimerWindow(user, sync).run()

    elif mode == "timer_user":
        from src.ui.timer_window import TimerWindow

        app = TimerWindow({"username": "staff_01", "bypass": False}, DummyGoogleSync())
        app.mainloop()

    elif mode == "timer_admin":
        from src.ui.timer_window import TimerWindow

        app = TimerWindow({"username": "admin", "bypass": True}, DummyGoogleSync())
        app.mainloop()

    elif mode == "mode":
        from src.ui.mode_selection_window import ModeSelectionWindow

        app = ModeSelectionWindow("admin")
        app.mainloop()

    elif mode == "dashboard":
        from src.ui.dashboard_window import DashboardWindow

        db = DatabaseManager()
        app = DashboardWindow({"username": "admin", "bypass": True}, db, DummyGoogleSync())
        app.mainloop()

    else:
        print("Unknown mode. Choose: login | timer_user | timer_admin | mode | dashboard")


if __name__ == "__main__":
    main()
