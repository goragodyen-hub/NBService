import sys
import os

# Add the project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.core.database import DatabaseManager

def main():
    print("========================================================")
    print("   Kiosk Login System - Admin Privilege Manager")
    print("========================================================")
    
    db = DatabaseManager()
    
    # List all users
    users = db.get_all_users()
    print("\nCurrent Users in Database:")
    print(f"{'ID':<5} | {'Username':<20} | {'Is Active':<10} | {'Is Admin (Bypass)':<15}")
    print("-" * 60)
    for u in users:
        print(f"{u['id']:<5} | {u['username']:<20} | {str(bool(u['is_active'])):<10} | {str(bool(u['bypass'])):<15}")
        
    username = input("\nEnter username to grant Admin rights: ").strip()
    if not username:
        print("Username cannot be empty.")
        return
        
    # Check if user exists
    user_exists = any(u['username'].lower() == username.lower() for u in users)
    if not user_exists:
        print(f"Error: User '{username}' does not exist in local database.")
        print("Please sync or add the user first.")
        return
        
    # Grant admin rights
    db.execute_query("UPDATE users SET bypass = 1 WHERE username = ?", (username,))
    print(f"\n[Success] User '{username}' has been granted Admin (Bypass) privileges.")
    print("You can now login as this user to access the Admin Dashboard.")

if __name__ == '__main__':
    main()
