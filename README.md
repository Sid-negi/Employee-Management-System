# BBAT104 TQM Project – Employee Management System
**Quality Goal: Q01 – Improve Reliability**

A web-based Employee Management System (Flask + SQLite) that automates payroll processing and performance logs, with five reliability features.

## Q01 features implemented
| # | Feature | Where | What it does |
|---|---------|-------|--------------|
| 1 | Auto Backup | `auto_backup()` in `app.py`, **Backups** page | JSON snapshot after every change + daily; newest 10 kept; admin can restore |
| 2 | Audit Log | `log()`, **Audit Log** page | Records login, failed login, add/edit/delete, payroll, backup, errors, denied access |
| 3 | Input Validation (Poka-Yoke) | `validate_employee()` | Name, email format + uniqueness, 10-digit phone, dropdown department, salary range, no future dates; HTML + server-side checks |
| 4 | Error Recovery | Recycle Bin, `restore_snapshot()`, error handlers | Soft delete + restore, rollback on failure, friendly error pages, safety backup before restore |
| 5 | User Roles | `login_required`, `role_required` | admin (all) · hr (employees, payroll, performance) · viewer (read-only); CSRF protection |

## Base modules (CRUD)
Employees (add/search/edit/delete), Payroll (monthly generation: HRA 20%, PF 12%, tax slabs), Performance logs (1–5 rating + comments), Users.

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python app.py                 # open http://127.0.0.1:5000
```
Demo logins: `admin/admin123`, `hr/hr12345`, `viewer/viewer123` (**change after first login**).

## Run tests
```bash
python -m unittest discover tests
```

## Deploy
**Vercel (demo):** push to GitHub → vercel.com → *Add New Project* → import repo → add env var `SECRET_KEY` (any long random text) → Deploy.
Note: Vercel storage is temporary, so the SQLite database resets on cold starts. Fine for a live demo; for permanent data use Render (below) or a hosted database.

**Render (keeps running as a normal server):** New → Web Service → connect repo → Build `pip install -r requirements.txt gunicorn` → Start `gunicorn app:app` → add `SECRET_KEY`.

## Project structure
```
app.py            all routes + Q01 features
api/index.py      Vercel entry point
templates/        HTML pages
tests/            module tests
vercel.json       Vercel routing
```

## TQM documents (`docs/`)
| Review | Files |
|---|---|
| 1 - SRS | [SRS](docs/SRS.md), [architecture flowchart](docs/architecture_flowchart.png) |
| 3 - Risk audit | [FMEA](docs/FMEA.md), [SIPOC](docs/SIPOC.md), [CTQ tree](docs/ctq_tree.png), [defect log](docs/defect_log.csv) |
| 4 - SQC | [Pareto](docs/pareto_chart.png), [Fishbone](docs/fishbone_diagram.png), [Checksheet](docs/CHECKSHEET.md), [PDCA log](docs/PDCA_Log.md) |
| Final | [User manual](docs/USER_MANUAL.md) |

Charts are generated from `docs/defect_log.csv` and `docs/fmea.csv`: edit the CSVs, then run `python tools/make_docs.py` (needs `pip install matplotlib`).
**The defect log is sample data - replace it with defects you really found.**
