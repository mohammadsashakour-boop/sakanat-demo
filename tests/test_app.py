"""Runs the real pages without a browser. Database tests use a stand-in, never a live project."""
import io
import time
from pathlib import Path

import pytest
import streamlit as st
import supabase
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

import auth
import demo_data

APP = str(Path(__file__).resolve().parent.parent / "app.py")
DEMO = (demo_data.DEMO_USER, demo_data.DEMO_PASSWORD)
HASH = auth.hash_password("a-real-password")


class FakeSupabase:
    """Records requests and can be told to fail."""

    def __init__(self):
        self.calls, self.broken = [], set()
        self.storage = self

    def table(self, name):
        return FakeQuery(self, name)

    def from_(self, bucket):
        assert bucket == "student_files"
        return self

    def record(self, *call):
        self.calls.append(call)
        if call[0] in self.broken:
            raise RuntimeError("PRIVATE DETAIL")

    def upload(self, path, content, options):
        self.record("upload", path, options)

    def remove(self, paths):
        self.record("remove", paths)

    def create_signed_url(self, path, seconds):
        self.record("sign", path, seconds)
        return {"signedURL": "https://example.test/private"}


class FakeQuery:
    def __init__(self, client, table):
        self.client, self.call = client, ["select", table]

    def select(self, columns):
        return self

    def order(self, column, desc=False):
        return self

    def update(self, changes):
        self.call = ["update", self.call[1], changes]
        return self

    def insert(self, row):
        self.call = ["insert", self.call[1], row]
        return self

    def delete(self):
        self.call = ["delete", self.call[1]]
        return self

    def eq(self, column, value):
        self.call.append((column, value))
        return self

    def execute(self):
        self.client.record(*self.call)
        self.data = getattr(demo_data, self.call[1].upper()) if self.call[0] == "select" else []
        return self


class Upload(io.BytesIO):
    def __init__(self, name, content):
        super().__init__(content)
        self.name, self.size = name, len(content)


@pytest.fixture(autouse=True)
def fresh_cache():
    st.cache_resource.clear()


@pytest.fixture
def database(monkeypatch):
    client = FakeSupabase()
    monkeypatch.setattr(supabase, "create_client", lambda url, key: client)
    return client


def open_app(secrets=None):
    app = AppTest.from_file(APP, default_timeout=20)
    for key, value in (secrets or {}).items():
        app.secrets[key] = value
    return app.run()


def open_real(key="sb_secret_test", users=None):
    users = {"owner": HASH} if users is None else users
    return open_app({"SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SECRET_KEY": key, "users": users})


def login(app, name=DEMO[0], password=DEMO[1]):
    app.text_input[0].set_value(name)
    app.text_input[1].set_value(password)
    return app.button[0].click().run()


def page_text(app):
    return " ".join(f"{getattr(e, 'value', '')} {getattr(e, 'label', '')}" for e in app.main)


def data(app):
    return app.session_state["demo_store"].tables


def test_demo_shows_nothing_before_login():
    app = open_app()
    assert not app.exception and not app.tabs
    assert demo_data.STUDENTS[0]["name"] not in page_text(app)


def test_demo_login_and_invented_data():
    app = login(open_app())
    assert not app.exception and len(app.tabs) == 4
    assert demo_data.STUDENTS[0]["name"] in page_text(app)


def test_demo_visitors_do_not_share_changes_or_lockouts():
    first, second = login(open_app()), login(open_app())
    first.button(key="del_1").click().run()
    assert data(first)["students"][0]["is_deleted"] and not data(second)["students"][0]["is_deleted"]
    third = open_app()
    for _ in range(6):
        login(third, DEMO[0], "wrong")
    assert "محاولات كثيرة" in third.error[0].value
    assert login(open_app()).tabs


def test_demo_password_does_not_open_a_real_database(database):
    assert not login(open_real()).tabs
    assert database.calls == []


def test_real_mode_without_users_stays_closed(database):
    app = open_real(users={})
    assert app.error and not app.text_input and database.calls == []


def test_real_login_and_shared_lockout(database):
    assert login(open_real(), "owner", "a-real-password").tabs
    for _ in range(5):
        assert not login(open_real(), "owner", "wrong").tabs
    assert "محاولات كثيرة" in login(open_real(), "owner", "a-real-password").error[0].value


@pytest.mark.parametrize("key", ["sb_publishable_x", "not-a-key", ""])
def test_public_database_key_is_refused(database, key):
    assert not login(open_real(key), "owner", "a-real-password").tabs
    assert database.calls == []


