"""Generates docs/*.png and docs/FMEA.md from the CSV files.
Run from the project root:  python tools/make_docs.py
Edit docs/defect_log.csv and docs/fmea.csv with your own data, then re-run."""
import csv, os
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")


def box(ax, x, y, w, h, text, fc="#e7ecff", ec="#3b5bdb", fs=9):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02", fc=fc, ec=ec, lw=1.4))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs)


def arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#444", lw=1.2))


def canvas(w, h, title):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
    ax.set_title(title, fontsize=13, fontweight="bold")
    return fig, ax


def architecture():
    fig, ax = canvas(11, 8, "System Architecture Flowchart - Employee Management System")
    box(ax, 5, 9.2, 2.4, .8, "User (Browser)", "#fff3bf", "#e67700")
    box(ax, 5, 7.9, 2.6, .8, "Login + CSRF check", fs=9)
    box(ax, 5, 6.6, 3.0, .8, "Role check\n(admin / hr / viewer)", "#ffe3e3", "#c92a2a")
    arrow(ax, 5, 8.8, 5, 8.3); arrow(ax, 5, 7.5, 5, 7.0)
    mods = [(1.6, "Dashboard"), (3.9, "Employees\nCRUD"), (6.1, "Payroll"), (8.4, "Performance\nLogs")]
    for x, t in mods:
        box(ax, x, 5.1, 1.9, .9, t); arrow(ax, 5, 6.2, x, 5.55)
    box(ax, 5, 3.7, 3.4, .8, "Input Validation (Poka-Yoke)", "#d3f9d8", "#2b8a3e")
    for x, _ in mods[1:]:
        arrow(ax, x, 4.65, 5, 4.1)
    box(ax, 5, 2.4, 3.0, .9, "SQLite Database\n(users, employees, payroll,\nperformance)", "#e5dbff", "#6741d9", 8)
    arrow(ax, 5, 3.3, 5, 2.85)
    box(ax, 1.5, 2.4, 2.4, .8, "Audit Log\n(every action)", "#d3f9d8", "#2b8a3e")
    box(ax, 8.6, 2.4, 2.4, .8, "Auto Backup\n(after change + daily)", "#d3f9d8", "#2b8a3e")
    arrow(ax, 3.5, 3.5, 2.2, 2.8); arrow(ax, 6.5, 3.5, 7.9, 2.8)
    box(ax, 8.6, 0.9, 2.6, .8, "Admin: Restore backup\nRecycle Bin", "#fff3bf", "#e67700", 8)
    arrow(ax, 8.6, 2.0, 8.6, 1.3)
    box(ax, 3.0, 0.9, 3.4, .8, "Error handler: rollback +\nfriendly message", "#ffe3e3", "#c92a2a", 8)
    arrow(ax, 5, 1.95, 3.7, 1.3)
    fig.savefig(os.path.join(D, "architecture_flowchart.png"), dpi=130, bbox_inches="tight"); plt.close(fig)


def ctq():
    fig, ax = canvas(11, 6.5, "CTQ Tree - Reliability of the Employee Management System")
    box(ax, 1.3, 5, 2.2, 1.2, "NEED\nA reliable\nEMS", "#fff3bf", "#e67700", 10)
    drivers = [(8.3, "Data accuracy", "0 invalid records saved\n(validation pass rate 100%)"),
               (6.1, "Recoverability", "Restore any data in\n< 1 minute from backup"),
               (3.9, "Accountability", "100% of changes\nrecorded in audit log"),
               (1.7, "Secure access", "0 actions allowed outside\nthe user's role")]
    ys = [8.3, 6.1, 3.9, 1.7]
    for y, (_, drv, ctqt) in zip(ys, drivers):
        yy = y * 0.55 + 0.3
        arrow(ax, 2.4, 5, 3.5, yy); box(ax, 4.6, yy, 2.2, .9, drv)
        arrow(ax, 5.7, yy, 6.6, yy); box(ax, 8.2, yy, 3.0, .9, ctqt, "#d3f9d8", "#2b8a3e", 8)
    ax.text(4.6, 0.1, "Driver", ha="center", fontsize=9, color="#666"); ax.text(8.2, 0.1, "CTQ measure", ha="center", fontsize=9, color="#666")
    fig.savefig(os.path.join(D, "ctq_tree.png"), dpi=130, bbox_inches="tight"); plt.close(fig)


