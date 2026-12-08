# SIPOC Process Map - Payroll and Employee Record Processing

| Suppliers | Inputs | Process | Outputs | Customers |
|---|---|---|---|---|
| HR staff | Employee details (name, email, phone, department, salary, join date) | 1. Log in and pass role check | Validated employee record | Payroll team |
| Admin | User accounts and roles | 2. Validate input (Poka-Yoke) | Audit log entry | Management / auditors |
| Management | Payroll rules (HRA 20%, PF 12%, tax slabs) | 3. Save record and write audit log | Automatic backup | Admin |
| Reviewing managers | Performance ratings and comments | 4. Generate monthly payroll | Monthly payslips | Employees |
| Hosting platform | Database storage | 5. Record performance review | Performance history | HR / Managers |
| | | 6. Back up data and recover on error | Restored data, friendly error messages | All users |
