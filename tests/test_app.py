"""Module tests for the Q01 reliability features. Run:  python -m unittest discover tests"""
import os, sys, tempfile, unittest, sqlite3
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
import app as ems  # noqa: E402


def client(user="admin", pw="admin123"):
    c = ems.app.test_client()
    c.get("/login")
    with c.session_transaction() as s:
        s["csrf"] = "t"
    c.post("/login", data={"username": user, "password": pw, "csrf_token": "t"})
    with c.session_transaction() as s:   # login clears the session, so re-set the test token
        s["csrf"] = "t"
    return c


GOOD = dict(name="Test User", email="t@example.com", phone="9999999999", department="HR",
            designation="Clerk", salary="25000", join_date="2024-01-01", csrf_token="t")


def q(sql):
    return sqlite3.connect(ems.DB_PATH).execute(sql).fetchone()[0]


class Q01Tests(unittest.TestCase):
    def test_1_validation_blocks_bad_input(self):
        r = client().post("/employees/add", data={**GOOD, "phone": "123", "email": "bad"})
        self.assertIn(b"10 digits", r.data)
        self.assertIn(b"valid email", r.data)

    def test_2_duplicate_email_rejected(self):
        c = client()
        c.post("/employees/add", data=GOOD)
        self.assertIn(b"already registered", c.post("/employees/add", data=GOOD).data)

    def test_3_viewer_cannot_write(self):
        v = client("viewer", "viewer123")
        self.assertEqual(v.get("/employees/add").status_code, 403)
        self.assertEqual(v.get("/audit").status_code, 403)

    def test_4_soft_delete_and_restore(self):
        c = client()
        c.post("/employees/add", data={**GOOD, "email": "del@example.com"})
        eid = q("SELECT id FROM employees WHERE email='del@example.com'")
        c.post("/employees/%d/delete" % eid, data={"csrf_token": "t"})
        self.assertNotIn(b"del@example.com", c.get("/employees").data)
        c.post("/employees/%d/restore" % eid, data={"csrf_token": "t"})
        self.assertIn(b"del@example.com", c.get("/employees").data)

    def test_5_audit_backup_restore(self):
        c = client()
        c.post("/employees/add", data={**GOOD, "email": "aud@example.com"})
        self.assertIn(b"EMPLOYEE_ADD", c.get("/audit").data)
        self.assertGreater(q("SELECT COUNT(*) FROM backups"), 0)
        bid = q("SELECT MIN(id) FROM backups")
        self.assertEqual(c.post("/backups/%d/restore" % bid, data={"csrf_token": "t"}).status_code, 302)

    def test_6_payroll_idempotent(self):
        c = client()
        c.post("/payroll", data={"month": "2026-11", "csrf_token": "t"})
        r = c.post("/payroll", data={"month": "2026-11", "csrf_token": "t"}, follow_redirects=True)
        self.assertIn(b"0 new payslip", r.data)

    def test_7_csrf_enforced(self):
        self.assertEqual(client().post("/employees/add", data={**GOOD, "csrf_token": "wrong"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
