"""Run: python make_password.py   Then paste the printed line under [users] in Streamlit Secrets."""
import getpass
import json

from auth import hash_password

name = input("Username: ").strip()
password = getpass.getpass("Password (hidden, at least 10 characters): ")
if not name:
    raise SystemExit("Username cannot be empty.")
if len(password) < 10:
    raise SystemExit("Too short. Use at least 10 characters.")
if password != getpass.getpass("Repeat password: "):
    raise SystemExit("The passwords do not match.")
print("\nPaste this line under [users]:\n")
print(f"{json.dumps(name, ensure_ascii=False)} = \"{hash_password(password)}\"")
