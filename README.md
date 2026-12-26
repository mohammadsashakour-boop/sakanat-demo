# Sakanat: student housing manager

A web app for running student apartments: tenants, contracts, documents and rooms in one place. The interface is in Arabic and works on phones.

I designed the original for a family business that rents apartments to students. It started as a Python desktop app and became this web app. **This repository contains only invented tenants and sample documents.**

![Tenant list with invented tenants](screenshots/tenants.jpg)

## Try it

You need Python 3.11 or newer. No database or account is needed.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Log in with username `demo` and password `demo-1234`. Each visitor gets a separate copy of the data, which disappears afterwards.

### Finding your way around in English

| Arabic | Meaning |
|---|---|
| إدارة الطالبات | Manage tenants: search, filter, documents, move, delete |
| إضافة طالبة | Add a tenant |
| إدارة الشقق | Manage apartments |
| سلة المحذوفات | Recycle bin: restore or permanently delete |
| النواقص فقط | Show only tenants with missing documents |
| عرض | View a document |

## How it works

| File | What it does |
|---|---|
| `app.py` | Pages, forms and input checks (Streamlit) |
| `auth.py` | Login, password hashing, lockout and session timeout |
| `store.py` | Two data stores with the same methods: Supabase, or memory for the demo |
| `demo_data.py` | Invented tenants and sample PDFs |
| `database.sql` | Tables and access rules for a new Supabase project |
| `tests/` | Automated tests for the demo and database modes |

## Security

An earlier web version trusted anyone who had the link: it had no login, and documents used public links. I treated that as the main problem to solve in this version.

- **Login first.** No tenant data is loaded before login. Passwords are stored as salted PBKDF2 hashes.
- **Limited guessing and sessions.** Five wrong passwords cause a five-minute pause. Thirty idle minutes end the session.
- **Private documents.** With a database, each file link is created on request and expires after two minutes. File names are random, so they do not reveal a tenant's name.
- **Closed database.** Supabase's public key cannot read or change the tables.
- **Checked input.** Uploads are limited to PDF, JPG and PNG files up to 10 MB, and the first bytes must match the file type. Stored text is escaped before it is shown.

In the demo, files are downloaded from memory instead of through expiring links.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests cover login, lockout, file checks, deletion and what happens when the database fails. They use a stand-in for Supabase, so they do not prove that a live project is set up correctly.

## Limits

- Every user has the same permissions.
- There is no history of who changed what.
- The interface is in Arabic only.

## Who did what

I planned the system, its features and its interface, wrote parts of the code and fixed bugs. I used AI coding tools throughout. The security changes, tests and demo mode in this version were written mainly with Claude.
