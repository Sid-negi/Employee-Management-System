"""
Employee Management System  --  BBAT104 TQM Project (Enterprise HRMS Edition)
Quality Goal Q01: IMPROVE RELIABILITY + Open-Source HRMS Modules (OrangeHRM, Horilla, Odoo HR)

The 5 Q01 features preserved & extended:
  1. Auto Backup     -> auto_backup()          snapshots across all HR tables after every change + daily
  2. Audit Log       -> log()                  every action is recorded
  3. Input Validation-> validate_*()           Poka-Yoke checks before saving
  4. Error Recovery  -> soft delete, restore from backup, global error handler
  5. User Roles      -> login_required / role_required (admin, hr, manager, employee, viewer) + CSRF
"""
import os
import re
import json
import sqlite3
import secrets
from datetime import datetime, date, timedelta
from functools import wraps

from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")

DB_PATH = os.environ.get("DB_PATH") or (
    "/tmp/ems.db" if os.environ.get("VERCEL")
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "ems.db"))

DEPARTMENTS = ["HR", "Finance", "Engineering", "Sales", "Marketing", "Operations", "Support"]
LOCATIONS = ["HQ - Main Campus", "R&D Center", "Regional Sales Office", "Remote"]
EMPLOYMENT_STATUSES = ["Full-Time Permanent", "Full-Time Probation", "Full-Time Contract", "Part-Time", "Internship", "Freelance"]
LEAVE_TYPES = ["Annual Leave", "Sick Leave", "Casual Leave", "Maternity/Paternity Leave", "Unpaid Leave"]
CLAIM_CATEGORIES = ["Travel Allowance", "Medical Reimbursement", "Accommodation", "Equipment & Supplies", "Client Entertainment"]
RECRUITMENT_STAGES = ["Initial", "Applied", "Test", "Interview", "Shortlisted", "Hired", "Rejected"]
ASSET_CATEGORIES = ["Laptop / Workstation", "Mobile / Tablet", "Company Vehicle", "Access Badge / Keys", "Software License"]

ROLES = ["admin", "hr", "manager", "employee", "viewer"]
WRITE_ROLES = ("admin", "hr")
APPROVER_ROLES = ("admin", "hr", "manager")
MAX_BACKUPS = 10
BACKUP_TABLES = (
    "employees", "payroll", "performance", "attendance",
    "leave_requests", "claims", "job_openings", "candidates",
    "onboarding_tasks", "assets", "announcements", "helpdesk_tickets"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','hr','manager','employee','viewer')),
  employee_id INTEGER);

CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  emp_code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  phone TEXT NOT NULL,
  department TEXT NOT NULL,
  designation TEXT NOT NULL,
  location TEXT NOT NULL DEFAULT 'HQ - Main Campus',
  employment_status TEXT NOT NULL DEFAULT 'Full-Time Permanent',
  skills TEXT DEFAULT '',
  education TEXT DEFAULT '',
  emergency_contact TEXT DEFAULT '',
  salary REAL NOT NULL CHECK(salary > 0),
  join_date TEXT NOT NULL,
  leave_balance REAL NOT NULL DEFAULT 20.0,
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
  okr_goal TEXT DEFAULT '',
  okr_progress INTEGER NOT NULL DEFAULT 0 CHECK(okr_progress BETWEEN 0 AND 100),
  comments TEXT,
  reviewer TEXT);

CREATE TABLE IF NOT EXISTS attendance(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL,
  work_date TEXT NOT NULL,
  punch_in TEXT NOT NULL,
  punch_out TEXT,
  work_mode TEXT NOT NULL DEFAULT 'Office',
  hours_worked REAL DEFAULT 0.0,
  status TEXT NOT NULL DEFAULT 'Present');

CREATE TABLE IF NOT EXISTS leave_requests(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL,
  leave_type TEXT NOT NULL,
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  days REAL NOT NULL CHECK(days > 0),
  reason TEXT,
  status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected','Cancelled')),
  reviewed_by TEXT,
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS claims(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ref_code TEXT UNIQUE NOT NULL,
  employee_id INTEGER NOT NULL,
  category TEXT NOT NULL,
  claim_date TEXT NOT NULL,
  amount REAL NOT NULL CHECK(amount > 0),
  description TEXT,
  status TEXT NOT NULL DEFAULT 'Submitted' CHECK(status IN ('Submitted','Approved','Rejected','Paid')),
  reviewed_by TEXT);

CREATE TABLE IF NOT EXISTS job_openings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  department TEXT NOT NULL,
  location TEXT NOT NULL,
  vacancies INTEGER NOT NULL DEFAULT 1,
  hiring_manager TEXT,
  status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','Closed')),
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS candidates(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  phone TEXT NOT NULL,
  stage TEXT NOT NULL DEFAULT 'Applied',
  rating INTEGER NOT NULL DEFAULT 3 CHECK(rating BETWEEN 1 AND 5),
  notes TEXT,
  applied_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS onboarding_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL,
  phase TEXT NOT NULL DEFAULT 'Onboarding' CHECK(phase IN ('Onboarding','Offboarding')),
  task_title TEXT NOT NULL,
  due_date TEXT,
  is_done INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS assets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asset_tag TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  employee_id INTEGER,
  status TEXT NOT NULL DEFAULT 'Available' CHECK(status IN ('Available','Assigned','Maintenance')),
  assigned_date TEXT);

CREATE TABLE IF NOT EXISTS announcements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  author TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  likes INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS helpdesk_tickets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_code TEXT UNIQUE NOT NULL,
  employee_id INTEGER NOT NULL,
  subject TEXT NOT NULL,
  category TEXT NOT NULL,
  priority TEXT NOT NULL DEFAULT 'Medium',
  status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','In Progress','Resolved')),
  resolution TEXT DEFAULT '',
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, username TEXT, action TEXT NOT NULL, details TEXT);

