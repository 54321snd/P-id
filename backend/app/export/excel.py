"""Agent 4 delivery: controlled DRAFT export of the 86-column index."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill

from backend.app.contracts.models import FieldDisposition as D, Issue
from backend.app.engineering.mapper import InstrumentRecord
from backend.app.reference.registry import column_headers, mapping_register

DRAFT_MARK = "DRAFT - NOT FOR CONSTRUCTION"
FILL = {D.CONFLICT: PatternFill("solid", fgColor="F8CBAD"), D.UNKNOWN: PatternFill("solid", fgColor="EDEDED"),
        D.POPULATED: None}


def export_index(path: str, records: list[InstrumentRecord], issues: list[Issue], manifest: dict) -> str:
    headers = column_headers()
    wb = Workbook()
    ws = wb.active
    ws.title = "Instrument Index"
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.oddHeader.center.text = DRAFT_MARK
    ws.oddFooter.center.text = DRAFT_MARK
    for r in records:
        ws.append([r.fields[h].value for h in headers])
        for col, h in enumerate(headers, 1):
            fv = r.fields[h]
            cell = ws.cell(row=ws.max_row, column=col)
            if FILL.get(fv.disposition):
                cell.fill = FILL[fv.disposition]
            if fv.disposition is D.CONFLICT and fv.notes:
                cell.comment = Comment("; ".join(fv.notes)[:500], "pipeline")
    ws.freeze_panes = "C2"

    disp = wb.create_sheet("Dispositions")
    disp.append(["Bubble", "Tag as drawn"] + headers)
    for r in records:
        disp.append([r.bubble_id, r.tag_as_drawn] + [r.fields[h].disposition.value for h in headers])

    lin = wb.create_sheet("Lineage")
    lin.append(["Bubble", "Tag as drawn", "Field ID", "Column", "Value", "Disposition", "Rules", "Evidence", "Notes"])
    ids = {f["header"]: f["field_id"] for f in mapping_register()["fields"]}
    for r in records:
        for h in headers:
            fv = r.fields[h]
            if fv.disposition is not D.UNKNOWN or fv.notes:
                lin.append([r.bubble_id, r.tag_as_drawn, ids[h], h, fv.value, fv.disposition.value,
                            ", ".join(fv.rule_ids), " | ".join(fv.evidence)[:1000], " | ".join(fv.notes)])

    iss = wb.create_sheet("QA Issues")
    iss.append(["Severity", "Category", "Rule", "Entity", "Field", "Description", "Action", "Status"])
    order = {"CRITICAL": 0, "MAJOR": 1, "MINOR": 2, "INFO": 3}
    for i in sorted(issues, key=lambda i: order[i.severity.value]):
        iss.append([i.severity.value, i.category.value, i.rule_id, i.entity_id, i.field_id, i.description,
                    i.recommended_action.value, i.status.value])

    man = wb.create_sheet("Manifest")
    manifest = dict(manifest)
    manifest.update({"status": DRAFT_MARK, "exported_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "rows": len(records), "columns": len(headers),
                     "mapping_register_version": mapping_register()["register_version"],
                     "approved_columns": sum(1 for f in mapping_register()["fields"] if f["status"] != "TBD"),
                     "open_issues": {s: sum(1 for i in issues if i.severity.value == s) for s in order}})
    for k, v in manifest.items():
        man.append([k, str(v)])
    wb.save(path)
    return hashlib.sha256(open(path, "rb").read()).hexdigest()
