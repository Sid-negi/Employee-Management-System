# PDCA Continuous Improvement Log

> Cycles 1-2 describe improvements built into the app. Fill the "Check" results with numbers you measure from your own defect log before submission.

## Cycle 1 - Reduce invalid data entry
| Stage | Details |
|---|---|
| **Plan** | Pareto shows Input Validation is the largest defect category. Target: 0 invalid records saved. |
| **Do** | Added `validate_employee()` (name, email, phone, salary, date, duplicate email) plus HTML pattern/limit attributes. |
| **Check** | Module tests `test_1`, `test_2` pass. Re-run Pareto: validation defects before = ___ , after = ___ . |
| **Act** | Keep validation as standard; apply the same rules to the performance form. |

## Cycle 2 - Prevent data loss
| Stage | Details |
|---|---|
| **Plan** | FMEA: "Data corrupted or lost" has the highest severity (10). Target: restore within 1 minute. |
| **Do** | Added auto backup (after each change + daily), soft delete with Recycle Bin, restore with safety backup. |
| **Check** | Tests `test_4`, `test_5` pass. Measured restore time = ___ seconds. |
| **Act** | Move to a persistent host (Render/hosted DB) because Vercel storage resets. |

## Cycle 3 - (your own cycle)
Plan: ___ | Do: ___ | Check: ___ | Act: ___
