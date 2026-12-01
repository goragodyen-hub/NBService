"""
Migrate all users (already bcrypt-hashed) from LoginSystem_V5/.sys_data/cache.db
into Supabase `public.users` table.

Usage:
  set SUPABASE_URL=https://xxxx.supabase.co
  set SUPABASE_SERVICE_KEY=eyJ...
  python supabase/migrate_users.py
"""

import json
import os
import sqlite3
import sys
import urllib.request
import urllib.error

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
CACHE_DB = os.path.join(PROJECT_ROOT, "LoginSystem_V5", ".sys_data", "cache.db")


def main():
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()

    if not supabase_url or not service_key:
        print("Error: Please set SUPABASE_URL and SUPABASE_SERVICE_KEY environment variables.")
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

    users = []
    for r in rows:
        uname = str(r["username"]).strip()
        is_admin = bool(r["bypass"])
        limit_hours = 3 if uname.lower() == "guest" else 4
        users.append(
            {
                "username": uname,
                "password_hash": r["password_hash"],
                "is_admin": is_admin,
                "limit_hours": limit_hours,
                "is_active": bool(r["is_active"]),
            }
        )

    print(f"Found {len(users)} users in cache.db. Uploading to Supabase in batches of 100...")

    endpoint = f"{supabase_url}/rest/v1/users?on_conflict=username"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }

    batch_size = 100
    uploaded = 0
    for i in range(0, len(users), batch_size):
        batch = users[i : i + batch_size]
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(batch).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status in (200, 201, 204):
                    uploaded += len(batch)
                    print(f"  Uploaded {uploaded}/{len(users)} users...")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            print(f"HTTP Error {e.code}: {body}")
            sys.exit(1)

    print(f"Done! Successfully synced {uploaded} users to Supabase.")


if __name__ == "__main__":
    main()
