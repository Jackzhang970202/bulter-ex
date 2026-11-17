# -*- coding: utf-8 -*-
"""Build design/24-parity/traceability.csv from the requirement tables."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "design" / "24-parity"
TEXT = (ROOT / "01-product-and-requirements.md").read_text(encoding="utf-8")

rows = []
for line in TEXT.splitlines():
    if not line.strip().startswith("| REQ-"):
        continue
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < 4:
        continue
    if not re.fullmatch(r"REQ-[A-Z]+-\d+", cells[0]):
        continue
    rows.append({"req": cells[0], "text": cells[1],
                 "priority": cells[2], "phase": cells[3]})

DOMAIN = {
    "AUTH": ("03-identity-security.md", "§2, §10",
             ["T-P0-002", "T-P0-003", "T-P0-004", "T-P0-009", "T-P0-010"],
             ["AC-AUTH-01", "AC-AUTH-02", "AC-AUTH-03", "AC-AUTH-04",
              "AC-AUTH-05"]),
    "TENANT": ("03-identity-security.md", "§3, §10",
               ["T-P0-001", "T-P0-005", "T-P0-006", "T-P0-007", "T-P0-008",
               "T-P3-002", "T-P3-003"],
               ["AC-TENANT-01", "AC-TENANT-02", "AC-TENANT-03", "AC-TENANT-04"]),
    "DESK": ("04-desktop-and-files.md", "§2–§8",
             ["T-P0-011", "T-P0-012", "T-P0-013", "T-P0-014", "T-P0-015",
              "T-P0-016", "T-P0-017", "T-P0-018", "T-P0-019"],
             ["AC-DESK-01", "AC-DESK-02", "AC-DESK-03", "AC-DESK-04",
              "AC-DESK-05", "AC-DESK-06", "AC-DESK-07", "AC-DESK-08",
              "AC-DESK-09"]),
    "FS": ("04-desktop-and-files.md", "§5–§7",
           ["T-P0-020", "T-P0-021", "T-P0-022", "T-P0-023", "T-P0-024",
            "T-P0-025", "T-P0-026", "T-P0-027"],
           ["AC-FS-01", "AC-FS-02", "AC-FS-03", "AC-FS-04", "AC-FS-05",
            "AC-FS-06", "AC-FS-07", "AC-FS-08"]),
    "OFF": ("05-office-engine.md", "§3–§13",
            ["T-P0-028", "T-P0-029", "T-P0-030", "T-P0-031", "T-P0-032",
             "T-P0-033", "T-P0-034", "T-P0-035", "T-P0-036", "T-P0-037",
             "T-P0-038", "T-P0-039", "T-P0-040", "T-P0-041", "T-P0-042",
             "T-P1-006", "T-P1-014"],
            ["AC-OFF-01", "AC-OFF-02", "AC-OFF-03", "AC-OFF-04", "AC-OFF-05",
             "AC-OFF-06", "AC-OFF-07", "AC-OFF-08", "AC-OFF-09", "AC-OFF-10",
             "AC-OFF-11", "AC-OFF-12", "AC-OFF-13", "AC-OFF-14", "AC-OFF-15",
             "AC-OFF-16"]),
    "CODE": ("06-coding-runtime.md", "§3–§17",
             ["T-P2-001", "T-P2-002", "T-P2-003", "T-P2-004", "T-P2-005",
              "T-P2-006", "T-P2-007", "T-P2-008", "T-P2-009", "T-P2-010",
              "T-P2-011", "T-P2-012", "T-P2-013", "T-P2-014", "T-P2-015",
              "T-P2-016", "T-P2-017"],
             ["AC-CODE-01", "AC-CODE-02", "AC-CODE-03", "AC-CODE-04",
              "AC-CODE-05", "AC-CODE-06", "AC-CODE-07", "AC-CODE-08",
              "AC-CODE-09", "AC-CODE-10", "AC-CODE-11", "AC-CODE-12",
              "AC-CODE-13", "AC-CODE-14"]),
    "RT": ("07-agent-runtime-tools-mcp.md", "§3–§9",
           ["T-P0-043", "T-P0-044", "T-P0-045", "T-P0-046", "T-P0-047",
            "T-P0-048", "T-P0-049", "T-P0-050", "T-P0-051", "T-P0-052",
            "T-P0-053", "T-P0-054", "T-P0-055", "T-P0-056", "T-P1-008"],
           ["AC-RT-01", "AC-RT-02", "AC-RT-03", "AC-RT-04", "AC-RT-05",
            "AC-RT-06", "AC-RT-07"]),
    "TOOL": ("07-agent-runtime-tools-mcp.md", "§4–§5",
             ["T-P0-049", "T-P0-050", "T-P0-051", "T-P0-052", "T-P0-053"],
             ["AC-TOOL-01", "AC-TOOL-02", "AC-TOOL-03", "AC-TOOL-04",
              "AC-TOOL-05"]),
    "MOD": ("08-model-gateway.md", "§3–§12",
            ["T-P0-057", "T-P0-058", "T-P0-059", "T-P0-060", "T-P0-061",
             "T-P0-062", "T-P0-063", "T-P0-064", "T-P0-065"],
            ["AC-MOD-01", "AC-MOD-02", "AC-MOD-03", "AC-MOD-04", "AC-MOD-05",
             "AC-MOD-06", "AC-MOD-07", "AC-MOD-08", "AC-MOD-09"]),
    "RAG": ("09-knowledge-connectors-automation.md", "§1",
            ["T-P0-080", "T-P0-081", "T-P1-009", "T-P2-008"],
            ["AC-RAG-01", "AC-RAG-02", "AC-RAG-03", "AC-RAG-04"]),
    "CONN": ("09-knowledge-connectors-automation.md", "§2",
             ["T-P0-082", "T-P0-083", "T-P0-084", "T-P0-088", "T-P1-007",
              "T-P1-013", "T-P1-015"],
             ["AC-CONN-01", "AC-CONN-02", "AC-CONN-03", "AC-CONN-04",
              "AC-CONN-05", "AC-CONN-06", "AC-CONN-07"]),
    "SKILL": ("09-knowledge-connectors-automation.md", "§3",
              ["T-P0-087", "T-P1-012"], ["AC-SKILL-01", "AC-SKILL-02"]),
    "AUTO": ("09-knowledge-connectors-automation.md", "§4",
             ["T-P0-085", "T-P0-086"],
             ["AC-AUTO-01", "AC-AUTO-02", "AC-AUTO-03"]),
    "UI": ("10-ux-interaction.md", "§2–§9",
           ["T-P0-089", "T-P0-090", "T-P0-091", "T-P0-092", "T-P0-093",
            "T-P0-094", "T-P0-095", "T-P1-005", "T-P1-011"],
           ["AC-UX-01", "AC-UX-02", "AC-UX-03", "AC-UX-04", "AC-UX-05",
            "AC-UX-06", "AC-UX-07", "AC-UX-08", "AC-UX-09"]),
    "COL": ("10-ux-interaction.md", "§2, §5",
            ["T-P1-001", "T-P1-002", "T-P1-003", "T-P1-004"],
            ["AC-COL-01", "AC-COL-02", "AC-COL-03", "AC-COL-04"]),
    "OBS": ("11-data-api-observability.md", "§4",
            ["T-P0-075", "T-P0-076", "T-P3-004", "T-P3-007"],
            ["AC-OBS-01", "AC-OBS-02", "AC-OBS-03"]),
    "DEP": ("11-data-api-observability.md", "§5–§7",
            ["T-P0-077", "T-P0-078", "T-P0-079", "T-P3-001", "T-P3-006",
             "T-P3-008"],
            ["AC-DEP-01", "AC-DEP-02", "AC-DEP-03", "AC-DEP-04",
             "AC-ENT-01", "AC-ENT-06"]),
    "DATA": ("11-data-api-observability.md", "§1–§2",
             ["T-P0-001", "T-P0-048", "T-P0-078", "T-QA-001", "T-P1-010"],
             ["AC-DATA-01", "AC-DATA-02", "AC-DATA-03", "AC-DATA-04",
              "AC-MIG-01"]),
    "SEC": ("03-identity-security.md", "§4–§10",
            ["T-P0-066", "T-P0-067", "T-P0-068", "T-P0-069", "T-P0-070",
             "T-P0-071", "T-P0-072", "T-P0-073", "T-P0-074",
             "T-P3-003", "T-P3-005"],
            ["AC-SEC-01", "AC-SEC-02", "AC-SEC-03", "AC-SEC-04", "AC-SEC-05",
             "AC-SEC-06", "AC-SEC-07", "AC-SEC-08", "AC-SEC-09"]),
    "MIG": ("02-target-architecture.md", "§14",
            ["T-QA-001", "T-QA-002"], ["AC-MIG-01", "AC-MIG-02"]),
    "QA": ("13-acceptance-traceability.md", "§1–§4",
           ["T-QA-003", "T-QA-004", "T-QA-005", "T-QA-006", "T-QA-007",
            "T-QA-008", "T-QA-009", "T-QA-010"],
           ["AC-QA-01", "AC-QA-02", "AC-QA-03", "AC-QA-04", "AC-QA-05",
            "AC-QA-06", "AC-QA-07", "AC-QA-08"]),
}

out = []
missing = []
for row in rows:
    domain = row["req"].split("-")[1]
    mapped = DOMAIN.get(domain)
    if not mapped:
        missing.append(row["req"])
        continue
    out.append({
        "req_id": row["req"], "requirement": row["text"],
        "priority": row["priority"], "phase": row["phase"],
        "design_doc": mapped[0], "design_section": mapped[1],
        "tasks": ";".join(mapped[2]), "acceptance": ";".join(mapped[3]),
    })

fields = ["req_id", "requirement", "priority", "phase", "design_doc",
          "design_section", "tasks", "acceptance"]
with (ROOT / "traceability.csv").open("w", newline="", encoding="utf-8-sig") as fh:
    writer = csv.DictWriter(fh, fieldnames=fields)
    writer.writeheader()
    writer.writerows(out)

defined = set()
for path in ROOT.glob("*.md"):
    defined |= set(re.findall(r"AC-[A-Z]+-\d+", path.read_text(encoding="utf-8")))
used = set()
for path in ROOT.glob("*.md"):
    used |= set(re.findall(r"AC-[A-Z]+-\d+", path.read_text(encoding="utf-8")))
print("requirements:", len(rows))
print("mapped:", len(out))
print("missing domains:", missing)
print("acceptance used:", len(used))