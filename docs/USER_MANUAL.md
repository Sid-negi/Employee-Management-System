# User Manual - Employee Management System

## 1. Logging in
Open the site and enter your username and password. Demo accounts: `admin/admin123`, `hr/hr12345`, `viewer/viewer123`. Change them after first login.

## 2. Roles
| Role | Can do |
|---|---|
| admin | Everything, including Audit Log, Backups, Users |
| hr | Employees, Payroll, Performance, Recycle Bin |
| viewer | View only |

## 3. Employees
- **Search / filter:** type in the search box or pick a department, then press Filter.
- **Add:** Add employee -> fill all fields -> Save. Errors appear in red; fix them and save again. Rules: name 2-60 letters, valid email (unique), 10-digit phone, department from list, salary 1,000-1,000,000, joining date not in the future.
- **Edit:** press Edit, change fields, Save.
- **Delete:** press Delete and confirm. The record goes to the **Recycle Bin**.
- **Restore:** Recycle Bin -> Restore.

## 4. Payroll
Enter the month (YYYY-MM), press **Generate payroll**. Each employee gets one payslip per month; pressing it again does not create duplicates. HRA = 20% of basic, PF = 12% of basic, tax = 5% of gross above 30,000 and 10% above 50,000.

## 5. Performance
Select an employee, date, rating 1-5 and comments, then Save. Reviews list newest first.

## 6. Admin tools
- **Audit Log:** who did what and when (latest 300).
- **Backups:** automatic after every change and daily; press **Create backup now** for a manual one. **Restore** replaces current data with that backup (a safety backup is taken first).
- **Users:** create accounts with a role and a password of 8+ characters.

## 7. If something goes wrong
You will see a friendly message; the failed action is undone and logged. Ask an admin to restore a backup if needed.

*(Add screenshots of each page here before submission.)*
