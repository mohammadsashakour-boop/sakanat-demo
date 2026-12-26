"""Login for Sakanat. Passwords are never stored, only salted hashes in Streamlit Secrets."""
import base64
import hashlib
import hmac
import json
import os
import threading
import time

import streamlit as st

ITERATIONS = 600_000
IDLE_SECONDS = 30 * 60      # log out after 30 minutes without activity
MAX_FAILURES = 5            # wrong passwords allowed before a pause
LOCK_SECONDS = 5 * 60


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def check_password(password, stored):
    try:
        method, rounds, salt, digest = stored.split("$")
        if method != "pbkdf2_sha256":
            return False
        found = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(found, bytes.fromhex(digest))
    except (ValueError, AttributeError):
        return False


def is_server_key(key):
    """True only for Supabase's secret/service_role key. The public key must not run this app."""
    if key.startswith("sb_secret_"):
        return True
    try:
        body = key.split(".")[1]
        body += "=" * (-len(body) % 4)
        return json.loads(base64.urlsafe_b64decode(body)).get("role") == "service_role"
    except (IndexError, ValueError, AttributeError):
        return False


# Compared against when the username is unknown, so both cases take the same time.
@st.cache_resource
def _decoy_hash():
    return hash_password(os.urandom(16).hex())


# Shared by every visitor, so opening a new tab does not reset the count.
@st.cache_resource
def _failures():
    return {"lock": threading.Lock(), "users": {}}


def _locked(store, name):
    with store["lock"]:
        count, since = store["users"].get(name, (0, 0))
        if count and time.time() - since > LOCK_SECONDS:
            store["users"].pop(name)
            return False
        return count >= MAX_FAILURES


def _record(store, name, ok):
    with store["lock"]:
        if ok:
            store["users"].pop(name, None)
        else:
            store["users"][name] = (store["users"].get(name, (0, 0))[0] + 1, time.time())


def logout():
    st.session_state.clear()


def require_login(users, hint=None, shared_lock=True):
    """Return the logged-in username, or show the login page and stop.

    users maps each username to a password hash. shared_lock=False counts wrong
    passwords per visitor, so one person cannot lock a public demo for everyone.
    """
    if not users:
        st.error("⚠️ لم يتم إعداد أي مستخدم. أضف المستخدمين في Secrets.")
        st.stop()

    session = st.session_state.get("auth")
    if session:
        active = time.time() - session["seen"] <= IDLE_SECONDS
        # Removing a user or changing their password ends their session.
        unchanged = users.get(session["user"]) == session["hash"]
        if active and unchanged:
            session["seen"] = time.time()
            return session["user"]
        st.session_state.clear()
        st.info("انتهت الجلسة. يرجى تسجيل الدخول مرة أخرى.")

    st.title("🔐 تسجيل الدخول")
    if hint:
        st.info(hint)
    with st.form("login"):
        name = st.text_input("اسم المستخدم").strip()
        password = st.text_input("كلمة المرور", type="password")
        sent = st.form_submit_button("دخول", use_container_width=True)
    if sent:
        # Unknown names share one counter, so the list cannot be flooded.
        counter = name if name in users else ""
        if shared_lock:
            failures = _failures()
        else:
            failures = st.session_state.setdefault("failures", {"lock": threading.Lock(), "users": {}})
        if _locked(failures, counter):
            st.error("محاولات كثيرة. حاول مرة أخرى بعد 5 دقائق.")
        else:
            ok = check_password(password, users.get(name) or _decoy_hash()) and name in users
            _record(failures, counter, ok)
            if ok:
                st.session_state["auth"] = {"user": name, "hash": users[name], "seen": time.time()}
                st.rerun()
            st.error("اسم المستخدم أو كلمة المرور غير صحيحة.")
    st.stop()
