"""Invented apartments, tenants and documents. Nothing here describes a real person."""

DEMO_USER = "demo"
DEMO_PASSWORD = "demo-1234"     # public on purpose: it only opens the invented data below


def sample_pdf(title):
    """Build a small one-page PDF that is clearly marked as a sample."""
    text = f"BT /F1 24 Tf 60 700 Td (SAMPLE - NOT A REAL DOCUMENT) Tj 0 -40 Td ({title}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return pdf + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)


FILES = {
    "sample-id.pdf": sample_pdf("Identity document"),
    "sample-contract.pdf": sample_pdf("Rental contract"),
    "sample-note.pdf": sample_pdf("Promissory note"),
}

APARTMENTS = [
    {"id": 1, "name": "شقة 1 - الطابق الأول", "is_deleted": False},
    {"id": 2, "name": "شقة 2 - الطابق الأول", "is_deleted": False},
    {"id": 3, "name": "شقة 3 - الطابق الثاني", "is_deleted": False},
    {"id": 4, "name": "شقة 4 - مغلقة", "is_deleted": True},
]


def _student(row_id, name, apartment_id, date, notes="", files=0, deleted=False):
    paths = list(FILES)[:files] + [None] * (3 - files)
    return {
        "id": row_id, "name": name, "phone": f"000-000-{row_id:04d}", "parent_phone": f"000-111-{row_id:04d}",
        "apartment_id": apartment_id, "contract_date": date, "notes": notes, "is_deleted": deleted,
        "file_id": paths[0], "file_contract": paths[1], "file_kumbiala": paths[2],
    }


STUDENTS = [
    _student(1, "لينا التجريبية", 1, "2026-09-01", "عقد لمدة سنة دراسية", files=3),
    _student(2, "سارة المثال", 1, "2026-09-03", files=2),
    _student(3, "نور النموذج", 2, "2026-09-10", "تفضل الطابق الأول", files=3),
    _student(4, "ريم الافتراضية", 3, "2026-10-01", files=1),
    _student(5, "هبة العينة", 4, "2026-02-01", "انتهى العقد", deleted=True),
]