def test_idle_session_and_logout():
    app = login(open_app())
    app.session_state["auth"]["seen"] = time.time() - auth.IDLE_SECONDS - 1
    assert not app.run().tabs
    app = login(open_app())
    next(b for b in app.button if b.label == "تسجيل الخروج").click().run()
    assert not app.tabs


def test_demo_file_is_offered_only_after_a_click_and_expires():
    app = login(open_app())
    assert "link_file_id_1" not in app.session_state
    app.button(key="show_file_id_1").click().run()
    content, expires = app.session_state["link_file_id_1"]
    assert not app.exception and content.startswith(b"%PDF-") and 100 < expires - time.time() <= 120


def test_real_file_uses_a_two_minute_link(database):
    app = login(open_real(), "owner", "a-real-password")
    app.button(key="show_file_id_1").click().run()
    assert ("sign", "sample-id.pdf", 120) in database.calls and not app.exception


def test_stored_text_cannot_run_as_page_code():
    app = login(open_app())
    data(app)["students"][0].update(name="<img src=x onerror=alert(1)>", notes="<script>x</script>")
    app.run()
    card = next(m.value for m in app.markdown if 'class="st-card"' in m.value)
    assert "<script>" not in card and "<img" not in card and "&lt;script&gt;" in card


def test_move_restore_and_permanent_delete():
    app = login(open_app())
    app.selectbox(key="mv_1").select(3).run()
    app.button(key="btn_mv_1").click().run()
    assert data(app)["students"][0]["apartment_id"] == 3
    assert not [b for b in app.button if b.key == "perm_apt_4"]      # a tenant still belongs to it
    assert app.button(key="perm_std_5").disabled
    app.checkbox(key="sure_std_5").check().run()
    app.button(key="perm_std_5").click().run()
    assert 5 not in [s["id"] for s in data(app)["students"]]
    app.checkbox(key="sure_apt_4").check().run()
    app.button(key="perm_apt_4").click().run()
    assert 4 not in [a["id"] for a in data(app)["apartments"]] and not app.exception


def test_failed_file_delete_keeps_the_record_and_hides_details(database):
    app = login(open_real(), "owner", "a-real-password")
    database.broken.add("remove")
    app.checkbox(key="sure_file_id_1").check().run()
    app.button(key="del_file_id_1").click().run()
    assert app.error and "PRIVATE DETAIL" not in page_text(app)
    assert not [c for c in database.calls if c[0] == "update"]


def add_student(monkeypatch, app, upload):
    monkeypatch.setattr(DeltaGenerator, "file_uploader",
                        lambda self, label, **options: upload if label == "وثيقة الهوية الشخصية" else None)
    monkeypatch.setattr(st, "file_uploader", lambda *args, **options: None)
    app.run()
    values = {"اسم الطالبة الكامل *": "New Tenant", "رقم هاتف الطالبة الشخصي *": "1", "رقم هاتف ولي الأمر الحركي *": "2"}
    for box in app.text_input:
        if box.label in values:
            box.set_value(values[box.label])
    return next(b for b in app.button if "حفظ" in b.label).click().run()


def test_add_student_gives_the_file_a_random_name(monkeypatch):
    app = add_student(monkeypatch, login(open_app()), Upload("New Tenant.pdf", b"%PDF-1"))
    row = data(app)["students"][0]
    assert not app.exception and row["name"] == "New Tenant"
    assert row["file_id"].endswith(".pdf") and "Tenant" not in row["file_id"]
    assert row["file_id"] in app.session_state["demo_store"].files


@pytest.mark.parametrize("upload", [
    Upload("fake.pdf", b"<html>"), Upload("page.html", b"%PDF-1"), Upload("big.pdf", b"%PDF-" + b"0" * 10 * 1024 * 1024),
])
def test_bad_files_are_refused(monkeypatch, upload):
    app = add_student(monkeypatch, login(open_app()), upload)
    assert app.error and len(data(app)["students"]) == len(demo_data.STUDENTS)


def test_failed_save_removes_the_uploaded_file(monkeypatch, database):
    app = login(open_real(), "owner", "a-real-password")
    database.broken.add("insert")
    add_student(monkeypatch, app, Upload("a.pdf", b"%PDF-1"))
    uploaded = next(c[1] for c in database.calls if c[0] == "upload")
    assert ("remove", [uploaded]) in database.calls and app.error
