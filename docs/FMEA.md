# FMEA Matrix - Employee Management System (RPN = Severity x Occurrence x Detection)

Scale 1-10 (10 = worst). Sorted by RPN before mitigation. Ratings are the team's own judgement - adjust them to match your testing.

| ID | Process step | Failure mode | Effect | Cause | S | O | D | **RPN** | Mitigation | S | O | D | **New RPN** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F5 | All actions | Changes cannot be traced | No accountability | No history | 6 | 6 | 8 | **288** | Audit Log (Q01 feature 2) | 6 | 6 | 2 | **72** |
| F9 | Deployment | Serverless storage resets | Data disappears | Temporary filesystem | 8 | 7 | 5 | **280** | Daily backup; use Render/hosted DB | 8 | 3 | 3 | **72** |
| F4 | Login/Roles | Unauthorised user edits data | Data tampering | No role control | 9 | 4 | 6 | **216** | User Roles + CSRF tokens (Q01 feature 5) | 9 | 2 | 3 | **54** |
| F3 | Database | Data corrupted or lost | Business data unrecoverable | No backup | 10 | 3 | 7 | **210** | Auto Backup + restore (Q01 feature 1) | 10 | 3 | 2 | **60** |
| F2 | Delete employee | Record deleted by mistake | Permanent loss of employee data | Hard delete / no confirmation | 8 | 5 | 5 | **200** | Soft delete + Recycle Bin + confirm dialog | 8 | 2 | 2 | **32** |
| F1 | Add/Edit employee | Wrong or invalid data saved | Wrong payroll and records | No input checks | 7 | 6 | 4 | **168** | Input Validation (Q01 feature 3) | 7 | 2 | 2 | **28** |
| F6 | Payroll | Duplicate payslips for a month | Employees overpaid | Run twice | 8 | 5 | 4 | **160** | UNIQUE(employee, month) constraint | 8 | 1 | 2 | **16** |
| F8 | Whole system | Unhandled error crashes page | Downtime and lost trust | Unexpected input | 7 | 5 | 4 | **140** | Error handler + rollback (Q01 feature 4) | 7 | 2 | 2 | **28** |
| F7 | Payroll | Wrong salary calculation | Wrong pay | Formula mistake | 9 | 3 | 5 | **135** | Module tests for payroll formulas | 9 | 2 | 3 | **54** |
| F10 | Restore | Half-finished restore | Inconsistent data | Failure mid-restore | 9 | 2 | 6 | **108** | Transaction rollback + safety backup | 9 | 1 | 2 | **18** |

Highest risk first: **Changes cannot be traced** (RPN 288). Total RPN fell from 1905 to 434 after mitigation.
