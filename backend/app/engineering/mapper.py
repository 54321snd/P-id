"""Agent 3: map extracted candidates into the 86-column record model.

Only columns whose mapping is approved in the register are filled. Every
other column carries disposition UNKNOWN. Each value keeps its rule ids and
evidence for field-level lineage.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.contracts.models import FieldDisposition as D
from backend.app.engineering.field_rules import area_unit
from backend.app.engineering.line_label import LineLabel
from backend.app.engineering.tag_parser import parse_tag
from backend.app.reference.registry import mapping_register, type_description

REVIEW_BELOW = 0.6  # DRAFT threshold (OD-07)


@dataclass
class FieldValue:
    value: str | None
    disposition: D
    rule_ids: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class InstrumentRecord:
    tag_as_drawn: str
    bubble_id: str
    fields: dict[str, FieldValue]  # keyed by header
    symbol: str = "INSTRUMENT_BUBBLE"


@dataclass
class SheetFacts:
    drawing_no: str | None
    drawing_no_status: str
    revision: str | None
    revision_status: str
    title_evidence: list[str]


@dataclass
class Candidate:
    bubble_id: str
    tag: str
    confidence: float
    bbox: tuple
    line_numbers: list[str]
    line_labels: dict[str, list[LineLabel]]  # line number -> all decoded labels for it on the sheet
    symbol: str = "INSTRUMENT_BUBBLE"
    line_notes: list[str] = field(default_factory=list)


def _status_to_disp(status: str) -> D:
    return {"READ": D.POPULATED, "CONFLICT": D.CONFLICT}.get(status, D.UNKNOWN)


def _from_labels(line: str | None, labels: list[LineLabel], attr: str, rule: str) -> FieldValue:
    if not line:
        return FieldValue(None, D.UNKNOWN, [rule], notes=["no traced line"])
    vals = {getattr(lb, attr) for lb in labels if lb.valid and getattr(lb, attr)}
    ev = [lb.raw for lb in labels]
    if len(vals) == 1:
        return FieldValue(vals.pop(), D.POPULATED, [rule], ev)
    if len(vals) > 1:
        return FieldValue(None, D.CONFLICT, [rule], ev, [f"labels for {line} disagree: {sorted(vals)}"])
    notes = [f for lb in labels for f in lb.findings] or [f"no complete label read for {line}"]
    return FieldValue(None, D.UNKNOWN, [rule], ev, sorted(set(notes)))


def map_candidate(c: Candidate, sheet: SheetFacts) -> InstrumentRecord:
    t = parse_tag(c.tag)
    ev = [f"{c.symbol} {c.bubble_id} bbox {tuple(round(v, 1) for v in c.bbox)} read '{c.tag}' conf {c.confidence}"]
    low = c.confidence < REVIEW_BELOW
    tag_disp = D.CONFLICT if low else D.POPULATED
    note = ["OCR readings disagree; confidence below review threshold"] if low else []
    out: dict[str, FieldValue] = {f["header"]: FieldValue(None, D.UNKNOWN) for f in mapping_register()["fields"]}

    out["Tag No"] = FieldValue(t.index_tag, tag_disp, ["MAP-TAG", "TAG-IDX-01"], ev, note)
    a = area_unit(t, sheet.drawing_no)
    out["Area/Unit"] = FieldValue(a.value, a.disposition, a.rule_ids, ev + [f"sheet {sheet.drawing_no}"], a.notes)
    out["Loop No"] = FieldValue(t.loop_key, tag_disp, ["MAP-LOOP"], ev, note)
    out["ISA Function"] = FieldValue(t.function_code, tag_disp, ["MAP-FUNC"], ev, note)
    desc = type_description(t.function_code)
    out["Instrument Type"] = (FieldValue(desc, tag_disp, ["MAP-TYPE"], [f"dictionary: {t.function_code}"], note) if desc
                              else FieldValue(None, D.UNKNOWN, ["MAP-TYPE"], notes=[f"no dictionary description for {t.function_code}"]))
    out["P&ID No"] = FieldValue(sheet.drawing_no, _status_to_disp(sheet.drawing_no_status), ["MAP-DWG"], sheet.title_evidence)
    out["P&ID Rev"] = FieldValue(sheet.revision, _status_to_disp(sheet.revision_status), ["MAP-REV"], sheet.title_evidence)

    if len(c.line_numbers) == 1:
        line = c.line_numbers[0]
        out["Line/Equipment No"] = FieldValue(line, D.POPULATED, ["MAP-LINE"], ev + ["traced drawn connection"])
    elif len(c.line_numbers) > 1:
        line = None
        out["Line/Equipment No"] = FieldValue(None, D.CONFLICT, ["MAP-LINE"], ev,
                                              [f"connection reaches several lines: {c.line_numbers}"])
    else:
        line = None
        out["Line/Equipment No"] = FieldValue(None, D.UNKNOWN, ["MAP-LINE"], ev, c.line_notes or
                                              ["no drawn connection to a labelled line traced (equipment or instrument-to-instrument links not yet traced)"])
    labels = c.line_labels.get(line, []) if line else []
    out["Line Size"] = _from_labels(line, labels, "size", "MAP-SIZE")
    out["Piping Class"] = _from_labels(line, labels, "moc", "MAP-CLASS")
    out["Fluid"] = _from_labels(line, labels, "fluid", "MAP-FLUID")
    out["Tag Status"] = FieldValue("New", D.POPULATED, ["MAP-STATUS"])
    return InstrumentRecord(c.tag, c.bubble_id, out, c.symbol)
