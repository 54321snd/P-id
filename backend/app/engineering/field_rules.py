"""Approved deterministic field rules. Each returns (value, disposition, rule_ids)."""
from backend.app.contracts.models import FieldDisposition
from backend.app.engineering.tag_parser import ParsedTag
from backend.app.reference.registry import function_codes, sheet_area


def area_unit(tag: ParsedTag, drawing_no: str | None = None) -> tuple[str | None, FieldDisposition, list[str]]:
    """Area/Unit (F003).

    AREA-01 (user 2026-12-11): project prefix D- -> 'Distillation'.
    AREA-02 (user 2026-12-11): sheet area from project_areas.json
            (PID-400 to PID-407 -> 'Distillation').
    Both found and different -> CONFLICT. Neither -> UNKNOWN. Nothing is
    inferred from neighbouring tags or location.
    """
    prefix_values = function_codes()["project_prefixes"].get("area_unit_values", {})
    by_prefix = prefix_values.get(tag.prefix) if tag.valid_syntax and tag.prefix else None
    by_sheet = sheet_area(drawing_no)
    used = [r for r, v in (("AREA-01", by_prefix), ("AREA-02", by_sheet)) if v]
    if by_prefix and by_sheet and by_prefix != by_sheet:
        return None, FieldDisposition.CONFLICT, used
    value = by_prefix or by_sheet
    if value:
        return value, FieldDisposition.POPULATED, used
    return None, FieldDisposition.UNKNOWN, []
