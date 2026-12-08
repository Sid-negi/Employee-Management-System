"""
Employee Management System  --  BBAT104 TQM Project
Quality Goal Q01: IMPROVE RELIABILITY

The 5 Q01 features implemented (see README.md for where each one lives):
  1. Auto Backup     -> auto_backup()          snapshots after every change + daily
  2. Audit Log       -> log()                  every action is recorded
  3. Input Validation-> validate_employee()    Poka-Yoke checks before saving
  4. Error Recovery  -> soft delete, restore from backup, global error handler
  5. User Roles      -> login_required / role_required  (admin, hr, viewer)
"""
import os
import re
import json
import sqlite3
import secrets
from datetime import datetime, date
from functools import wraps

from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")

# Vercel's filesystem is read-only except /tmp (data there is temporary).
DB_PATH = os.environ.get("DB_PATH") or (
    "/tmp/ems.db" if os.environ.get("VERCEL")
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "ems.db"))

DEPARTMENTS = ["HR", "Finance", "Engineering", "Sales", "Marketing", "Operations", "Support"]
ROLES = ["admin", "hr", "viewer"]
WRITE_ROLES = ("admin", "hr")
MAX_BACKUPS = 10
BACKUP_TABLES = ("employees", "payroll", "performance")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','hr','viewer')));
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  emp_code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  phone TEXT NOT NULL,
  department TEXT NOT NULL,
  designation TEXT NOT NULL,
  salary REAL NOT NULL CHECK(salary > 0),
  join_date TEXT NOT NULL,
  is_deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS payroll(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL,
  month TEXT NOT NULL,
  basic REAL, hra REAL, gross REAL, pf REAL, tax REAL, net REAL,
  generated_on TEXT,
  UNIQUE(employee_id, month));
CREATE TABLE IF NOT EXISTS performance(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL,
  review_date TEXT NOT NULL,
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
  comments TEXT,
  reviewer TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, username TEXT, action TEXT NOT NULL, details TEXT);
