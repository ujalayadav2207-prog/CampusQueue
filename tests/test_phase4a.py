import sys, types, unittest
# Stub DB/web deps so pure logic tests run without a database.
for name in ["psycopg", "psycopg.rows", "psycopg.errors", "psycopg_pool", "werkzeug", "werkzeug.security"]:
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["psycopg.rows"].dict_row = object
sys.modules["psycopg.errors"].UniqueViolation = type("UniqueViolation", (Exception,), {})
sys.modules["psycopg_pool"].ConnectionPool = object
sys.modules["werkzeug.security"].generate_password_hash = lambda x: x
sys.modules["werkzeug.security"].check_password_hash = lambda a, b: a == b
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import calculate_print_price, can_recall, order_waiting, MAX_RECALLS

def tok(i, pri="Normal", status="Waiting", called=None, recalled=False):
    return {"id": i, "number": f"P-{i:03d}", "priority": pri, "status": status,
            "calledAt": called, "recalled": recalled}

class Pricing(unittest.TestCase):
    def test_bw(self): self.assertEqual(calculate_print_price(10, 2, "Black and White"), 40)
    def test_colour(self): self.assertEqual(calculate_print_price(10, 2, "Colour"), 200)
    def test_reject_types(self):
        for bad in [(True,1,"Colour"),(2.5,1,"Colour"),("5",1,"Colour"),(5,None,"Colour")]:
            with self.assertRaises(ValueError): calculate_print_price(*bad)
    def test_reject_range_colour(self):
        for bad in [(0,1,"Colour"),(501,1,"Colour"),(5,0,"Colour"),(5,101,"Colour"),(5,1,"Color")]:
            with self.assertRaises(ValueError): calculate_print_price(*bad)

class RecallFairness(unittest.TestCase):
    def test_can_recall(self):
        self.assertTrue(can_recall(0)); self.assertTrue(can_recall(2))
        self.assertFalse(can_recall(3)); self.assertFalse(can_recall(True))
        self.assertEqual(MAX_RECALLS, 3)
    def test_fairness_2urgent_1normal(self):
        toks=[tok(1,"Urgent"),tok(2,"Urgent"),tok(3,"Urgent"),tok(4,"Normal")]
        self.assertEqual([t["number"] for t in order_waiting(toks)],
                         ["P-001","P-002","P-004","P-003"])
    def test_recalled_first(self):
        toks=[tok(1,"Urgent"),tok(2,"Normal",recalled=True)]
        self.assertEqual(order_waiting(toks)[0]["number"], "P-002")

if __name__ == "__main__":
    unittest.main()
