"""Approved deterministic field rules."""
from dataclasses import dataclass, field

from backend.app.contracts.models import FieldDisposition
from backend.app.engineering.tag_parser import ParsedTag
from backend.app.reference.registry import function_codes, sheet_area


@dataclass
class FieldResult:
    value: str | None
    disposition: FieldDisposition
    rule_ids: list[str]
    notes: list[str] = field(default_factory=list)


def area_unit(tag: ParsedTag, drawing_no: str | None = None) -> FieldResult:
    """Area/Unit (F003), rules approved by the user on 2026-12-11.

    AREA-02 (primary): area of the drawing sheet (PID-400..407 Distillation,
            PID-701 Integrated Evaporation).
    AREA-01: project prefix D- -> 'Distillation', used only when the sheet has
            no assigned area or is itself Distillation.
    D- on a sheet assigned to another area keeps the sheet's area and adds an
    INFO note. Neither rule applies -> UNKNOWN. Nothing else is inferred.
    """
    prefix_values = function_codes()["project_prefixes"].get("area_unit_values", {})
    by_prefix = prefix_values.get(tag.prefix) if tag.valid_syntax and tag.prefix else None
    by_sheet = sheet_area(drawing_no)
    if by_sheet:
        if by_prefix and by_prefix != by_sheet:
            return FieldResult(by_sheet, FieldDisposition.POPULATED, ["AREA-02"],
                               [f"INFO AREA_PREFIX_DIFFERS: prefix {tag.prefix} suggests {by_prefix}; sheet area {by_sheet} kept"])
        return FieldResult(by_sheet, FieldDisposition.POPULATED, ["AREA-02"] + (["AREA-01"] if by_prefix else []))
    if by_prefix:
        return FieldResult(by_prefix, FieldDisposition.POPULATED, ["AREA-01"])
    return FieldResult(None, FieldDisposition.UNKNOWN, [])
