import datetime
import html
import logging
import time
import uuid

import streamlit as st
from supabase import create_client

import demo_data
from auth import hash_password, is_server_key, logout, require_login
from store import DemoStore, SupabaseStore

LINK_SECONDS = 120              # private file links stop working after 2 minutes
MAX_FILE_BYTES = 10 * 1024 * 1024
FILE_LABELS = {"file_id": "الهوية", "file_contract": "العقد", "file_kumbiala": "الكمبيالة"}
FILE_TYPES = {
    "pdf": ("application/pdf", b"%PDF-"),
    "png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    "jpg": ("image/jpeg", b"\xff\xd8\xff"),
    "jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}
log = logging.getLogger("sakanat")

# --- 1. إعدادات النظام وتصميم الصفحة ---
st.set_page_config(
    page_title="سكنات | Sakanat",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- 2. واجهة التصميم المتقدمة (Responsive CSS) ---
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700&display=swap');
    
    /* ضبط الخط والاتجاهات لجميع العناصر */
    * { 
        font-family: 'Cairo', sans-serif !important; 
        direction: rtl; 
        text-align: right; 
    }
    
    /* الأيقونات تحتاج خطها الخاص */
    [data-testid="stIconMaterial"] { font-family: 'Material Symbols Rounded' !important; direction: ltr; }

    /* تصميم بطاقات الطالبات الفاخر */
    .st-card {
        background: #ffffff; 
        padding: 22px; 
        border-radius: 14px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05); 
        border-right: 7px solid #2E86C1;
        margin-bottom: 20px; 
        border-left: 1px solid #eaeaea; 
        border-top: 1px solid #eaeaea; 
        border-bottom: 1px solid #eaeaea;
        transition: transform 0.2s ease;
    }
    .st-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
    }
    
    /* شارات الحالة الملونة */
    .status-badge-ok { 
        background: #E8F8F5; 
        color: #117864; 
        padding: 6px 12px; 
        border-radius: 8px; 
        font-size: 13px; 
        font-weight: 700; 
    }
    .status-badge-warn { 
        background: #FADBD8; 
        color: #78281F; 
        padding: 6px 12px; 
        border-radius: 8px; 
        font-size: 13px; 
        font-weight: 700; 
    }
    
    /* إخفاء القوائم الجانبية تماماً لمنح مساحة كاملة للشاشات الصغيرة */
    [data-testid="collapsedControl"] { display: none !important; }
    [data-testid="stSidebar"] { display: none !important; }
    
    /* تحسين مظهر التبويبات العلوية */
    button[data-baseweb="tab"] { 
        font-size: 16px !important; 
        font-weight: 600 !important; 
        padding: 10px 16px !important;
    }
    
    /* تنسيق قسم التوقيع السفلي */
    .footer-signature {
        text-align: center !important;
        padding: 25px 0;
        font-size: 14px;
        color: #888888;
        font-weight: 400;
        letter-spacing: 0.5px;
        border-top: 1px solid #eeeeee;
        margin-top: 40px;
    }
    .footer-signature strong {
        color: #2E86C1;
        font-weight: 600;
    }
    </style>
    """, unsafe_allow_html=True)

# --- 3. تسجيل الدخول: لا يتم تحميل أي بيانات قبل هذا السطر ---
# Without a database in Secrets, the app runs as a demo with invented data.
try:
    DEMO = "SUPABASE_URL" not in st.secrets
except FileNotFoundError:
    DEMO = True

@st.cache_resource
def demo_users():
    return {demo_data.DEMO_USER: hash_password(demo_data.DEMO_PASSWORD)}

if DEMO:
    user = require_login(
        demo_users(),
        f"Demo with invented data. Username: **{demo_data.DEMO_USER}** · Password: **{demo_data.DEMO_PASSWORD}**",
        shared_lock=False,
    )
else:
    user = require_login({str(k): str(v) for k, v in st.secrets.get("users", {}).items()})

# --- 4. الاتصال بقاعدة البيانات (Supabase) ---
@st.cache_resource
def connect(url, key):
    return create_client(url, key)

def open_store():
    if DEMO:
        if "demo_store" not in st.session_state:
            st.session_state["demo_store"] = DemoStore(demo_data.APARTMENTS, demo_data.STUDENTS, demo_data.FILES)
        return st.session_state["demo_store"]
    key = st.secrets["SUPABASE_SECRET_KEY"]
    if not is_server_key(key):
        raise ValueError("SUPABASE_SECRET_KEY is not a secret/service_role key")
    return SupabaseStore(connect(st.secrets["SUPABASE_URL"], key))

try:
    store = open_store()
except Exception:
    log.exception("Database setup failed")
    st.error("⚠️ خطأ في الاتصال بقاعدة البيانات. تأكد من إعدادات Secrets في منصة Streamlit.")
    st.stop()

# --- 5. دالات النظام الأساسية ---
def safe(value, fallback="غير متوفر"):
    """Show stored text as text, so a name or note can never run as page code."""
    return html.escape(str(value)) if value not in (None, "") else fallback

def fail(message):
    """Keep the technical details in the server log, not on the page."""
    log.exception(message)
    st.error(f"🛑 {message}")
    st.stop()

def file_problem(file):
    """Return what is wrong with an uploaded file, or None if it is fine."""
    ext = file.name.rsplit(".", 1)[-1].lower()
    if ext not in FILE_TYPES:
        return "نوع الملف غير مسموح. استخدم PDF أو JPG أو PNG."
    if file.size > MAX_FILE_BYTES:
        return "حجم الملف أكبر من 10 ميغابايت."
    if not file.getvalue().startswith(FILE_TYPES[ext][1]):
        return "محتوى الملف لا يطابق نوعه."
    return None

def upload_file(file):
    # اسم عشوائي حتى لا يظهر اسم الطالبة في الرابط
    ext = file.name.rsplit(".", 1)[-1].lower()
    path = f"{uuid.uuid4().hex}.{ext}"
    store.upload(path, file.getvalue(), FILE_TYPES[ext][0])
    return path

def discard_files(paths):
    """Clean up uploads when saving the record failed."""
    for path in paths:
        try:
            store.remove_file(path)
        except Exception:
            log.exception("Could not remove an unused upload")

# جلب البيانات الحالية من السيرفر
try:
    all_apartments, all_students = store.load()
except Exception:
    fail("تعذر تحميل البيانات.")

apt_names = {a['id']: a['name'] for a in all_apartments}
active_apts = [a for a in all_apartments if not a.get('is_deleted')]
active_apt_ids = [a['id'] for a in active_apts]

# --- 6. الواجهة الرئيسية للهاتف والكمبيوتر ---
top1, top2 = st.columns([5, 1])
top1.title("🏢 لوحة إدارة سكنات الطالبات")
top2.text(f"👤 {user}")
if top2.button("تسجيل الخروج", use_container_width=True):
    logout()
    st.rerun()

if DEMO:
    st.warning("نسخة تجريبية: كل البيانات مُختلقة وتُحذف عند إغلاق الصفحة. لا ترفع مستندات حقيقية.  \nDemo: all data is invented and disappears when you leave. Do not upload real documents.")

tab1, tab2, tab3, tab4 = st.tabs([
    "👥 إدارة الطالبات", 
    "➕ إضافة طالبة", 
    "🏢 إدارة الشقق", 
    "🗑️ سلة المحذوفات"
])

# ==========================================
# التبويب الأول: إدارة الطالبات النشطات
# ==========================================
with tab1:
    c1, c2, c3 = st.columns([2, 2, 1])
    search_q = c1.text_input("🔍 بحث باسم الطالبة:")
    
    apt_filter = c2.selectbox("📍 تصفية حسب الشقة:", [None] + active_apt_ids,
                              format_func=lambda i: "الكل" if i is None else apt_names[i])
    show_missing_only = c3.toggle("⚠️ النواقص فقط")

    active_students = [s for s in all_students if not s.get('is_deleted', False)]
    
    # تطبيق الفلاتر ديناميكياً
    if apt_filter is not None:
        active_students = [s for s in active_students if s.get('apartment_id') == apt_filter]
    if search_q:
        active_students = [s for s in active_students if search_q.lower() in s['name'].lower()]
    if show_missing_only:
        active_students = [s for s in active_students if not all([s.get('file_id'), s.get('file_contract'), s.get('file_kumbiala')])]

    if not active_students:
        st.info("لا توجد طالبات نشطات يطابقن خيارات البحث المحددة.")

    for s in active_students:
        sid = s['id']
        has_all_files = all([s.get('file_id'), s.get('file_contract'), s.get('file_kumbiala')])
        status_html = "<span class='status-badge-ok'>✅ ملفات مكتملة</span>" if has_all_files else "<span class='status-badge-warn'>⚠️ نواقص في الملفات</span>"
        apt_name = apt_names.get(s.get('apartment_id'), 'غير محدد')
        
        st.markdown(f"""
            <div class="st-card">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                    <h3 style="color:#2E86C1; margin:0; font-size:20px; font-weight:700;">{safe(s['name'])}</h3>
                    {status_html}
                </div>
                <div style="color:#333333; font-size:15px; line-height: 1.7; margin-bottom:8px;">
                    <b>🏢 الشقة السكنية:</b> {safe(apt_name)} <br>
                    <b>📞 هاتف الطالبة:</b> {safe(s['phone'])} <br>
                    <b>👨‍👩‍👧 هاتف ولي الأمر:</b> {safe(s.get('parent_phone'))} <br>
                    <b>📅 تاريخ توقيع العقد:</b> {safe(s.get('contract_date'))}
                </div>
                <div style="color:#666666; font-size:13px; background:#f8f9fa; padding:8px 12px; border-radius:6px; border-right:3px solid #ccc; margin-top:8px;">
                    📝 <b>ملاحظات إدارية:</b> {safe(s.get('notes'), 'لا يوجد ملاحظات مسجلة')}
                </div>
            </div>
        """, unsafe_allow_html=True)
        
        with st.expander(f"⚙️ لوحة التحكم بالمستندات والإجراءات لـ ({s['name']})"):
            st.write("📂 **إدارة المرفقات والمستندات الثبوتية:**")
            for col, (db_col, label) in zip(st.columns(3), FILE_LABELS.items()):
                with col:
                    if s.get(db_col):
                        link_key = f"link_{db_col}_{sid}"
                        # الرابط يُنشأ عند الطلب فقط، ويتوقف بعد دقيقتين
                        if st.button(f"👁️ عرض {label}", key=f"show_{db_col}_{sid}", use_container_width=True):
                            try:
                                found = store.read_file(s[db_col]) if DEMO else store.private_link(s[db_col], LINK_SECONDS)
                                st.session_state[link_key] = (found, time.time() + LINK_SECONDS)
                            except Exception:
                                fail("تعذر فتح الملف.")
                        link, expires = st.session_state.get(link_key, (None, 0))
                        if link and time.time() < expires:
                            if DEMO:
                                st.download_button("تنزيل الملف (صالح لدقيقتين)", link, file_name=s[db_col],
                                                   key=f"get_{db_col}_{sid}", use_container_width=True)
                            else:
                                st.link_button("فتح الملف (صالح لدقيقتين)", link, use_container_width=True)
                        sure = st.checkbox("تأكيد حذف السند", key=f"sure_{db_col}_{sid}")
                        if st.button("🗑️ حذف السند", key=f"del_{db_col}_{sid}", disabled=not sure, use_container_width=True):
                            try:
                                store.remove_file(s[db_col])
                                store.update("students", sid, {db_col: None})
                            except Exception:
                                fail("تعذر حذف السند.")
                            st.session_state.pop(link_key, None)
                            st.rerun()
                    else:
                        # يفتح واجهة الكاميرا أو ألبوم الصور تلقائياً على الهواتف الذكية
                        new_f = st.file_uploader(f"رفع {label}", type=list(FILE_TYPES), key=f"up_{db_col}_{sid}")
                        if new_f:
                            problem = file_problem(new_f)
                            if problem:
                                st.error(problem)
                            else:
                                saved = []
                                try:
                                    saved.append(upload_file(new_f))
                                    store.update("students", sid, {db_col: saved[0]})
                                except Exception:
                                    discard_files(saved)
                                    fail("تعذر رفع الملف.")
                                st.rerun()
            
            st.divider()
            st.write("🔄 **عمليات النقل والحذف السريع:**")
            edit_c1, edit_c2 = st.columns(2)
            
            with edit_c1:
                current = s.get('apartment_id')
                current_idx = active_apt_ids.index(current) if current in active_apt_ids else None
                new_apt = st.selectbox("نقل الطالبة إلى شقة أخرى:", active_apt_ids, index=current_idx,
                                       format_func=apt_names.get, placeholder="اختر شقة", key=f"mv_{sid}")
                if st.button("تأكيد النقل السكني", key=f"btn_mv_{sid}", disabled=new_apt is None, use_container_width=True):
                    try:
                        store.update("students", sid, {"apartment_id": new_apt})
                    except Exception:
                        fail("تعذر نقل الطالبة.")
                    st.rerun()
                    
            with edit_c2:
                st.write("") 
                st.write("")
                if st.button("🗑️ إرسال الطالبة إلى سلة المحذوفات", type="primary", key=f"del_{sid}", use_container_width=True):
                    store.update("students", sid, {"is_deleted": True})
                    st.rerun()

# ==========================================
# التبويب الثاني: تسجيل طالبة جديدة
# ==========================================
with tab2:
    st.subheader("➕ تسجيل وتسكين طالبة جديدة")
    
    if not active_apts:
        st.warning("⚠️ لا توجد شقق نشطة متاحة في النظام حالياً. يرجى إضافة شقة أولاً من تبويب 'إدارة الشقق'.")
    else:
        with st.form("add_student_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            n_name = col1.text_input("اسم الطالبة الكامل *")
            n_apt = col2.selectbox("تخصيص الشقة السكنية *", active_apt_ids, format_func=apt_names.get)
            
            col3, col4 = st.columns(2)
            n_phone = col3.text_input("رقم هاتف الطالبة الشخصي *")
            n_parent = col4.text_input("رقم هاتف ولي الأمر الحركي *")
            
            n_date = st.date_input("تاريخ توقيع وتحرير العقد الرسمي", datetime.date.today())
            n_notes = st.text_area("شروط خاصة أو ملاحظات إضافية")
            
            st.write("📄 **المرفقات المبدئية (يمكن تصويرها بالكاميرا أو تخطيها ورفعها لاحقاً):**")
            up1, up2, up3 = st.columns(3)
            f_id = up1.file_uploader("وثيقة الهوية الشخصية", type=list(FILE_TYPES))
            f_con = up2.file_uploader("نسخة عقد الإيجار", type=list(FILE_TYPES))
            f_kum = up3.file_uploader("سند الكمبيالة الموقع", type=list(FILE_TYPES))
            
            submitted = st.form_submit_button("💾 حفظ وإدخال بيانات الطالبة الفورية", use_container_width=True)
            
            if submitted:
                uploads = {"file_id": f_id, "file_contract": f_con, "file_kumbiala": f_kum}
                problems = [f"{FILE_LABELS[k]}: {file_problem(f)}" for k, f in uploads.items() if f and file_problem(f)]
                if problems:
                    st.error(" | ".join(problems))
                elif n_name.strip() and n_phone.strip() and n_parent.strip():
                    paths = {}
                    try:
                        for column, f in uploads.items():
                            if f:
                                paths[column] = upload_file(f)
                        store.add("students", {
                            "name": n_name.strip(), "phone": n_phone.strip(), "parent_phone": n_parent.strip(),
                            "apartment_id": n_apt, "contract_date": str(n_date),
                            "notes": n_notes, "is_deleted": False, **paths
                        })
                    except Exception:
                        discard_files(paths.values())
                        fail("تعذر حفظ بيانات الطالبة.")
                    st.toast("✅ تم تسجيل وإضافة بيانات الطالبة بنجاح!")
                    st.rerun()
                else:
                    st.error("⚠️ يرجى تعبئة كافة الحقول الإجبارية التي تحتوي على علامة (*)")

# ==========================================
# التبويب الثالث: إدارة الشقق
# ==========================================
with tab3:
    st.subheader("🏢 لوحة التحكم وبناء الشقق الإيجارية")
    
    with st.expander("➕ إضافة شقة سكنية جديدة إلى النظام", expanded=False):
        with st.form("add_apartment_form", clear_on_submit=True):
            new_apt_name = st.text_input("اسم أو رقم الشقة الجديدة (مثال: شقة 4 - الطابق الثاني) *")
            apt_submitted = st.form_submit_button("🔨 إنشاء وإضافة الشقة الآن", use_container_width=True)
            
            if apt_submitted:
                if new_apt_name.strip():
                    store.add("apartments", {"name": new_apt_name.strip(), "is_deleted": False})
                    st.success("✅ تم إضافة الشقة بنجاح إلى النظام!")
                    st.rerun()
                else:
                    st.error("⚠️ يرجى كتابة اسم الشقة بشكل صحيح.")
                    
    st.divider()
    st.write("📋 **سجل الشقق الفعالة الحالية في السكن:**")
    
    active_apts_list = [a for a in all_apartments if not a.get('is_deleted', False)]
    if not active_apts_list:
        st.info("لا توجد شقق مسجلة وفعالة حالياً.")
        
    for apt in active_apts_list:
        # حساب عدد الطالبات في كل شقة ديناميكياً
        count_stds = len([s for s in all_students if not s.get('is_deleted', False) and s.get('apartment_id') == apt['id']])
        
        st.markdown(f"""
            <div style="background:#F4F6F6; padding:14px 20px; border-radius:10px; margin-bottom:10px; display:flex; justify-content:space-between; align-items:center; border: 1px solid #e5e8e8;">
                <span style="font-size:16px; font-weight:700; color:#1F618D;">🏢 {safe(apt['name'])}</span>
                <span style="background:#E5E8E8; padding:4px 10px; border-radius:6px; font-size:13px; color:#5D6D7E; font-weight:600;">عدد الطالبات: {count_stds}</span>
            </div>
        """, unsafe_allow_html=True)
        
        if st.button(f"🗑️ إرسال ({apt['name']}) إلى سلة المحذوفات", key=f"del_apt_{apt['id']}", use_container_width=True):
            store.update("apartments", apt['id'], {"is_deleted": True})
            st.rerun()

# ==========================================
# التبويب الرابع: سلة المحذوفات المشتركة
# ==========================================
with tab4:
    st.subheader("🗑️ سلة المحذوفات وإدارة البيانات المسترجعة")
    
    st.write("### 👥 سجل الطالبات المحذوفات مؤقتاً")
    deleted_students = [s for s in all_students if s.get('is_deleted')]
    
    if not deleted_students:
        st.info("سلة محذوفات الطالبات فارغة تماماً.")
    else:
        for ds in deleted_students:
            dsid = ds['id']
            st.text(f"👤 {ds['name']} (رقم الهاتف: {ds['phone']})")
            rc1, rc2 = st.columns(2)
            if rc1.button("🔄 استعادة النظام والطالبة", key=f"res_std_{dsid}", use_container_width=True):
                store.update("students", dsid, {"is_deleted": False})
                st.rerun()
            sure = rc2.checkbox("تأكيد الحذف النهائي", key=f"sure_std_{dsid}")
            if rc2.button("❌ حذف قطعي ونهائي", key=f"perm_std_{dsid}", type="primary", disabled=not sure, use_container_width=True):
                try:
                    for f_key in FILE_LABELS:
                        if ds.get(f_key):
                            store.remove_file(ds[f_key])
                    store.delete("students", dsid)
                except Exception:
                    fail("تعذر الحذف النهائي.")
                st.rerun()
            st.divider()
            
    st.write("### 🏢 سجل الشقق المحذوفة مؤقتاً")
    deleted_apartments = [a for a in all_apartments if a.get('is_deleted')]
    
    if not deleted_apartments:
        st.info("سلة محذوفات الشقق فارغة تماماً.")
    else:
        for da in deleted_apartments:
            daid = da['id']
            st.text(f"🏢 {da['name']}")
            rac1, rac2 = st.columns(2)
            if rac1.button("🔄 إعادة تفعيل الشقة السكنية", key=f"res_apt_{daid}", use_container_width=True):
                store.update("apartments", daid, {"is_deleted": False})
                st.rerun()
            # لا تُحذف شقة ما زالت مرتبطة بطالبات، حتى لو كنّ في سلة المحذوفات
            if any(s.get('apartment_id') == daid for s in all_students):
                rac2.caption("لا يمكن حذفها نهائياً لأنها مرتبطة بطالبات.")
            else:
                sure = rac2.checkbox("تأكيد الحذف النهائي", key=f"sure_apt_{daid}")
                if rac2.button("❌ تدمير وإزالة نهائية", key=f"perm_apt_{daid}", type="primary", disabled=not sure, use_container_width=True):
                    try:
                        store.delete("apartments", daid)
                    except Exception:
                        fail("تعذر حذف الشقة.")
                    st.rerun()
            st.divider()

# --- 7. التوقيع السفلي للنظام الخاص بالمطور ---
st.markdown('<div class="footer-signature"><strong>Made by Sofian</strong></div>', unsafe_allow_html=True)
