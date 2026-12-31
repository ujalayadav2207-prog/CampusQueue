"""Phase 4A integration-style tests.

HONEST SCOPE: no local Postgres and no Flask in this environment, so these
use a fake connection that mimics Postgres atomic-UPDATE semantics under a
lock, plus SQL/source assertions and real Node execution of the JS ordering
functions. They are NOT real database integration tests.
"""
import json, subprocess, sys, threading, types, unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

for name in ["psycopg", "psycopg.rows", "psycopg.errors", "psycopg_pool",
             "werkzeug", "werkzeug.security"]:
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["psycopg.rows"].dict_row = object
sys.modules["psycopg.errors"].UniqueViolation = type("UniqueViolation", (Exception,), {})
sys.modules["psycopg_pool"].ConnectionPool = object
sys.modules["werkzeug.security"].generate_password_hash = lambda x: x
sys.modules["werkzeug.security"].check_password_hash = lambda a, b: a == b
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import database


class Cursor:
    def __init__(self, rows=None, rowcount=0):
        self._rows = rows or []
        self.rowcount = rowcount
    def fetchall(self): return self._rows
    def fetchone(self): return self._rows[0] if self._rows else None


class FakeRecallDB:
    """Mimics the single atomic UPDATE ... RETURNING under a row lock."""
    def __init__(self, recall_count=0, status="Skipped"):
        self.token = {"status": status, "recall_count": recall_count, "recalled": False}
        self.lock = threading.Lock()
        self.sql = []
    @contextmanager
    def conn(self):
        yield self
    def execute(self, sql, params=()):
        self.sql.append(sql)
        assert "CASE WHEN recall_count" in sql and "RETURNING" in sql
        with self.lock:  # Postgres row lock serialises concurrent UPDATEs
            if self.token["status"] != "Skipped":
                return Cursor()
            if self.token["recall_count"] < database.MAX_RECALLS:
                self.token.update(status="Waiting", recalled=True,
                                  recall_count=self.token["recall_count"] + 1)
            else:
                self.token.update(status="Cancelled", recalled=False)
            return Cursor([dict(self.token)], rowcount=1)


def recall_with(db, number="P-001"):
    with mock.patch.object(database, "get_db_connection", db.conn):
        return database.recall_token(number)


