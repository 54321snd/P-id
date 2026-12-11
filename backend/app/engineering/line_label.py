"""Deterministic decoder for P&ID line labels: L####[A]/size/MOC/fluid[/H(thk)]."""
import re
from dataclasses import dataclass, field

from backend.app.reference.registry import project_fluids

_LABEL = re.compile(
    r"^(?P<line>L\d{4}[A-Z]?)/(?P<size>\d{2,3})/(?P<moc>[A-Z0-9]{2,6})/(?P<fluid>[A-Z]{2,4})"
    r"(?:/?H\((?P<ins>\d{2,3})\))?$"
)


@dataclass
class LineLabel:
    raw: str
    valid: bool
    line_no: str | None = None
    size: str | None = None
    moc: str | None = None
    fluid_code: str | None = None
    fluid: str | None = None
    insulation_mm: str | None = None
    findings: list[str] = field(default_factory=list)


def decode_line_label(raw: str) -> LineLabel:
    """Strict decode. OCR noise is not repaired: anything that does not fit is reported."""
    t = re.sub(r"\s+", "", raw.upper())
    m = _LABEL.match(t)
    if not m:
        line = re.match(r"^(L\d{4}[A-Z]?)", t)
        return LineLabel(raw=raw, valid=False, line_no=line[1] if line else None,
                         findings=[f"LINE_LABEL_INCOMPLETE: '{raw}' does not match L####/size/MOC/fluid"])
    lab = LineLabel(raw=raw, valid=True, line_no=m["line"], size=m["size"], moc=m["moc"],
                    fluid_code=m["fluid"], insulation_mm=m["ins"])
    lab.fluid = project_fluids()["codes"].get(lab.fluid_code)
    if lab.fluid is None:
        lab.findings.append(f"FLUID_CODE_NOT_IN_INDEX: {lab.fluid_code} is not in the drawing fluid index")
    return lab
