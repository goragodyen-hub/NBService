import urllib.request
import json
import os
import sys
import subprocess


class Updater:
    CURRENT_VERSION = "v5.1.0"
    REPO = "goragodyen-hub/Notebook"
    API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"

    # Expected asset filenames in GitHub Release
    TARGET_MAIN_EXE = "LoginSystem_V5.exe"
    TARGET_UNINSTALL_EXE = "uninstall.exe"

    @classmethod
    def check_for_updates(cls, current_version):
        """
        Checks GitHub for a new release.
        Returns (has_update, new_version, release_info)
        """
        try:
            req = urllib.request.Request(cls.API_URL)
            req.add_header('User-Agent', 'KioskLoginSystem-V5-AutoUpdater')

            with urllib.request.urlopen(req, timeout=10) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode('utf-8'))
                    latest_version = data.get('tag_name', '')

                    # Only trigger update if tag differs AND LoginSystem_V5.exe asset exists
                    assets = data.get('assets', [])
                    has_v5_asset = any(a.get('name') == cls.TARGET_MAIN_EXE for a in assets)

                    if latest_version and latest_version != current_version and has_v5_asset:
                        return True, latest_version, data
        except Exception as e:
            print(f"[Updater] Failed to check for updates: {e}")

        return False, current_version, None

    @classmethod
    def download_and_update(cls, release_data):
        """
        Downloads the .exe files from release_data and runs updater.bat.
        Only runs when packaged as a frozen .exe.
        """
        if not getattr(sys, 'frozen', False):
            print("[Updater] Running from source (.py), skipping .exe update.")
            return False

        assets = release_data.get('assets', [])
        if not assets:
            print("[Updater] No assets found in the release.")
            return False

        downloaded_main = False
        app_dir = os.path.dirname(sys.executable)
        current_exe = os.path.basename(sys.executable)
        temp_main = os.path.join(app_dir, "LoginSystem_V5_temp.exe")
        temp_uninstall = os.path.join(app_dir, "uninstall_temp.exe")

        try:
            for asset in assets:
                name = asset.get('name', '')
                url = asset.get('browser_download_url', '')

                if name == cls.TARGET_MAIN_EXE:
                    print(f"[Updater] Downloading {name}...")
                    urllib.request.urlretrieve(url, temp_main)
                    downloaded_main = True

                elif name == cls.TARGET_UNINSTALL_EXE:
                    print(f"[Updater] Downloading {name}...")
                    urllib.request.urlretrieve(url, temp_uninstall)

            if not downloaded_main:
                print("[Updater] LoginSystem_V5.exe not found in release assets.")
                if os.path.exists(temp_uninstall):
                    os.remove(temp_uninstall)
                return False

            bat_path = os.path.join(app_dir, "updater.bat")
            bat_content = f"""@echo off
echo Updating LoginSystem V5...
timeout /t 3 /nobreak >nul
taskkill /f /im "{current_exe}" >nul 2>&1
timeout /t 1 /nobreak >nul

if exist "LoginSystem_V5_temp.exe" (
    del /f /q "{current_exe}"
    rename "LoginSystem_V5_temp.exe" "{current_exe}"
)

if exist "uninstall_temp.exe" (
    del /f /q "{cls.TARGET_UNINSTALL_EXE}"
    rename "uninstall_temp.exe" "{cls.TARGET_UNINSTALL_EXE}"
)

start "" "{current_exe}"
del "%~f0"
"""
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(bat_content)

            print("[Updater] Launching updater.bat and exiting...")
            subprocess.Popen(
                [bat_path],
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
                cwd=app_dir
            )
            sys.exit(0)

        except Exception as e:
            print(f"[Updater] Error during update download: {e}")
            if os.path.exists(temp_main):
                os.remove(temp_main)
            if os.path.exists(temp_uninstall):
                os.remove(temp_uninstall)
            return False