class RecallIntegration(unittest.TestCase):
    def test_three_recalls_then_fourth_auto_cancels(self):
        db = FakeRecallDB()
        for i in range(3):
            self.assertEqual(recall_with(db), "recalled")
            self.assertEqual(db.token["recall_count"], i + 1)
            db.token["status"] = "Skipped"  # staff skips it again
        self.assertEqual(recall_with(db), "cancelled")
        self.assertEqual(db.token["status"], "Cancelled")
        self.assertEqual(db.token["recall_count"], 3)
        # Further requests: no-op, never exceeds limit
        self.assertIsNone(recall_with(db))
        self.assertEqual(db.token["recall_count"], 3)

    def test_concurrent_recalls_never_exceed_limit(self):
        db = FakeRecallDB(recall_count=2)  # one chance left
        results = []
        def worker():
            # Each thread needs the token Skipped; first winner flips it to
            # Waiting, others see non-Skipped (None) — as in Postgres.
            results.append(recall_with(db))
        threads = [threading.Thread(target=worker) for _ in range(10)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(results.count("recalled"), 1)
        self.assertLessEqual(db.token["recall_count"], 3)

    def test_recall_sql_is_single_atomic_statement(self):
        db = FakeRecallDB()
        recall_with(db)
        self.assertEqual(len(db.sql), 1)


class FakeBookDB:
    def __init__(self): self.insert = None
    @contextmanager
    def conn(self): yield self
    @contextmanager
    def transaction(self): yield
    def execute(self, sql, params=()):
        if "INSERT INTO tokens" in sql:
            self.insert = (sql, params); return Cursor(rowcount=1)
        return Cursor([])  # advisory lock + existing tokens


class BookingPricePersistence(unittest.TestCase):
    def test_server_price_persisted_in_insert(self):
        price = database.calculate_print_price(10, 2, "Colour")
        db = FakeBookDB()
        details = {"service": "Print Shop", "priority": "Normal", "pages": 10,
                   "copies": 2, "colour": "Colour", "price": price}
        with mock.patch.object(database, "get_db_connection", db.conn):
            token = database.book_token(details, "P", "student:1", 1)
        self.assertEqual(token["price"], 200)
        sql, params = db.insert
        self.assertIn("price", sql)
        self.assertIn(200, params)  # persisted value, not browser-supplied

    def test_migration_sql_compatible_with_existing_records(self):
        src = (ROOT / "database.py").read_text()
        self.assertIn("ADD COLUMN IF NOT EXISTS price INTEGER", src)
        self.assertIn("ADD COLUMN IF NOT EXISTS recall_count INTEGER NOT NULL DEFAULT 0", src)
        # Additive only for these columns: no DROP/UPDATE of tokens price/recall
        self.assertNotIn("DROP COLUMN IF EXISTS price", src)
        self.assertNotIn("DROP COLUMN IF EXISTS recall_count", src)


class StaffPrintDetails(unittest.TestCase):
    def test_staff_api_and_ui_expose_print_details(self):
        app_src = (ROOT / "app.py").read_text()
        staff_js = (ROOT / "static/js/staff.js").read_text()
        # Staff API returns full active token rows (pages/copies/colour/price)
        self.assertIn('"/api/tokens"', app_src)
        self.assertIn("get_active_tokens()", app_src)
        for field in ["token.pages", "token.copies", "token.colour", "token.price"]:
            self.assertIn(field, staff_js)
        self.assertIn("printDetails(current)", staff_js)
        self.assertIn("printDetails(token)", staff_js)
        # Auto-cancel message surfaced, not generic failure
        self.assertIn('data.status === "cancelled"', staff_js)
        self.assertIn("alert(data.message)", staff_js)


FIXTURE = [
    {"id": 1, "number": "P-001", "priority": "Urgent", "status": "Waiting", "calledAt": None, "recalled": False},
    {"id": 2, "number": "P-002", "priority": "Urgent", "status": "Waiting", "calledAt": None, "recalled": False},
    {"id": 3, "number": "P-003", "priority": "Urgent", "status": "Waiting", "calledAt": None, "recalled": True},
    {"id": 4, "number": "P-004", "priority": "Normal", "status": "Waiting", "calledAt": None, "recalled": False},
    {"id": 5, "number": "P-005", "priority": "Normal", "status": "Waiting", "calledAt": None, "recalled": True},
]

def js_order(filename, fn_name):
    """Extract and really execute the ordering function with Node."""
    src = (ROOT / filename).read_text()
    start = src.index(f"function {fn_name}")
    depth, end = 0, start
    for i in range(src.index("{", start), len(src)):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        if depth == 0:
            end = i + 1; break
    const = "const MAX_URGENT_IN_ROW = 2;\n" if "MAX_URGENT_IN_ROW" in src[start:end] else ""
    script = (const + src[start:end] +
              f"\nconsole.log(JSON.stringify({fn_name}({json.dumps(FIXTURE)}, 'P').map(t => t.number)));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip())


class ConsistentOrdering(unittest.TestCase):
    def test_student_staff_board_server_agree(self):
        server = [t["number"] for t in database.order_waiting([dict(t) for t in FIXTURE])]
        staff = js_order("static/js/staff.js", "orderQueue")
        board = js_order("static/js/home.js", "orderWaitingTokens")
        student = js_order("static/js/my-token.js", "orderQueue")
        self.assertEqual(server, staff)
        self.assertEqual(server, board)
        self.assertEqual(server, student)
        # Recalled first (fairness order within), then 2U->1N fairness
        self.assertEqual(server[:2], ["P-003", "P-005"])


if __name__ == "__main__":
    unittest.main()
