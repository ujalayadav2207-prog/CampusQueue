"""API response-field tests.

HONEST SCOPE: Flask and PostgreSQL are not available in this environment
(no flask module, no pg_isready/psql). These tests therefore extract the
real route functions from app.py via AST and execute them with stubbed
jsonify / DB accessors (mocked), verifying the exact JSON fields returned.
They are NOT real PostgreSQL or real Flask test_client tests.
"""
import ast, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "app.py").read_text()

TOKEN = {
    "id": 14, "number": "P-014", "service": "Print Shop", "priority": "Normal",
    "status": "Waiting", "waitMinutes": 15, "calledAt": None, "recalled": True,
    "pages": 10, "copies": 2, "colour": "Colour", "price": 200, "recall_count": 2,
    "student_id": "student:5", "hasFile": False,
}
OLD_TOKEN = {k: v for k, v in TOKEN.items()
             if k not in ("pages", "copies", "colour", "price", "recall_count")}


def load_route(name, namespace):
    tree = ast.parse(SRC)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            node.decorator_list = []
            code = compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec")
            exec(code, namespace)
            return namespace[name]
    raise AssertionError(f"{name} not found")


class FakeLogger:
    def exception(self, *a): pass


def base_ns(**extra):
    ns = {"jsonify": lambda obj: obj,
          "app": type("A", (), {"logger": FakeLogger()})()}
    ns.update(extra)
    return ns


class QueueBoardFields(unittest.TestCase):
    def test_includes_print_and_recall_fields(self):
        fn = load_route("api_queue_board",
                        base_ns(get_active_tokens=lambda: [dict(TOKEN)]))
        tok = fn()["tokens"][0]
        for field in ("id", "number", "service", "priority", "status",
                      "waitMinutes", "calledAt", "recalled",
                      "pages", "copies", "colour", "price", "recall_count"):
            self.assertIn(field, tok)
        self.assertEqual((tok["pages"], tok["copies"], tok["colour"],
                          tok["price"], tok["recall_count"]),
                         (10, 2, "Colour", 200, 2))

    def test_old_token_without_new_columns_is_safe(self):
        fn = load_route("api_queue_board",
                        base_ns(get_active_tokens=lambda: [dict(OLD_TOKEN)]))
        tok = fn()["tokens"][0]
        self.assertIsNone(tok["price"])
        self.assertEqual(tok["recall_count"], 0)


class MyTokenFields(unittest.TestCase):
    def test_returns_print_fields(self):
        fn = load_route("api_my_tokens", base_ns(
            get_student_tokens=lambda sid: [dict(TOKEN)],
            student_key=lambda: "student:5"))
        tok = fn()["tokens"][0]
        for field in ("pages", "copies", "colour", "price"):
            self.assertIn(field, tok)
        self.assertEqual(tok["price"], 200)
        # Underlying query must select all columns incl. new ones
        db_src = (ROOT / "database.py").read_text()
        self.assertIn("SELECT * FROM tokens", db_src)


class StaffFields(unittest.TestCase):
    def test_staff_api_and_dashboard_display(self):
        fn = load_route("api_get_tokens",
                        base_ns(get_active_tokens=lambda: [dict(TOKEN)]))
        tok = fn()["tokens"][0]
        for field in ("pages", "copies", "colour", "price", "recall_count"):
            self.assertIn(field, tok)
        staff_js = (ROOT / "static/js/staff.js").read_text()
        self.assertIn("token.pages", staff_js)
        self.assertIn("token.copies", staff_js)
        self.assertIn("token.colour", staff_js)
        self.assertIn("token.price", staff_js)
        self.assertIn("recall_count", staff_js)


class MigrationCompat(unittest.TestCase):
    def test_additive_migration(self):
        db_src = (ROOT / "database.py").read_text()
        self.assertIn("ADD COLUMN IF NOT EXISTS price INTEGER", db_src)
        self.assertIn("ADD COLUMN IF NOT EXISTS recall_count INTEGER NOT NULL DEFAULT 0", db_src)
        # Phase 4A migration itself drops nothing (pre-existing staff
        # DROP COLUMN IF EXISTS statements are unrelated/older)
        self.assertNotIn("ALTER TABLE tokens DROP", db_src)


if __name__ == "__main__":
    unittest.main()
