"""Loaders for controlled reference data (mapping register, function codes)."""
import json
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache
def mapping_register() -> dict:
    return json.loads((_DIR / "mapping_register_86.json").read_text())


@lru_cache
def function_codes() -> dict:
    return json.loads((_DIR / "function_codes.json").read_text())


def column_headers() -> list[str]:
    return [f["header"] for f in sorted(mapping_register()["fields"], key=lambda f: f["order"])]


def code_status(code: str) -> str | None:
    """Return TEMPLATE, PROJECT_EXTENSION, NON_INSTRUMENT or None if unknown."""
    c = function_codes()
    if code in c["template_codes"]["codes"]:
        return "TEMPLATE"
    if code in c["project_extensions"]["codes"]:
        return "PROJECT_EXTENSION"
    if code in c["non_instrument_codes"]["codes"]:
        return "NON_INSTRUMENT"
    return None


def project_prefixes() -> list[str]:
    return list(function_codes()["project_prefixes"]["prefixes"])


def untagged_prefix() -> str:
    return function_codes()["project_prefixes"]["untagged_prefix"]


def prefix_meaning(prefix: str) -> str | None:
    return function_codes()["project_prefixes"].get("meanings", {}).get(prefix)


@lru_cache
def project_areas() -> dict:
    return json.loads((_DIR / "project_areas.json").read_text())


def sheet_area(drawing_no: str | None) -> str | None:
    if not drawing_no:
        return None
    d = drawing_no.strip().upper()
    for key, area in project_areas()["sheet_areas"].items():
        if d == key or d.endswith("-" + key):
            return area
    return None


@lru_cache
def project_fluids() -> dict:
    return json.loads((_DIR / "project_fluids.json").read_text())


@lru_cache
def drawing_profile(name: str = "pilot_a1") -> dict:
    return json.loads((_DIR / "drawing_profiles.json").read_text())["profiles"][name]


def type_description(code: str | None) -> str | None:
    if not code:
        return None
    c = function_codes()
    for group in ("template_descriptions", "project_extensions"):
        d = c.get(group, {}).get("codes", {}).get(code)
        if d:
            return d
    return None


def mapping_field(header: str) -> dict:
    return next(f for f in mapping_register()["fields"] if f["header"] == header)


@lru_cache
def isa_symbols() -> dict:
    return json.loads((_DIR / "isa51_symbols.json").read_text())


def isa_symbol(name: str) -> dict | None:
    return isa_symbols()["symbols"].get(name)