CREATE TABLE IF NOT EXISTS backups(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, label TEXT, data TEXT NOT NULL);
"""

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

    if not db.execute("SELECT 1 FROM employees").fetchone():
        demo_emps = [
            ("Aarav Sharma", "aarav@example.com", "9876543210", "Engineering", "Software Engineer", "R&D Center", "Full-Time Permanent", "Python, Flask, SQL, React", "B.Tech Computer Science", "Meera Sharma (9876543211)", 60000, "2023-06-01", 18.0),
            ("Priya Singh", "priya@example.com", "9876501234", "HR", "HR Executive", "HQ - Main Campus", "Full-Time Permanent", "Talent Acquisition, Payroll, Labor Law", "MBA Human Resources", "Rajesh Singh (9876501235)", 40000, "2022-02-15", 15.0),
            ("Rohan Verma", "rohan@example.com", "9123456780", "Finance", "Accountant", "HQ - Main Campus", "Full-Time Permanent", "Taxation, Auditing, Excel", "M.Com Finance", "Anita Verma (9123456781)", 35000, "2021-09-10", 20.0),
            ("Ananya Nair", "ananya@example.com", "9988776655", "Engineering", "Engineering Manager", "R&D Center", "Full-Time Permanent", "System Architecture, Agile, Leadership", "M.Tech Software Systems", "Vikram Nair (9988776656)", 85000, "2020-04-12", 14.0),
        ]
        for i, (n, e, p, d, des, loc, st, sk, edu, ec, s, j, lb) in enumerate(demo_emps, 1):
            db.execute(
                "INSERT INTO employees(emp_code,name,email,phone,department,designation,location,employment_status,skills,education,emergency_contact,salary,join_date,leave_balance)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("EMP%04d" % i, n, e, p, d, des, loc, st, sk, edu, ec, s, j, lb)
            )

    if not db.execute("SELECT 1 FROM users").fetchone():
        demo_users = [
            ("admin", "admin123", "admin", 2),
            ("hr", "hr12345", "hr", 2),
            ("manager", "manager123", "manager", 4),
            ("employee", "employee123", "employee", 1),
            ("viewer", "viewer123", "viewer", None),
        ]
        for u, p, r, eid in demo_users:
            db.execute("INSERT INTO users(username,password_hash,role,employee_id) VALUES(?,?,?,?)",
                       (u, generate_password_hash(p), r, eid))

    today_str = date.today().isoformat()
    if not db.execute("SELECT 1 FROM attendance").fetchone():
        db.execute("INSERT INTO attendance(employee_id,work_date,punch_in,punch_out,work_mode,hours_worked,status) VALUES(?,?,?,?,?,?,?)",
                   (1, today_str, "09:02:00", None, "Office", 0.0, "Punched In"))
        db.execute("INSERT INTO attendance(employee_id,work_date,punch_in,punch_out,work_mode,hours_worked,status) VALUES(?,?,?,?,?,?,?)",
                   (2, today_str, "08:55:00", "17:30:00", "Office", 8.58, "Present"))
        db.execute("INSERT INTO attendance(employee_id,work_date,punch_in,punch_out,work_mode,hours_worked,status) VALUES(?,?,?,?,?,?,?)",
                   (4, today_str, "09:15:00", None, "Work From Home", 0.0, "Punched In"))

    if not db.execute("SELECT 1 FROM leave_requests").fetchone():
        db.execute("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,days,reason,status,reviewed_by,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (3, "Annual Leave", today_str, today_str, 1.0, "Family personal work", "Approved", "admin", now()))
        nxt_day = (date.today() + timedelta(days=3)).isoformat()
        db.execute("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,days,reason,status,reviewed_by,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (1, "Casual Leave", nxt_day, nxt_day, 1.0, "Personal appointment", "Pending", None, now()))

    if not db.execute("SELECT 1 FROM claims").fetchone():
        db.execute("INSERT INTO claims(ref_code,employee_id,category,claim_date,amount,description,status,reviewed_by) VALUES(?,?,?,?,?,?,?,?)",
                   ("CLM-2026-001", 1, "Travel Allowance", today_str, 2450.00, "Client site visit cab & transit", "Submitted", None))
        db.execute("INSERT INTO claims(ref_code,employee_id,category,claim_date,amount,description,status,reviewed_by) VALUES(?,?,?,?,?,?,?,?)",
                   ("CLM-2026-002", 4, "Equipment & Supplies", today_str, 4800.00, "Ergonomic mechanical keyboard & monitor stand", "Approved", "admin"))

    if not db.execute("SELECT 1 FROM job_openings").fetchone():
        db.execute("INSERT INTO job_openings(title,department,location,vacancies,hiring_manager,status,created_at) VALUES(?,?,?,?,?,?,?)",
                   ("Full-Stack Python Developer", "Engineering", "R&D Center", 2, "Ananya Nair", "Open", now()))
        db.execute("INSERT INTO job_openings(title,department,location,vacancies,hiring_manager,status,created_at) VALUES(?,?,?,?,?,?,?)",
                   ("Financial Analyst", "Finance", "HQ - Main Campus", 1, "Rohan Verma", "Open", now()))
        db.execute("INSERT INTO candidates(job_id,name,email,phone,stage,rating,notes,applied_at) VALUES(?,?,?,?,?,?,?,?)",
                   (1, "Mia Walker", "mia.walker@example.com", "9811223344", "Interview", 5, "Strong Flask & SQL background", now()))
        db.execute("INSERT INTO candidates(job_id,name,email,phone,stage,rating,notes,applied_at) VALUES(?,?,?,?,?,?,?,?)",
                   (1, "Daniel Silva", "daniel.silva@example.com", "9822334455", "Shortlisted", 4, "5 yrs backend experience", now()))
        db.execute("INSERT INTO candidates(job_id,name,email,phone,stage,rating,notes,applied_at) VALUES(?,?,?,?,?,?,?,?)",
                   (2, "Kavita Joshi", "kavita.j@example.com", "9833445566", "Applied", 4, "CFA Level 2 candidate", now()))

    if not db.execute("SELECT 1 FROM onboarding_tasks").fetchone():
        db.execute("INSERT INTO onboarding_tasks(employee_id,phase,task_title,due_date,is_done) VALUES(?,?,?,?,?)",
                   (1, "Onboarding", "Sign NDA & Employee Handbook", "2023-06-02", 1))
        db.execute("INSERT INTO onboarding_tasks(employee_id,phase,task_title,due_date,is_done) VALUES(?,?,?,?,?)",
                   (1, "Onboarding", "IT Laptop & Git Repository Provisioning", "2023-06-03", 1))
        db.execute("INSERT INTO onboarding_tasks(employee_id,phase,task_title,due_date,is_done) VALUES(?,?,?,?,?)",
                   (3, "Offboarding", "Knowledge Transfer & Finance Handover", (date.today() + timedelta(days=7)).isoformat(), 0))

    if not db.execute("SELECT 1 FROM assets").fetchone():
        db.execute("INSERT INTO assets(asset_tag,name,category,employee_id,status,assigned_date) VALUES(?,?,?,?,?,?)",
                   ("AST-1001", "MacBook Pro 14 M3", "Laptop / Workstation", 1, "Assigned", "2023-06-02"))
        db.execute("INSERT INTO assets(asset_tag,name,category,employee_id,status,assigned_date) VALUES(?,?,?,?,?,?)",
                   ("AST-1002", "ThinkPad X1 Carbon", "Laptop / Workstation", 2, "Assigned", "2022-02-16"))
        db.execute("INSERT INTO assets(asset_tag,name,category,employee_id,status,assigned_date) VALUES(?,?,?,?,?,?)",
                   ("AST-1003", "Dell UltraSharp 27 4K", "Laptop / Workstation", None, "Available", None))

    if not db.execute("SELECT 1 FROM announcements").fetchone():
        db.execute("INSERT INTO announcements(author,title,body,likes,created_at) VALUES(?,?,?,?,?)",
                   ("Priya Singh", "Welcome to Q4 Townhall & Wellness Week!", "Join us this Friday at 4:00 PM for quarterly milestones, kudos, and team celebrations.", 6, now()))
        db.execute("INSERT INTO announcements(author,title,body,likes,created_at) VALUES(?,?,?,?,?)",
                   ("Ananya Nair", "New Hybrid Work Policy Live", "Employees can now log Office or Work From Home status directly in Time & Attendance.", 4, now()))

    if not db.execute("SELECT 1 FROM helpdesk_tickets").fetchone():
        db.execute("INSERT INTO helpdesk_tickets(ticket_code,employee_id,subject,category,priority,status,resolution,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   ("TKT-001", 1, "VPN Certificate Renewal", "IT Support", "High", "Open", "", now()))

    db.commit()
    db.close()

# ------------------------------------------------- Feature 2: AUDIT LOG
def log(action, details=""):
    get_db().execute("INSERT INTO audit_log(ts,username,action,details) VALUES(?,?,?,?)",
                     (now(), session.get("username", "anonymous"), action, details))

# ------------------------------------------------ Feature 1: AUTO BACKUP
def snapshot(db):
    return {t: [dict(r) for r in db.execute("SELECT * FROM %s" % t)] for t in BACKUP_TABLES}

def auto_backup(label):
    db = get_db()
    db.execute("INSERT INTO backups(ts,label,data) VALUES(?,?,?)",
               (now(), label, json.dumps(snapshot(db))))
    db.execute("DELETE FROM backups WHERE id NOT IN "
               "(SELECT id FROM backups ORDER BY id DESC LIMIT ?)", (MAX_BACKUPS,))

def restore_snapshot(data):
    db = get_db()
    try:
        for t in reversed(BACKUP_TABLES):
            if t in data:
                db.execute("DELETE FROM %s" % t)
        for t in BACKUP_TABLES:
            if t in data:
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
    db = get_db()
    pending_leaves = db.execute("SELECT COUNT(*) FROM leave_requests WHERE status='Pending'").fetchone()[0]
    pending_claims = db.execute("SELECT COUNT(*) FROM claims WHERE status='Submitted'").fetchone()[0]
    open_tickets = db.execute("SELECT COUNT(*) FROM helpdesk_tickets WHERE status!='Resolved'").fetchone()[0]
    return dict(
        csrf_token=csrf_token, role=role, user=session.get("username"),
        emp_id=session.get("employee_id"), can_write=role in WRITE_ROLES,
        can_approve=role in APPROVER_ROLES, now_date=date.today().isoformat(),
        departments=DEPARTMENTS, locations=LOCATIONS,
        employment_statuses=EMPLOYMENT_STATUSES, leave_types=LEAVE_TYPES,
        claim_categories=CLAIM_CATEGORIES, recruitment_stages=RECRUITMENT_STAGES,
        asset_categories=ASSET_CATEGORIES, roles=ROLES,
        badge_leaves=pending_leaves, badge_claims=pending_claims, badge_tickets=open_tickets
    )

def current_emp_id():
    if session.get("employee_id"):
        return session["employee_id"]
    row = get_db().execute("SELECT id FROM employees WHERE is_deleted=0 ORDER BY id LIMIT 1").fetchone()
    return row["id"] if row else None

# --------------------------------------------- Feature 3: INPUT VALIDATION
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,59}$")

def validate_employee(form, emp_id=None):
    f = {k: (form.get(k) or "").strip() for k in
         ("name", "email", "phone", "department", "designation", "location",
          "employment_status", "skills", "education", "emergency_contact", "salary", "join_date", "leave_balance")}
    if not f["location"]:
        f["location"] = LOCATIONS[0]
    if not f["employment_status"]:
        f["employment_status"] = EMPLOYMENT_STATUSES[0]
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
    if f["location"] not in LOCATIONS:
        errors.append("Choose a valid work location.")
    if f["employment_status"] not in EMPLOYMENT_STATUSES:
        errors.append("Choose a valid employment status.")
    if not 2 <= len(f["designation"]) <= 50:
        errors.append("Designation must be 2-50 characters.")
    try:
        f["salary"] = float(f["salary"])
        if not 1000 <= f["salary"] <= 1000000:
            errors.append("Monthly salary must be between 1,000 and 1,000,000.")
    except ValueError:
        errors.append("Salary must be a number.")
    try:
        f["leave_balance"] = float(f["leave_balance"]) if f["leave_balance"] != "" else 20.0
        if not 0 <= f["leave_balance"] <= 365:
            errors.append("Leave balance must be between 0 and 365 days.")
    except ValueError:
        errors.append("Leave balance must be a valid number.")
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
            session.update(user_id=row["id"], username=row["username"], role=row["role"], employee_id=row["employee_id"])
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
    if not last or (datetime.now() - datetime.strptime(last["ts"], "%Y-%m-%d %H:%M:%S")).days >= 1:
        auto_backup("daily-auto")
        db.commit()
        last = db.execute("SELECT ts FROM backups ORDER BY id DESC LIMIT 1").fetchone()
    month = date.today().strftime("%Y-%m")
    today_str = date.today().isoformat()
    eid = current_emp_id()

    my_punch = db.execute(
        "SELECT * FROM attendance WHERE employee_id=? AND work_date=? ORDER BY id DESC LIMIT 1",
        (eid, today_str)
    ).fetchone() if eid else None

    dept_dist = db.execute(
        "SELECT department, COUNT(*) AS cnt FROM employees WHERE is_deleted=0 GROUP BY department ORDER BY cnt DESC"
    ).fetchall()
    loc_dist = db.execute(
        "SELECT location, COUNT(*) AS cnt FROM employees WHERE is_deleted=0 GROUP BY location ORDER BY cnt DESC"
    ).fetchall()
    on_leave_today = db.execute(
        "SELECT l.*, e.name, e.department FROM leave_requests l JOIN employees e ON e.id=l.employee_id "
        "WHERE l.status='Approved' AND l.start_date<=? AND l.end_date>=? AND e.is_deleted=0",
        (today_str, today_str)
    ).fetchall()
    buzz_latest = db.execute("SELECT * FROM announcements ORDER BY id DESC LIMIT 3").fetchall()

    stats = dict(
        employees=db.execute("SELECT COUNT(*) FROM employees WHERE is_deleted=0").fetchone()[0],
        depts=db.execute("SELECT COUNT(DISTINCT department) FROM employees WHERE is_deleted=0").fetchone()[0],
        payroll=db.execute("SELECT COALESCE(SUM(net),0) FROM payroll WHERE month=?", (month,)).fetchone()[0],
        rating=db.execute("SELECT AVG(rating) FROM performance").fetchone()[0],
        open_jobs=db.execute("SELECT COUNT(*) FROM job_openings WHERE status='Open'").fetchone()[0],
        candidates=db.execute("SELECT COUNT(*) FROM candidates WHERE stage NOT IN ('Hired','Rejected')").fetchone()[0],
        pending_leaves=db.execute("SELECT COUNT(*) FROM leave_requests WHERE status='Pending'").fetchone()[0],
        pending_claims=db.execute("SELECT COUNT(*) FROM claims WHERE status='Submitted'").fetchone()[0],
        present_today=db.execute("SELECT COUNT(DISTINCT employee_id) FROM attendance WHERE work_date=?", (today_str,)).fetchone()[0],
        backup=last["ts"] if last else "never",
        month=month
    )
    recent = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 6").fetchall() \
        if session["role"] == "admin" else []
    return render_template(
        "dashboard.html", s=stats, recent=recent, my_punch=my_punch,
        dept_dist=dept_dist, loc_dist=loc_dist, on_leave_today=on_leave_today,
        buzz_latest=buzz_latest
    )

# ------------------------------------------------------- ESS: MY INFO / PROFILE
@app.route("/my-info", methods=["GET", "POST"])
@login_required
def my_info():
    db = get_db()
    eid = current_emp_id()
    emp = db.execute("SELECT * FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone() if eid else None
    if not emp:
        flash("No employee profile linked to your user account.", "error")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        phone = (request.form.get("phone") or "").strip()
        skills = (request.form.get("skills") or "").strip()[:200]
        education = (request.form.get("education") or "").strip()[:200]
        emergency = (request.form.get("emergency_contact") or "").strip()[:120]
        if not re.fullmatch(r"\d{10}", phone):
            flash("Phone must be exactly 10 digits.", "error")
        else:
            db.execute(
                "UPDATE employees SET phone=?, skills=?, education=?, emergency_contact=? WHERE id=?",
                (phone, skills, education, emergency, emp["id"])
            )
            log("SELF_PROFILE_UPDATE", "%s updated ESS profile" % emp["emp_code"])
            auto_backup("after-ess-update")
            db.commit()
            flash("Your profile details were updated.", "ok")
            return redirect(url_for("my_info"))
    my_assets = db.execute("SELECT * FROM assets WHERE employee_id=?", (emp["id"],)).fetchall()
    my_tasks = db.execute("SELECT * FROM onboarding_tasks WHERE employee_id=? ORDER BY is_done, id", (emp["id"],)).fetchall()
    my_payslips = db.execute("SELECT * FROM payroll WHERE employee_id=? ORDER BY month DESC LIMIT 6", (emp["id"],)).fetchall()
    return render_template("my_info.html", emp=emp, my_assets=my_assets, my_tasks=my_tasks, my_payslips=my_payslips)

# ----------------------------------------------------------- DIRECTORY
@app.route("/directory")
@login_required
def directory():
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "")
    loc = request.args.get("loc", "")
    sql, args = "SELECT * FROM employees WHERE is_deleted=0", []
    if q:
        sql += " AND (name LIKE ? OR designation LIKE ? OR skills LIKE ?)"
        args += ["%" + q + "%"] * 3
    if dept:
        sql += " AND department=?"
        args.append(dept)
    if loc:
        sql += " AND location=?"
        args.append(loc)
    rows = get_db().execute(sql + " ORDER BY name", args).fetchall()
    return render_template("directory.html", rows=rows, q=q, dept=dept, loc=loc)

# ----------------------------------------------------------------- PIM / EMPLOYEES
@app.route("/employees")
@login_required
def employees():
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "")
    status = request.args.get("status", "")
    sql, args = "SELECT * FROM employees WHERE is_deleted=0", []
    if q:
        sql += " AND (name LIKE ? OR email LIKE ? OR emp_code LIKE ?)"
        args += ["%" + q + "%"] * 3
    if dept:
        sql += " AND department=?"
        args.append(dept)
    if status:
        sql += " AND employment_status=?"
        args.append(status)
    rows = get_db().execute(sql + " ORDER BY id DESC", args).fetchall()
    return render_template("employees.html", rows=rows, q=q, dept=dept, status=status)

@app.route("/employees/add", methods=["GET", "POST"])
@role_required(*WRITE_ROLES)
def add_employee():
    if request.method == "POST":
        data, errors = validate_employee(request.form)
        if not errors:
            db = get_db()
            nxt = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM employees").fetchone()[0]
            code = "EMP%04d" % nxt
            cur = db.execute(
                "INSERT INTO employees(emp_code,name,email,phone,department,designation,location,employment_status,skills,education,emergency_contact,salary,join_date,leave_balance)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (code, data["name"], data["email"], data["phone"], data["department"],
                 data["designation"], data["location"], data["employment_status"],
                 data["skills"], data["education"], data["emergency_contact"],
                 data["salary"], data["join_date"], data["leave_balance"])
            )
            new_eid = cur.lastrowid
            for t in ["Sign NDA & Policy Handbook", "Setup Email & Security Credentials", "Department Orientation"]:
                db.execute("INSERT INTO onboarding_tasks(employee_id,phase,task_title,due_date,is_done) VALUES(?,?,?,?,0)",
                           (new_eid, "Onboarding", t, (date.today() + timedelta(days=7)).isoformat()))
            log("EMPLOYEE_ADD", "%s %s" % (code, data["name"]))
            auto_backup("after-add")
            db.commit()
            flash("Employee %s added with default onboarding checklist." % code, "ok")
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
            db.execute(
                "UPDATE employees SET name=?,email=?,phone=?,department=?,designation=?,location=?,employment_status=?,skills=?,education=?,emergency_contact=?,salary=?,join_date=?,leave_balance=?"
                " WHERE id=?",
                (data["name"], data["email"], data["phone"], data["department"],
                 data["designation"], data["location"], data["employment_status"],
                 data["skills"], data["education"], data["emergency_contact"],
                 data["salary"], data["join_date"], data["leave_balance"], eid)
            )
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

# ------------------------------------------------ TIME & ATTENDANCE
@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    db = get_db()
    today_str = date.today().isoformat()
    eid = current_emp_id()
    if request.method == "POST":
        if session["role"] == "viewer":
            abort(403)
        action = request.form.get("action")
        mode = request.form.get("work_mode", "Office")
        target_eid = int(request.form.get("employee_id") or eid or 0)
        if not db.execute("SELECT 1 FROM employees WHERE id=? AND is_deleted=0", (target_eid,)).fetchone():
            flash("Invalid employee selected.", "error")
            return redirect(url_for("attendance"))
        open_rec = db.execute(
            "SELECT * FROM attendance WHERE employee_id=? AND work_date=? AND punch_out IS NULL ORDER BY id DESC LIMIT 1",
            (target_eid, today_str)
        ).fetchone()
        now_t = datetime.now().strftime("%H:%M:%S")
        if action == "punch_in":
            if open_rec:
                flash("Already punched in today at %s." % open_rec["punch_in"], "error")
            else:
                db.execute(
                    "INSERT INTO attendance(employee_id,work_date,punch_in,work_mode,status) VALUES(?,?,?,?,?)",
                    (target_eid, today_str, now_t, mode, "Punched In")
                )
                log("PUNCH_IN", "emp_id=%d mode=%s" % (target_eid, mode))
                db.commit()
                flash("Punched in at %s (%s)." % (now_t, mode), "ok")
        elif action == "punch_out":
            if not open_rec:
                flash("No active punch-in found for today.", "error")
            else:
                t1 = datetime.strptime(open_rec["punch_in"], "%H:%M:%S")
                t2 = datetime.strptime(now_t, "%H:%M:%S")
                hrs = round(max((t2 - t1).total_seconds() / 3600.0, 0.01), 2)
                db.execute(
                    "UPDATE attendance SET punch_out=?, hours_worked=?, status='Present' WHERE id=?",
                    (now_t, hrs, open_rec["id"])
                )
                log("PUNCH_OUT", "emp_id=%d hours=%.2f" % (target_eid, hrs))
                db.commit()
                flash("Punched out at %s (%.2f hrs logged)." % (now_t, hrs), "ok")
        return redirect(url_for("attendance"))

    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    rows = db.execute(
        "SELECT a.*, e.name, e.emp_code, e.department FROM attendance a JOIN employees e ON e.id=a.employee_id "
        "WHERE e.is_deleted=0 ORDER BY a.work_date DESC, a.id DESC LIMIT 100"
    ).fetchall()
    my_open = db.execute(
        "SELECT * FROM attendance WHERE employee_id=? AND work_date=? AND punch_out IS NULL ORDER BY id DESC LIMIT 1",
        (eid, today_str)
    ).fetchone() if eid else None
    return render_template("attendance.html", rows=rows, emps=emps, my_open=my_open, today=today_str)

# ------------------------------------------------ LEAVE MANAGEMENT
@app.route("/leaves", methods=["GET", "POST"])
@login_required
def leaves():
    db = get_db()
    if request.method == "POST":
        if session["role"] == "viewer":
            abort(403)
        eid = int(request.form.get("employee_id") or current_emp_id() or 0)
        ltype = request.form.get("leave_type", "")
        sdate = request.form.get("start_date", "")
        edate = request.form.get("end_date", "")
        reason = (request.form.get("reason") or "").strip()[:250]
        emp = db.execute("SELECT * FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone()
        errors = []
        if not emp:
            errors.append("Select a valid employee.")
        if ltype not in LEAVE_TYPES:
            errors.append("Select a valid leave type.")
        try:
            d1 = datetime.strptime(sdate, "%Y-%m-%d").date()
            d2 = datetime.strptime(edate, "%Y-%m-%d").date()
            if d2 < d1:
                errors.append("End date cannot be earlier than start date.")
            days = float((d2 - d1).days + 1)
        except ValueError:
            errors.append("Enter valid start and end dates.")
            days = 0
        if emp and ltype != "Unpaid Leave" and days > emp["leave_balance"]:
            errors.append("Insufficient leave balance (%.1f days available)." % emp["leave_balance"])
        if errors:
            for err in errors:
                flash(err, "error")
        else:
            db.execute(
                "INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,days,reason,status,created_at)"
                " VALUES(?,?,?,?,?,?,'Pending',?)",
                (eid, ltype, sdate, edate, days, reason, now())
            )
            log("LEAVE_APPLY", "%s applied %.1f day(s) %s" % (emp["emp_code"], days, ltype))
            auto_backup("after-leave-apply")
            db.commit()
            flash("Leave request submitted for %.1f day(s)." % days, "ok")
            return redirect(url_for("leaves"))

    emps = db.execute("SELECT id, emp_code, name, leave_balance FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    rows = db.execute(
        "SELECT l.*, e.name, e.emp_code, e.department, e.leave_balance FROM leave_requests l "
        "JOIN employees e ON e.id=l.employee_id WHERE e.is_deleted=0 ORDER BY l.id DESC"
    ).fetchall()
    return render_template("leaves.html", rows=rows, emps=emps)

@app.route("/leaves/<int:lid>/action", methods=["POST"])
@role_required(*APPROVER_ROLES)
def leave_action(lid):
    db = get_db()
    lr = db.execute("SELECT * FROM leave_requests WHERE id=?", (lid,)).fetchone()
    if not lr:
        abort(404)
    decision = request.form.get("decision")
    if decision not in ("Approved", "Rejected", "Cancelled"):
        abort(400)
    if lr["status"] == "Pending" and decision == "Approved" and lr["leave_type"] != "Unpaid Leave":
        db.execute("UPDATE employees SET leave_balance = MAX(0, leave_balance - ?) WHERE id=?",
                   (lr["days"], lr["employee_id"]))
    db.execute("UPDATE leave_requests SET status=?, reviewed_by=? WHERE id=?",
               (decision, session["username"], lid))
    log("LEAVE_%s" % decision.upper(), "leave_id=%d" % lid)
    auto_backup("after-leave-%s" % decision.lower())
    db.commit()
    flash("Leave request marked as %s." % decision, "ok")
    return redirect(url_for("leaves"))

# -------------------------------------------- EXPENSE CLAIMS
@app.route("/claims", methods=["GET", "POST"])
@login_required
def claims():
    db = get_db()
    if request.method == "POST":
        if session["role"] == "viewer":
            abort(403)
        eid = int(request.form.get("employee_id") or current_emp_id() or 0)
        cat = request.form.get("category", "")
        cdate = request.form.get("claim_date", "")
        desc = (request.form.get("description") or "").strip()[:250]
        errors = []
        if not db.execute("SELECT 1 FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone():
            errors.append("Select a valid employee.")
        if cat not in CLAIM_CATEGORIES:
            errors.append("Select a valid claim category.")
        try:
            amt = float(request.form.get("amount", "0"))
            if not 1 <= amt <= 500000:
                errors.append("Claim amount must be between 1 and 500,000.")
        except ValueError:
            errors.append("Enter a valid numeric amount.")
            amt = 0
        try:
            if datetime.strptime(cdate, "%Y-%m-%d").date() > date.today():
                errors.append("Claim date cannot be in the future.")
        except ValueError:
            errors.append("Enter a valid claim date.")
        if errors:
            for err in errors:
                flash(err, "error")
        else:
            nxt = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM claims").fetchone()[0]
            ref = "CLM-%s-%03d" % (date.today().year, nxt)
            db.execute(
                "INSERT INTO claims(ref_code,employee_id,category,claim_date,amount,description,status)"
                " VALUES(?,?,?,?,?,?,'Submitted')",
                (ref, eid, cat, cdate, amt, desc)
            )
            log("CLAIM_SUBMIT", "%s amount=%.2f" % (ref, amt))
            auto_backup("after-claim")
            db.commit()
            flash("Expense claim %s submitted." % ref, "ok")
            return redirect(url_for("claims"))

    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    rows = db.execute(
        "SELECT c.*, e.name, e.emp_code FROM claims c JOIN employees e ON e.id=c.employee_id "
        "WHERE e.is_deleted=0 ORDER BY c.id DESC"
    ).fetchall()
    return render_template("claims.html", rows=rows, emps=emps)

@app.route("/claims/<int:cid>/action", methods=["POST"])
@role_required(*APPROVER_ROLES)
def claim_action(cid):
    db = get_db()
    clm = db.execute("SELECT * FROM claims WHERE id=?", (cid,)).fetchone()
    if not clm:
        abort(404)
    decision = request.form.get("decision")
    if decision not in ("Approved", "Rejected", "Paid"):
        abort(400)
    db.execute("UPDATE claims SET status=?, reviewed_by=? WHERE id=?",
               (decision, session["username"], cid))
    log("CLAIM_%s" % decision.upper(), "%s -> %s" % (clm["ref_code"], decision))
    auto_backup("after-claim-%s" % decision.lower())
    db.commit()
    flash("Claim %s updated to %s." % (clm["ref_code"], decision), "ok")
    return redirect(url_for("claims"))

# ------------------------------------------ RECRUITMENT / ATS
@app.route("/recruitment", methods=["GET", "POST"])
@login_required
def recruitment():
    db = get_db()
    if request.method == "POST":
        if session["role"] not in WRITE_ROLES:
            abort(403)
        form_type = request.form.get("form_type")
        if form_type == "job":
            title = (request.form.get("title") or "").strip()[:80]
            dept = request.form.get("department", "")
            loc = request.form.get("location", "")
            mgr = (request.form.get("hiring_manager") or "").strip()[:60]
            try:
                vac = int(request.form.get("vacancies", "1"))
            except ValueError:
                vac = 0
            if len(title) < 2 or dept not in DEPARTMENTS or loc not in LOCATIONS or vac < 1:
                flash("Provide valid job title, department, location, and vacancies (>=1).", "error")
            else:
                db.execute(
                    "INSERT INTO job_openings(title,department,location,vacancies,hiring_manager,status,created_at)"
                    " VALUES(?,?,?,?,?,'Open',?)",
                    (title, dept, loc, vac, mgr, now())
                )
                log("JOB_OPENING_ADD", "%s (%s)" % (title, dept))
                auto_backup("after-job-add")
                db.commit()
                flash("Job opening '%s' posted." % title, "ok")
        elif form_type == "candidate":
            jid = request.form.get("job_id", "")
            cname = (request.form.get("name") or "").strip()
            cemail = (request.form.get("email") or "").strip().lower()
            cphone = (request.form.get("phone") or "").strip()
            notes = (request.form.get("notes") or "").strip()[:250]
            if not db.execute("SELECT 1 FROM job_openings WHERE id=?", (jid,)).fetchone():
                flash("Select a valid job opening.", "error")
            elif not NAME_RE.match(cname) or not EMAIL_RE.match(cemail) or not re.fullmatch(r"\d{10}", cphone):
                flash("Enter valid candidate name, email, and 10-digit phone.", "error")
            else:
                db.execute(
                    "INSERT INTO candidates(job_id,name,email,phone,stage,rating,notes,applied_at)"
                    " VALUES(?,?,?,?,'Applied',3,?,?)",
                    (jid, cname, cemail, cphone, notes, now())
                )
                log("CANDIDATE_ADD", "%s for job #%s" % (cname, jid))
                auto_backup("after-candidate-add")
                db.commit()
                flash("Candidate %s added to ATS pipeline." % cname, "ok")
        return redirect(url_for("recruitment"))

    stage_filter = request.args.get("stage", "")
    jobs = db.execute(
        "SELECT j.*, (SELECT COUNT(*) FROM candidates c WHERE c.job_id=j.id) AS total_cands, "
        "(SELECT COUNT(*) FROM candidates c WHERE c.job_id=j.id AND c.stage='Hired') AS hired_cands "
        "FROM job_openings j ORDER BY j.id DESC"
    ).fetchall()
    csql = "SELECT c.*, j.title AS job_title FROM candidates c JOIN job_openings j ON j.id=c.job_id"
    cargs = []
    if stage_filter in RECRUITMENT_STAGES:
        csql += " WHERE c.stage=?"
        cargs.append(stage_filter)
    candidates = db.execute(csql + " ORDER BY c.id DESC", cargs).fetchall()
    stage_counts = {
        st: db.execute("SELECT COUNT(*) FROM candidates WHERE stage=?", (st,)).fetchone()[0]
        for st in RECRUITMENT_STAGES
    }
    return render_template("recruitment.html", jobs=jobs, candidates=candidates,
                           stage_counts=stage_counts, stage_filter=stage_filter)

@app.route("/recruitment/candidate/<int:cid>/stage", methods=["POST"])
@role_required(*APPROVER_ROLES)
def update_candidate_stage(cid):
    db = get_db()
    cand = db.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not cand:
        abort(404)
    stage = request.form.get("stage", "")
    rating = request.form.get("rating", str(cand["rating"]))
    if stage not in RECRUITMENT_STAGES or rating not in ("1", "2", "3", "4", "5"):
        abort(400)
    db.execute("UPDATE candidates SET stage=?, rating=? WHERE id=?", (stage, int(rating), cid))
    log("CANDIDATE_STAGE", "%s -> %s" % (cand["name"], stage))
    auto_backup("after-candidate-stage")
    db.commit()
    flash("%s moved to %s." % (cand["name"], stage), "ok")
    return redirect(url_for("recruitment"))

@app.route("/recruitment/job/<int:jid>/toggle", methods=["POST"])
@role_required(*WRITE_ROLES)
def toggle_job_status(jid):
    db = get_db()
    job = db.execute("SELECT * FROM job_openings WHERE id=?", (jid,)).fetchone()
    if not job:
        abort(404)
    new_st = "Closed" if job["status"] == "Open" else "Open"
    db.execute("UPDATE job_openings SET status=? WHERE id=?", (new_st, jid))
    log("JOB_STATUS", "%s -> %s" % (job["title"], new_st))
    db.commit()
    flash("Job '%s' marked %s." % (job["title"], new_st), "ok")
    return redirect(url_for("recruitment"))

# ------------------------------------ ONBOARDING & OFFBOARDING
@app.route("/onboarding", methods=["GET", "POST"])
@login_required
def onboarding():
    db = get_db()
    if request.method == "POST":
        if session["role"] not in WRITE_ROLES:
            abort(403)
        eid = request.form.get("employee_id", "")
        phase = request.form.get("phase", "Onboarding")
        title = (request.form.get("task_title") or "").strip()[:120]
        due = request.form.get("due_date", "")
        if not db.execute("SELECT 1 FROM employees WHERE id=? AND is_deleted=0", (eid,)).fetchone() or len(title) < 2:
            flash("Select a valid employee and enter a task title.", "error")
        else:
            db.execute("INSERT INTO onboarding_tasks(employee_id,phase,task_title,due_date,is_done) VALUES(?,?,?,?,0)",
                       (eid, phase if phase in ("Onboarding", "Offboarding") else "Onboarding", title, due))
            log("ONBOARDING_TASK_ADD", "emp_id=%s %s: %s" % (eid, phase, title))
            auto_backup("after-onboarding-add")
            db.commit()
            flash("Checklist task assigned.", "ok")
        return redirect(url_for("onboarding"))

    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    tasks = db.execute(
        "SELECT t.*, e.name, e.emp_code, e.department FROM onboarding_tasks t "
        "JOIN employees e ON e.id=t.employee_id WHERE e.is_deleted=0 ORDER BY t.is_done, t.id DESC"
    ).fetchall()
    return render_template("onboarding.html", tasks=tasks, emps=emps)

@app.route("/onboarding/<int:tid>/toggle", methods=["POST"])
@login_required
def toggle_onboarding_task(tid):
    if session["role"] == "viewer":
        abort(403)
    db = get_db()
    t = db.execute("SELECT * FROM onboarding_tasks WHERE id=?", (tid,)).fetchone()
    if not t:
        abort(404)
    new_val = 0 if t["is_done"] else 1
    db.execute("UPDATE onboarding_tasks SET is_done=? WHERE id=?", (new_val, tid))
    log("ONBOARDING_TASK_TOGGLE", "task_id=%d done=%d" % (tid, new_val))
    db.commit()
    return redirect(url_for("onboarding"))

# ------------------------------------ ASSET MANAGEMENT
@app.route("/assets", methods=["GET", "POST"])
@login_required
def assets():
    db = get_db()
    if request.method == "POST":
        if session["role"] not in WRITE_ROLES:
            abort(403)
        tag = (request.form.get("asset_tag") or "").strip().upper()[:25]
        name = (request.form.get("name") or "").strip()[:80]
        cat = request.form.get("category", "")
        eid_raw = request.form.get("employee_id", "")
        eid = int(eid_raw) if eid_raw.isdigit() else None
        if len(tag) < 2 or len(name) < 2 or cat not in ASSET_CATEGORIES:
            flash("Enter valid asset tag, name, and category.", "error")
        elif db.execute("SELECT 1 FROM assets WHERE asset_tag=?", (tag,)).fetchone():
            flash("Asset tag %s already exists." % tag, "error")
        else:
            status = "Assigned" if eid else "Available"
            adate = date.today().isoformat() if eid else None
            db.execute("INSERT INTO assets(asset_tag,name,category,employee_id,status,assigned_date) VALUES(?,?,?,?,?,?)",
                       (tag, name, cat, eid, status, adate))
            log("ASSET_ADD", "%s %s (%s)" % (tag, name, status))
            auto_backup("after-asset-add")
            db.commit()
            flash("Asset %s registered." % tag, "ok")
        return redirect(url_for("assets"))

    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    rows = db.execute(
        "SELECT a.*, e.name AS emp_name, e.emp_code FROM assets a "
        "LEFT JOIN employees e ON e.id=a.employee_id ORDER BY a.id DESC"
    ).fetchall()
    return render_template("assets.html", rows=rows, emps=emps)

@app.route("/assets/<int:aid>/assign", methods=["POST"])
@role_required(*WRITE_ROLES)
def assign_asset(aid):
    db = get_db()
    asset = db.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        abort(404)
    eid_raw = request.form.get("employee_id", "")
    if eid_raw == "unassign":
        db.execute("UPDATE assets SET employee_id=NULL, status='Available', assigned_date=NULL WHERE id=?", (aid,))
        log("ASSET_UNASSIGN", asset["asset_tag"])
    elif eid_raw.isdigit():
        db.execute("UPDATE assets SET employee_id=?, status='Assigned', assigned_date=? WHERE id=?",
                   (int(eid_raw), date.today().isoformat(), aid))
        log("ASSET_ASSIGN", "%s -> emp_id=%s" % (asset["asset_tag"], eid_raw))
    auto_backup("after-asset-assign")
    db.commit()
    flash("Asset %s updated." % asset["asset_tag"], "ok")
    return redirect(url_for("assets"))

# ------------------------------------ BUZZ / ANNOUNCEMENTS & HELPDESK
@app.route("/buzz", methods=["GET", "POST"])
@login_required
def buzz():
    db = get_db()
    if request.method == "POST":
        if session["role"] == "viewer":
            abort(403)
        action = request.form.get("action", "post")
        if action == "like":
            pid = request.form.get("post_id", "")
            db.execute("UPDATE announcements SET likes = likes + 1 WHERE id=?", (pid,))
            db.commit()
            return redirect(url_for("buzz"))
        title = (request.form.get("title") or "").strip()[:100]
        body = (request.form.get("body") or "").strip()[:600]
        if len(title) < 2 or len(body) < 2:
            flash("Enter both a headline and message.", "error")
        else:
            db.execute("INSERT INTO announcements(author,title,body,likes,created_at) VALUES(?,?,?,0,?)",
                       (session["username"], title, body, now()))
            log("BUZZ_POST", title)
            db.commit()
            flash("Announcement posted to Buzz feed.", "ok")
        return redirect(url_for("buzz"))

    posts = db.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
    return render_template("buzz.html", posts=posts)

@app.route("/helpdesk", methods=["GET", "POST"])
@login_required
def helpdesk():
    db = get_db()
    if request.method == "POST":
        if session["role"] == "viewer":
            abort(403)
        action = request.form.get("action", "create")
        if action == "resolve" and session["role"] in APPROVER_ROLES:
            tid = request.form.get("ticket_id", "")
            status = request.form.get("status", "Resolved")
            res = (request.form.get("resolution") or "").strip()[:250]
            db.execute("UPDATE helpdesk_tickets SET status=?, resolution=? WHERE id=?", (status, res, tid))
            log("TICKET_UPDATE", "ticket_id=%s -> %s" % (tid, status))
            db.commit()
            flash("Ticket updated.", "ok")
            return redirect(url_for("helpdesk"))

        eid = int(request.form.get("employee_id") or current_emp_id() or 0)
        subj = (request.form.get("subject") or "").strip()[:100]
        cat = request.form.get("category", "HR Query")
        prio = request.form.get("priority", "Medium")
        if len(subj) < 3:
            flash("Enter a descriptive ticket subject.", "error")
        else:
            nxt = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM helpdesk_tickets").fetchone()[0]
            tcode = "TKT-%03d" % nxt
            db.execute(
                "INSERT INTO helpdesk_tickets(ticket_code,employee_id,subject,category,priority,status,created_at)"
                " VALUES(?,?,?,?,?,'Open',?)",
                (tcode, eid, subj, cat, prio, now())
            )
            log("TICKET_CREATE", "%s: %s" % (tcode, subj))
            db.commit()
            flash("Helpdesk ticket %s raised." % tcode, "ok")
        return redirect(url_for("helpdesk"))

    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    tickets = db.execute(
        "SELECT t.*, e.name, e.emp_code FROM helpdesk_tickets t "
        "JOIN employees e ON e.id=t.employee_id ORDER BY t.id DESC"
    ).fetchall()
    return render_template("helpdesk.html", tickets=tickets, emps=emps)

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
    return render_template("payroll.html", rows=rows, month=month, total=sum(r["net"] for r in rows))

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
        okr_goal = (request.form.get("okr_goal") or "").strip()[:120]
        try:
            okr_progress = int(request.form.get("okr_progress") or 0)
            if not 0 <= okr_progress <= 100:
                errors.append("OKR progress must be 0 to 100%.")
        except ValueError:
            errors.append("OKR progress must be a percentage number.")
            okr_progress = 0
        comments = request.form.get("comments", "").strip()[:300]
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            db.execute("INSERT INTO performance(employee_id,review_date,rating,okr_goal,okr_progress,comments,reviewer) VALUES(?,?,?,?,?,?,?)",
                       (eid, rdate, int(rating), okr_goal, okr_progress, comments, session["username"]))
            log("PERFORMANCE_ADD", "employee_id=%s rating=%s" % (eid, rating))
            auto_backup("after-performance")
            db.commit()
            flash("Performance & OKR log saved.", "ok")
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
    auto_backup("before-restore")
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
        eid_raw = request.form.get("employee_id", "")
        eid = int(eid_raw) if eid_raw.isdigit() else None
        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", u):
            flash("Username: 3-20 letters, digits or underscore.", "error")
        elif len(p) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif r not in ROLES:
            flash("Choose a valid role.", "error")
        elif db.execute("SELECT 1 FROM users WHERE username=?", (u,)).fetchone():
            flash("Username already exists.", "error")
        else:
            db.execute("INSERT INTO users(username,password_hash,role,employee_id) VALUES(?,?,?,?)",
                       (u, generate_password_hash(p), r, eid))
            log("USER_ADD", "%s (%s)" % (u, r))
            db.commit()
            flash("User %s created." % u, "ok")
        return redirect(url_for("users"))
    emps = db.execute("SELECT id, emp_code, name FROM employees WHERE is_deleted=0 ORDER BY name").fetchall()
    rows = db.execute(
        "SELECT u.id, u.username, u.role, e.emp_code, e.name AS emp_name "
        "FROM users u LEFT JOIN employees e ON e.id=u.employee_id"
    ).fetchall()
    return render_template("users.html", rows=rows, emps=emps)

# -------------------------------- Feature 4: ERROR RECOVERY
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
        db.rollback()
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