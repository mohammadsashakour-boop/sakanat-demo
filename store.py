"""Where the data lives. The page code uses the same methods for both stores."""
import copy
import itertools

BUCKET = "student_files"


class SupabaseStore:
    """Real database and private file storage."""

    is_demo = False

    def __init__(self, client):
        self.client = client

    def load(self):
        apartments = self.client.table("apartments").select("*").order("name").execute().data
        students = self.client.table("students").select("*").order("created_at", desc=True).execute().data
        return apartments, students

    def add(self, table, row):
        self.client.table(table).insert(row).execute()

    def update(self, table, row_id, changes):
        self.client.table(table).update(changes).eq("id", row_id).execute()

    def delete(self, table, row_id):
        self.client.table(table).delete().eq("id", row_id).execute()

    def upload(self, path, content, content_type):
        self.client.storage.from_(BUCKET).upload(path, content, {"content-type": content_type})

    def remove_file(self, path):
        self.client.storage.from_(BUCKET).remove([path])

    def private_link(self, path, seconds):
        return self.client.storage.from_(BUCKET).create_signed_url(path, seconds)["signedURL"]


class DemoStore:
    """Invented data kept in memory. Each visitor gets a separate copy that disappears afterwards."""

    is_demo = True

    def __init__(self, apartments, students, files):
        self.tables = {"apartments": copy.deepcopy(apartments), "students": copy.deepcopy(students)}
        self.files = dict(files)
        self.ids = itertools.count(1000)

    def load(self):
        apartments = sorted(self.tables["apartments"], key=lambda row: row["name"])
        return copy.deepcopy(apartments), copy.deepcopy(self.tables["students"])

    def add(self, table, row):
        self.tables[table].insert(0, {"id": next(self.ids), **row})

    def update(self, table, row_id, changes):
        for row in self.tables[table]:
            if row["id"] == row_id:
                row.update(changes)

    def delete(self, table, row_id):
        self.tables[table] = [row for row in self.tables[table] if row["id"] != row_id]

    def upload(self, path, content, content_type):
        self.files[path] = content

    def remove_file(self, path):
        self.files.pop(path, None)

    def read_file(self, path):
        return self.files[path]
