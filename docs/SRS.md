# Software Requirements Specification (SRS)
**Project:** Employee Management System (EMS) | **Course:** BBAT104 Fundamentals of TQM | **Quality Goal:** Q01 - Improve Reliability

## 1. Introduction
**Purpose:** Define the requirements of a web-based EMS that automates payroll processing and performance logging, with a focus on reliability.
**Scope:** Manage employee records, generate monthly payroll, record performance reviews, and protect data through backups, audit logging, validation, recovery and role-based access. Out of scope: attendance, leave, bank transfer integration.
**Users:** Admin (full control), HR (day-to-day operations), Viewer (read-only).
**Technology:** Python 3, Flask, SQLite, HTML/CSS; hosted on GitHub + Vercel/Render.

## 2. Overall description
- Web application used from a browser; one database; three user roles.
- Assumptions: users have login accounts created by the admin; salaries are monthly in rupees.
- Constraint: Vercel storage is temporary, so backups and a persistent host are recommended for real use.

## 3. Functional requirements
| ID | Requirement |
|---|---|
| FR1 | The system shall let users log in and log out; passwords are stored hashed. |
| FR2 | HR/Admin shall add, view, search, edit and delete employees. |
| FR3 | Deleted employees shall move to a Recycle Bin and be restorable. |
| FR4 | HR/Admin shall generate monthly payroll (HRA 20%, PF 12%, tax slabs) once per employee per month. |
| FR5 | HR/Admin shall record performance reviews (rating 1-5, comments, date). |
| FR6 | **(Q01-1 Auto Backup)** The system shall back up data after every change and daily, keep the latest 10, and let Admin restore any backup. |
| FR7 | **(Q01-2 Audit Log)** The system shall record user, time, action and details for logins, failed logins, changes, backups, errors and denied access. |
| FR8 | **(Q01-3 Input Validation)** The system shall reject invalid names, emails, phones, salaries, dates and duplicate emails before saving. |
| FR9 | **(Q01-4 Error Recovery)** On any failure the system shall roll back the change, show a friendly message and log the error. |
| FR10 | **(Q01-5 User Roles)** Admin: all functions. HR: employees, payroll, performance. Viewer: read-only. Forms shall be CSRF-protected. |

## 4. Non-functional requirements (CTQ-linked)
| ID | Requirement | CTQ measure |
|---|---|---|
| NFR1 | Data accuracy | 0 invalid records saved |
| NFR2 | Recoverability | Restore from backup in under 1 minute |
| NFR3 | Accountability | 100% of changes logged |
| NFR4 | Security | 0 actions allowed outside the user's role |
| NFR5 | Usability | Works on phone and desktop browsers |

## 5. Data (main tables)
users, employees, payroll, performance, audit_log, backups.

## 6. Diagrams
See `architecture_flowchart.png` and `ctq_tree.png`.