CREATE TABLE IF NOT EXISTS backups(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, label TEXT, data TEXT NOT NULL);
"""

# ----------------------------------------------------------------- database
def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    if not db.execute("SELECT 1 FROM users").fetchone():
        for u, p, r in [("admin", "admin123", "admin"),
                        ("hr", "hr12345", "hr"),
                        ("viewer", "viewer123", "viewer")]:
            db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                       (u, generate_password_hash(p), r))
    if not db.execute("SELECT 1 FROM employees").fetchone():
        demo = [("Aarav Sharma", "aarav@example.com", "9876543210", "Engineering", "Software Engineer", 60000, "2023-06-01"),
                ("Priya Singh", "priya@example.com", "9876501234", "HR", "HR Executive", 40000, "2022-02-15"),
                ("Rohan Verma", "rohan@example.com", "9123456780", "Finance", "Accountant", 35000, "2021-09-10")]
        for i, (n, e, p, d, des, s, j) in enumerate(demo, 1):
            db.execute("INSERT INTO employees(emp_code,name,email,phone,department,designation,salary,join_date)"
                       " VALUES(?,?,?,?,?,?,?,?)", ("EMP%04d" % i, n, e, p, d, des, s, j))
    db.commit()
    db.close()


# ------------------------------------------------- Feature 2: AUDIT LOG
def log(action, details=""):
    """Record who did what and when. Committed together with the change."""
    get_db().execute("INSERT INTO audit_log(ts,username,action,details) VALUES(?,?,?,?)",
                     (now(), session.get("username", "anonymous"), action, details))


# ------------------------------------------------ Feature 1: AUTO BACKUP
def snapshot(db):
    return {t: [dict(r) for r in db.execute("SELECT * FROM %s" % t)] for t in BACKUP_TABLES}


def auto_backup(label):
    """Store a JSON snapshot in the DB and keep only the newest MAX_BACKUPS."""
    db = get_db()
    db.execute("INSERT INTO backups(ts,label,data) VALUES(?,?,?)",
               (now(), label, json.dumps(snapshot(db))))
    db.execute("DELETE FROM backups WHERE id NOT IN "
               "(SELECT id FROM backups ORDER BY id DESC LIMIT ?)", (MAX_BACKUPS,))


def restore_snapshot(data):
    """Replace working data with a snapshot; all-or-nothing (Error Recovery)."""
    db = get_db()
    try:
        for t in ("payroll", "performance", "employees"):
            db.execute("DELETE FROM %s" % t)
        for t in ("employees", "payroll", "performance"):
            for row in data[t]:
                cols = ",".join(row.keys())
                marks = ",".join("?" * len(row))
                db.execute("INSERT INTO %s(%s) VALUES(%s)" % (t, cols, marks), list(row.values()))
    except Exception:
        db.rollback()
        raise


# ----------------------------------------------- Feature 5: USER ROLES + CSRF
def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return f(*a, **kw)
    return wrapper


def role_required(*roles):
    def deco(f):
        @wraps(f)
        @login_required
        def wrapper(*a, **kw):
            if session.get("role") not in roles:
                log("ACCESS_DENIED", "%s tried %s" % (session.get("username"), request.path))
                get_db().commit()
                abort(403)
            return f(*a, **kw)
        return wrapper
    return deco


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@app.before_request
def csrf_protect():
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("csrf_token", ""), session.get("csrf", "x")):
            abort(400)


@app.context_processor
def inject():
    role = session.get("role")
    return dict(csrf_token=csrf_token, role=role, user=session.get("username"),
                can_write=role in WRITE_ROLES, now_date=date.today().isoformat(), departments=DEPARTMENTS, roles=ROLES)


# --------------------------------------------- Feature 3: INPUT VALIDATION
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,59}$")


def validate_employee(form, emp_id=None):
    """Return (clean_data, errors). Nothing is saved unless errors == []."""
    f = {k: (form.get(k) or "").strip() for k in
         ("name", "email", "phone", "department", "designation", "salary", "join_date")}
    errors = []
    if not NAME_RE.match(f["name"]):
        errors.append("Name must be 2-60 letters (spaces . ' - allowed).")
    f["email"] = f["email"].lower()
    if not EMAIL_RE.match(f["email"]):
        errors.append("Enter a valid email address.")
    else:
        dup = get_db().execute("SELECT id FROM employees WHERE email=? AND id IS NOT ?",
                               (f["email"], emp_id)).fetchone()
        if dup:
            errors.append("This email is already registered to another employee.")
    if not re.fullmatch(r"\d{10}", f["phone"]):
        errors.append("Phone must be exactly 10 digits.")
    if f["department"] not in DEPARTMENTS:
        errors.append("Choose a department from the list.")
    if not 2 <= len(f["designation"]) <= 50:
        errors.append("Designation must be 2-50 characters.")
    try:
        f["salary"] = float(f["salary"])
        if not 1000 <= f["salary"] <= 1000000:
            errors.append("Monthly salary must be between 1,000 and 1,000,000.")
    except ValueError:
        errors.append("Salary must be a number.")
    try:
        jd = datetime.strptime(f["join_date"], "%Y-%m-%d").date()
        if jd > date.today():
            errors.append("Joining date cannot be in the future.")
    except ValueError:
        errors.append("Joining date must be a valid date.")
    return f, errors


# --------------------------------------------------------------- auth routes
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        row = get_db().execute("SELECT * FROM users WHERE username=?", (u,)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            session.clear()
            session.update(user_id=row["id"], username=row["username"], role=row["role"])
            log("LOGIN", "role=%s" % row["role"])
            get_db().commit()
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
        log("LOGIN_FAILED", "username=%s" % u[:30])
        get_db().commit()
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    log("LOGOUT")
    get_db().commit()
    session.clear()
    return redirect(url_for("login"))


# ----------------------------------------------------------------- dashboard
@app.route("/")
@login_required
def dashboard():
    db = get_db()
    last = db.execute("SELECT ts FROM backups ORDER BY id DESC LIMIT 1").fetchone()
    # Auto backup: if nothing was backed up in the last 24h, take one now.
    if not last or (datetime.now() - datetime.strptime(last["ts"], "%Y-%m-%d %H:%M:%S")).days >= 1:
        auto_backup("daily-auto")
        db.commit()
        last = db.execute("SELECT ts FROM backups ORDER BY id DESC LIMIT 1").fetchone()
    month = date.today().strftime("%Y-%m")
    stats = dict(
        employees=db.execute("SELECT COUNT(*) FROM employees WHERE is_deleted=0").fetchone()[0],
        depts=db.execute("SELECT COUNT(DISTINCT department) FROM employees WHERE is_deleted=0").fetchone()[0],
        payroll=db.execute("SELECT COALESCE(SUM(net),0) FROM payroll WHERE month=?", (month,)).fetchone()[0],
        rating=db.execute("SELECT AVG(rating) FROM performance").fetchone()[0],
        backup=last["ts"] if last else "never", month=month)
    recent = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 8").fetchall() \
        if session["role"] == "admin" else []
    return render_template("dashboard.html", s=stats, recent=recent)


# ----------------------------------------------------------------- employees
@app.route("/employees")
@login_required
def employees():
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "")
    sql, args = "SELECT * FROM employees WHERE is_deleted=0", []
    if q:
        sql += " AND (name LIKE ? OR email LIKE ? OR emp_code LIKE ?)"
        args += ["%" + q + "%"] * 3
    if dept:
        sql += " AND department=?"
        args.append(dept)
    rows = get_db().execute(sql + " ORDER BY id DESC", args).fetchall()
    return render_template("employees.html", rows=rows, q=q, dept=dept)


@app.route("/employees/add", methods=["GET", "POST"])
@role_required(*WRITE_ROLES)
def add_employee():
    if request.method == "POST":
        data, errors = validate_employee(request.form)
        if not errors:
            db = get_db()
            nxt = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM employees").fetchone()[0]
            code = "EMP%04d" % nxt
            db.execute("INSERT INTO employees(emp_code,name,email,phone,department,designation,salary,join_date)"
                       " VALUES(?,?,?,?,?,?,?,?)",
                       (code, data["name"], data["email"], data["phone"], data["department"],
                        data["designation"], data["salary"], data["join_date"]))
            log("EMPLOYEE_ADD", "%s %s" % (code, data["name"]))
            auto_backup("after-add")
            db.commit()
            flash("Employee %s added." % code, "ok")
            return redirect(url_for("employees"))
        for e in errors:
            flash(e, "error")
        return render_template("employee_form.html", emp=data, title="Add Employee")
    return render_template("employee_form.html", emp={}, title="Add Employee")


@app.route("/employees/<int:eid>/edit", methods=["GET", "POST"])
@role_required(*WRITE_ROLES)
def edit_employee(eid):
    db = get_db()
    emp = db.execute("SELECT * FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone()
    if not emp:
        abort(404)
    if request.method == "POST":
        data, errors = validate_employee(request.form, eid)
        if not errors:
            db.execute("UPDATE employees SET name=?,email=?,phone=?,department=?,designation=?,salary=?,join_date=?"
                       " WHERE id=?", (data["name"], data["email"], data["phone"], data["department"],
                                       data["designation"], data["salary"], data["join_date"], eid))
            log("EMPLOYEE_EDIT", "%s %s" % (emp["emp_code"], data["name"]))
            auto_backup("after-edit")
            db.commit()
            flash("Employee updated.", "ok")
            return redirect(url_for("employees"))
        for e in errors:
            flash(e, "error")
        return render_template("employee_form.html", emp=data, title="Edit Employee")
    return render_template("employee_form.html", emp=dict(emp), title="Edit Employee")


@app.route("/employees/<int:eid>/delete", methods=["POST"])
@role_required(*WRITE_ROLES)
def delete_employee(eid):
    """Soft delete: the record goes to the Recycle Bin and can be restored."""
    db = get_db()
    emp = db.execute("SELECT * FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone()
    if not emp:
        abort(404)
    db.execute("UPDATE employees SET is_deleted=1 WHERE id=?", (eid,))
    log("EMPLOYEE_DELETE", "%s %s (moved to recycle bin)" % (emp["emp_code"], emp["name"]))
    auto_backup("after-delete")
    db.commit()
    flash("%s moved to Recycle Bin (can be restored)." % emp["name"], "ok")
    return redirect(url_for("employees"))


@app.route("/recycle-bin")
@role_required(*WRITE_ROLES)
def recycle_bin():
    rows = get_db().execute("SELECT * FROM employees WHERE is_deleted=1 ORDER BY id DESC").fetchall()
    return render_template("recycle.html", rows=rows)


@app.route("/employees/<int:eid>/restore", methods=["POST"])
@role_required(*WRITE_ROLES)
def restore_employee(eid):
    db = get_db()
    emp = db.execute("SELECT * FROM employees WHERE id=? AND is_deleted=1", (eid,)).fetchone()
    if not emp:
        abort(404)
    db.execute("UPDATE employees SET is_deleted=0 WHERE id=?", (eid,))
    log("EMPLOYEE_RESTORE", "%s %s" % (emp["emp_code"], emp["name"]))
    db.commit()
    flash("%s restored." % emp["name"], "ok")
    return redirect(url_for("employees"))


# ------------------------------------------------------------------- payroll
def compute_pay(basic):
    hra = round(basic * 0.20, 2)
    gross = round(basic + hra, 2)
    pf = round(basic * 0.12, 2)
    tax = round(gross * (0.10 if gross > 50000 else 0.05 if gross > 30000 else 0), 2)
    return hra, gross, pf, tax, round(gross - pf - tax, 2)


@app.route("/payroll", methods=["GET", "POST"])
@login_required
def payroll():
    db = get_db()
    month = request.values.get("month") or date.today().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        flash("Month must look like 2026-11.", "error")
        month = date.today().strftime("%Y-%m")
    elif request.method == "POST":
        if session["role"] not in WRITE_ROLES:
            abort(403)
        made = 0
        for e in db.execute("SELECT id, salary FROM employees WHERE is_deleted=0").fetchall():
            hra, gross, pf, tax, net = compute_pay(e["salary"])
            cur = db.execute("INSERT OR IGNORE INTO payroll(employee_id,month,basic,hra,gross,pf,tax,net,generated_on)"
                             " VALUES(?,?,?,?,?,?,?,?,?)", (e["id"], month, e["salary"], hra, gross, pf, tax, net, now()))
            made += cur.rowcount
        log("PAYROLL_GENERATE", "month=%s new_slips=%d" % (month, made))
        auto_backup("after-payroll")
        db.commit()
        flash("Payroll for %s: %d new payslip(s) generated." % (month, made), "ok")
    rows = db.execute("SELECT p.*, e.name, e.emp_code FROM payroll p JOIN employees e ON e.id=p.employee_id"
                      " WHERE p.month=? AND e.is_deleted=0 ORDER BY e.name", (month,)).fetchall()
    return render_template("payroll.html", rows=rows, month=month,
                           total=sum(r["net"] for r in rows))


# --------------------------------------------------------------- performance
@app.route("/performance", methods=["GET", "POST"])
@login_required
def performance():
    db = get_db()
    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    if request.method == "POST":
        if session["role"] not in WRITE_ROLES:
            abort(403)
        errors = []
        eid = request.form.get("employee_id", "")
        if not db.execute("SELECT 1 FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone():
            errors.append("Select a valid employee.")
        rating = request.form.get("rating", "")
        if rating not in ("1", "2", "3", "4", "5"):
            errors.append("Rating must be 1 to 5.")
        rdate = request.form.get("review_date", "")
        try:
            if datetime.strptime(rdate, "%Y-%m-%d").date() > date.today():
                errors.append("Review date cannot be in the future.")
        except ValueError:
            errors.append("Enter a valid review date.")
        comments = request.form.get("comments", "").strip()[:300]
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            db.execute("INSERT INTO performance(employee_id,review_date,rating,comments,reviewer) VALUES(?,?,?,?,?)",
                       (eid, rdate, int(rating), comments, session["username"]))
            log("PERFORMANCE_ADD", "employee_id=%s rating=%s" % (eid, rating))
            auto_backup("after-performance")
            db.commit()
            flash("Performance log saved.", "ok")
            return redirect(url_for("performance"))
    rows = db.execute("SELECT p.*, e.name, e.emp_code FROM performance p JOIN employees e ON e.id=p.employee_id"
                      " WHERE e.is_deleted=0 ORDER BY p.review_date DESC, p.id DESC").fetchall()
    return render_template("performance.html", rows=rows, emps=emps, today=date.today().isoformat())


# ------------------------------------------------- admin: audit/backup/users
@app.route("/audit")
@role_required("admin")
def audit():
    rows = get_db().execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 300").fetchall()
    return render_template("audit.html", rows=rows)


@app.route("/backups", methods=["GET", "POST"])
@role_required("admin")
def backups():
    db = get_db()
    if request.method == "POST":
        auto_backup("manual")
        log("BACKUP_CREATE", "manual")
        db.commit()
        flash("Backup created.", "ok")
        return redirect(url_for("backups"))
    rows = db.execute("SELECT id, ts, label, LENGTH(data) AS size FROM backups ORDER BY id DESC").fetchall()
    return render_template("backups.html", rows=rows)


@app.route("/backups/<int:bid>/restore", methods=["POST"])
@role_required("admin")
def restore_backup(bid):
    db = get_db()
    b = db.execute("SELECT * FROM backups WHERE id=?", (bid,)).fetchone()
    if not b:
        abort(404)
    auto_backup("before-restore")          # safety net: undo the restore if needed
    restore_snapshot(json.loads(b["data"]))
    log("BACKUP_RESTORE", "restored backup #%d (%s)" % (bid, b["ts"]))
    db.commit()
    flash("Data restored from backup #%d. A 'before-restore' backup was saved first." % bid, "ok")
    return redirect(url_for("backups"))


@app.route("/users", methods=["GET", "POST"])
@role_required("admin")
def users():
    db = get_db()
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        p = request.form.get("password", "")
        r = request.form.get("role", "")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", u):
            flash("Username: 3-20 letters, digits or underscore.", "error")
        elif len(p) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif r not in ROLES:
            flash("Choose a valid role.", "error")
        elif db.execute("SELECT 1 FROM users WHERE username=?", (u,)).fetchone():
            flash("Username already exists.", "error")
        else:
            db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                       (u, generate_password_hash(p), r))
            log("USER_ADD", "%s (%s)" % (u, r))
            db.commit()
            flash("User %s created." % u, "ok")
        return redirect(url_for("users"))
    return render_template("users.html", rows=db.execute("SELECT id, username, role FROM users").fetchall())


# -------------------------------- Feature 4: ERROR RECOVERY (friendly errors)
def error_page(code, title, msg):
    return render_template("error.html", code=code, title=title, msg=msg), code


@app.errorhandler(400)
def e400(_e): return error_page(400, "Bad request", "The form expired or was invalid. Go back and try again.")


@app.errorhandler(403)
def e403(_e): return error_page(403, "Not allowed", "Your role does not have permission for this action.")


@app.errorhandler(404)
def e404(_e): return error_page(404, "Not found", "That page or record does not exist.")


@app.errorhandler(Exception)
def e500(exc):
    if hasattr(exc, "code") and isinstance(getattr(exc, "code"), int) and exc.code < 500:
        return exc
    try:
        db = get_db()
        db.rollback()                       # undo any half-finished change
        log("SYSTEM_ERROR", "%s: %s" % (type(exc).__name__, str(exc)[:200]))
        db.commit()
    except Exception:
        pass
    return error_page(500, "Something went wrong",
                      "Your data is safe - the failed action was rolled back and logged. "
                      "Please retry, or ask an admin to restore a backup.")


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
