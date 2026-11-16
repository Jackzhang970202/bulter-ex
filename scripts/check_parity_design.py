# -*- coding: utf-8 -*-
"""Validate the design/24-parity spec set: links, IDs, traceability, estimates."""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "design" / "24-parity"
errors = []
warnings = []


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


# 1. README links exist
readme = read("README.md")
for target in re.findall(r"\]\(([^)]+\.md)\)", readme):
    if not (ROOT / target).is_file():
        errors.append(f"README link missing: {target}")

# 2. requirements -> traceability
reqs = set(re.findall(r"REQ-[A-Z]+-\d+", read("01-product-and-requirements.md")))
rows = list(csv.DictReader((ROOT / "traceability.csv").open(encoding="utf-8-sig")))
mapped = {row["req_id"] for row in rows}
for rid in sorted(reqs - mapped):
    errors.append(f"REQ not traced: {rid}")
for row in rows:
    for key in ("design_doc", "tasks", "acceptance"):
        if not row[key].strip():
            errors.append(f"{row['req_id']} empty {key}")
    if not (ROOT / row["design_doc"]).is_file():
        errors.append(f"{row['req_id']} design doc missing: {row['design_doc']}")

# 3. acceptance definitions
defined = set()
for line in read("13-acceptance-traceability.md").splitlines():
    match = re.match(r"\|\s*(AC-[A-Z]+-\d+)\s*\|", line)
    if match:
        defined.add(match.group(1))
used = set()
for path in ROOT.glob("*.md"):
    used |= set(re.findall(r"AC-[A-Z]+-\d+", path.read_text(encoding="utf-8")))
for ac in sorted(used - defined):
    errors.append(f"AC used but undefined: {ac}")
for ac in sorted(defined - used):
    warnings.append(f"AC defined but unused: {ac}")

# 4. tasks
plan = read("12-development-plan.md")
tasks = re.findall(r"T-[A-Z0-9]+-\d+", plan)
seen = set()
for task in tasks:
    if task in seen:
        continue
    seen.add(task)
task_ids = set(tasks)
referenced = set()
for row in rows:
    referenced |= set(filter(None, row["tasks"].split(";")))
for task in sorted(referenced - task_ids):
    errors.append(f"TASK referenced but undefined: {task}")
for task in sorted(task_ids - referenced):
    errors.append(f"TASK not traced to any REQ: {task}")

# 5. duplicate task IDs (rows, not mentions)
task_rows = []
for line in plan.splitlines():
    if line.startswith("| T-"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 5:
            task_rows.append(cells)
row_ids = [cells[0] for cells in task_rows]
for task in sorted({t for t in row_ids if row_ids.count(t) > 1}):
    errors.append(f"Duplicate TASK row: {task}")

# 6. estimates
total = 0
by_phase = {}
for cells in task_rows:
    match = re.match(r"(\d+)", cells[3])
    if not match:
        continue
    value = int(match.group(1))
    total += value
    phase = cells[0].split("-")[1]
    by_phase[phase] = by_phase.get(phase, 0) + value
if total < 600 or total > 850:
    errors.append(f"Unexpected total estimate: {total}")
for phase, minimum in {"P0": 300, "P1": 40, "P2": 120, "P3": 40, "QA": 40}.items():
    if by_phase.get(phase, 0) < minimum:
        errors.append(f"Phase {phase} estimate too low: {by_phase.get(phase, 0)}")

# 7. dependencies exist (direct IDs; ranges are skipped)
for cells in task_rows:
    task, deps = cells[0], cells[2]
    for dep in re.findall(r"T-[A-Z0-9]+-\d+", deps):
        if dep not in task_ids:
            errors.append(f"{task} depends on undefined {dep}")

# 8. review log has three passes and pass status
review = read("14-review-log.md")
for marker in ("第一次复核", "第二次复核", "第三次复核", "PASS"):
    if marker not in review:
        errors.append(f"Review log missing: {marker}")

# 9. every design doc has status
for path in ROOT.glob("*.md"):
    text = path.read_text(encoding="utf-8")
    if path.name not in ("README.md",) and "状态：" not in text:
        warnings.append(f"{path.name} missing status header")

print("=== parity design check ===")
print(f"docs: {len(list(ROOT.glob('*.md')))}")
print(f"requirements: {len(reqs)}")
print(f"tasks: {len(task_ids)} rows={len(task_rows)}")
print(f"acceptance: {len(defined)}")
print(f"estimate: {total} person-days {by_phase}")
print(f"errors: {len(errors)} warnings: {len(warnings)}")
for item in errors:
    print("ERROR:", item)
for item in warnings:
    print("WARN:", item)
sys.exit(1 if errors else 0)