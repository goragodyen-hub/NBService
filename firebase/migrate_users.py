"""
Migrate all users (already bcrypt-hashed) from LoginSystem_V5/.sys_data/cache.db
into Firebase Realtime Database `/users`.

Usage:
  set FIREBASE_DB_URL=https://your-project-default-rtdb.asia-southeast1.firebasedatabase.app
  python firebase/migrate_users.py
"""

import json
import os
import re
import sqlite3
import sys
import urllib.request
import urllib.error

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
CACHE_DB = os.path.join(PROJECT_ROOT, "LoginSystem_V5", ".sys_data", "cache.db")


def safe_fb_key(username: str) -> str:
    """Firebase RTDB keys cannot contain . # $ [ ] /"""
    return re.sub(r'[.#$\[\]/\s]+', '_', username.strip().lower())


def main():
    db_url = os.environ.get("FIREBASE_DB_URL", "").strip().rstrip("/")
    auth_token = os.environ.get("FIREBASE_AUTH", "").strip()

    if not db_url:
        print("Error: Please set FIREBASE_DB_URL environment variable.")
        sys.exit(1)

    if not os.path.exists(CACHE_DB):
        print(f"Error: Local cache DB not found at {CACHE_DB}")
        sys.exit(1)

    conn = sqlite3.connect(CACHE_DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT username, password_hash, bypass, is_active FROM users ORDER BY id ASC"
    ).fetchall()
    conn.close()

    payload = {}
    for r in rows:
        uname = str(r["username"]).strip()
        key = safe_fb_key(uname)
        payload[key] = {
            "username": uname,
            "password_hash": r["password_hash"],
            "bypass": bool(r["bypass"]),
            "limit_hours": 3 if uname.lower() == "guest" else 4,
            "is_active": bool(r["is_active"]),
        }

    print(f"Found {len(payload)} users in cache.db. Uploading to Firebase RTDB...")

    endpoint = f"{db_url}/users.json"
    if auth_token:
        endpoint += f"?auth={auth_token}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status == 200:
                print(f"Done! Successfully uploaded {len(payload)} users to {db_url}/users")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"HTTP Error {e.code}: {body}")
        sys.exit(1)


if __name__ == "__main__":
    main()