def fishbone():
    fig, ax = canvas(12, 6.5, "Fishbone (Ishikawa) Diagram - Why do defects occur in the EMS?")
    ax.annotate("", xy=(8.3, 5), xytext=(0.3, 5), arrowprops=dict(arrowstyle="-|>", lw=2.5, color="#222"))
    box(ax, 9.1, 5, 1.6, 1.2, "Defects in\nEMS", "#ffe3e3", "#c92a2a", 10)
    cats = {"People": (["Little testing experience", "Unclear requirements"], 2.2, 1),
            "Process": (["No review before release", "No input rules defined"], 5.2, 1),
            "Software Code": (["Missing validation", "Hard delete / no rollback", "Formula errors"], 2.2, -1),
            "Infrastructure": (["Temporary serverless storage", "No backup schedule", "Free-tier limits"], 5.2, -1)}
    for name, (causes, x, s) in cats.items():
        ytop = 5 + s * 3.2
        ax.plot([x, x + 1.5], [ytop, 5], color="#3b5bdb", lw=2)
        ax.text(x - .1, ytop + s * .35, name, ha="center", fontweight="bold", color="#3b5bdb", fontsize=11)
        for i, c in enumerate(causes):
            t = (i + 1) / (len(causes) + 1)
            cy = ytop + (5 - ytop) * t; cx = x + 1.5 * t
            ax.plot([cx - .55, cx], [cy, cy], color="#555", lw=1)
            ax.text(cx - .6, cy, c, ha="right", va="center", fontsize=8)
    fig.savefig(os.path.join(D, "fishbone_diagram.png"), dpi=130, bbox_inches="tight"); plt.close(fig)


def pareto():
    rows = list(csv.DictReader(open(os.path.join(D, "defect_log.csv"))))
    cnt = Counter(r["root_cause_category"] for r in rows).most_common()
    labels = [c for c, _ in cnt]; vals = [v for _, v in cnt]; total = sum(vals)
    cum, run = [], 0
    for v in vals:
        run += v; cum.append(run / total * 100)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.bar(labels, vals, color="#3b5bdb"); ax.set_ylabel("Defect count")
    ax.tick_params(axis="x", rotation=25)
    for i, v in enumerate(vals):
        ax.text(i, v + .1, str(v), ha="center")
    ax2 = ax.twinx(); ax2.plot(labels, cum, color="#c92a2a", marker="o"); ax2.set_ylim(0, 105)
    ax2.axhline(80, ls="--", color="#999"); ax2.set_ylabel("Cumulative %")
    ax.set_title("Pareto Chart - Defects by Root-Cause Category (total %d)" % total, fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(D, "pareto_chart.png"), dpi=130); plt.close(fig)
    with open(os.path.join(D, "CHECKSHEET.md"), "w") as f:
        f.write("# Defect Checksheet (generated from defect_log.csv)\n\n"
                "> The data is SAMPLE data. Replace docs/defect_log.csv with defects you really found, then re-run tools/make_docs.py.\n\n"
                "| Root-cause category | Tally | Count | % | Cumulative % |\n|---|---|---|---|---|\n")
        for (c, v), cm in zip(cnt, cum):
            f.write("| %s | %s | %d | %.1f | %.1f |\n" % (c, "I" * v, v, v / total * 100, cm))
        f.write("| **Total** | | **%d** | 100 | |\n" % total)
        f.write("\n**Vital few (<= 80%% cumulative):** %s\n" % ", ".join(c for (c, _), cm in zip(cnt, cum) if cm - (_ / total * 100) < 80))
        f.write("\n![Pareto](pareto_chart.png)\n")


def fmea():
    rows = list(csv.DictReader(open(os.path.join(D, "fmea.csv"))))
    for r in rows:
        for k in ("S", "O", "D", "S2", "O2", "D2"):
            r[k] = int(r[k])
        r["rpn"] = r["S"] * r["O"] * r["D"]; r["rpn2"] = r["S2"] * r["O2"] * r["D2"]
    rows.sort(key=lambda r: -r["rpn"])
    with open(os.path.join(D, "FMEA.md"), "w") as f:
        f.write("# FMEA Matrix - Employee Management System (RPN = Severity x Occurrence x Detection)\n\n"
                "Scale 1-10 (10 = worst). Sorted by RPN before mitigation. Ratings are the team's own judgement - adjust them to match your testing.\n\n"
                "| ID | Process step | Failure mode | Effect | Cause | S | O | D | **RPN** | Mitigation | S | O | D | **New RPN** |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write("| %(id)s | %(process_step)s | %(failure_mode)s | %(effect)s | %(cause)s | %(S)d | %(O)d | %(D)d | **%(rpn)d** | %(mitigation)s | %(S2)d | %(O2)d | %(D2)d | **%(rpn2)d** |\n" % r)
        f.write("\nHighest risk first: **%s** (RPN %d). Total RPN fell from %d to %d after mitigation.\n" %
                (rows[0]["failure_mode"], rows[0]["rpn"], sum(r["rpn"] for r in rows), sum(r["rpn2"] for r in rows)))
    fig, ax = plt.subplots(figsize=(9, 5))
    ids = [r["id"] for r in rows]
    ax.bar(ids, [r["rpn"] for r in rows], color="#c92a2a", label="Before")
    ax.bar(ids, [r["rpn2"] for r in rows], color="#2b8a3e", label="After")
    ax.set_ylabel("RPN"); ax.legend(); ax.set_title("FMEA - RPN before vs after mitigation", fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(D, "fmea_rpn_chart.png"), dpi=130); plt.close(fig)


if __name__ == "__main__":
    architecture(); ctq(); fishbone(); pareto(); fmea(); print("docs generated in", os.path.abspath(D))
