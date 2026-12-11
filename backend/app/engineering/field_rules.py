"""Approved deterministic field rules. Each returns (value, disposition, rule_id)."""
from backend.app.contracts.models import FieldDisposition
from backend.app.engineering.tag_parser import ParsedTag
from backend.app.reference.registry import function_codes


def area_unit(tag: ParsedTag) -> tuple[str | None, FieldDisposition, str]:
    """AREA-01 (user 2026-12-11): project prefix D- maps to Area/Unit 'Distillation'.

    A tag without a registered prefix gets UNKNOWN: the area is not inferred
    from the sheet, location or neighbouring tags.
    """
    values = function_codes()["project_prefixes"].get("area_unit_values", {})
    if tag.valid_syntax and tag.prefix and tag.prefix in values:
        return values[tag.prefix], FieldDisposition.POPULATED, "AREA-01"
    return None, FieldDisposition.UNKNOWN, "AREA-01"
