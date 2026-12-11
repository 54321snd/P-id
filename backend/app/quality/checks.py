"""Agent 4: independent checks on mapped records (first set)."""
from collections import Counter

from backend.app.contracts.models import FieldDisposition as D, Issue, IssueCategory as C, RecommendedAction as A, Severity as S
from backend.app.engineering.mapper import InstrumentRecord
from backend.app.engineering.tag_parser import parse_tag, prefix_consistency
from backend.app.reference.registry import isa_symbol


def symbol_code_mismatch(symbol: str, function_code: str | None) -> str | None:
    """ISA 5.1 symbol vs function code consistency (QA-SYM-01)."""
    spec = isa_symbol(symbol)
    if not spec or not function_code:
        return None
    codes = spec.get("expected_function_codes")
    suffixes = spec.get("expected_function_suffix")
    if codes and function_code not in codes:
        return f"{function_code} drawn as {symbol}; ISA 5.1 symbol expects {codes}"
    if suffixes and not function_code.endswith(tuple(suffixes)):
        return f"{function_code} drawn as {symbol}; expected a code ending in {suffixes}"
    return None


def run_checks(records: list[InstrumentRecord], unreadable: list[dict]) -> list[Issue]:
    issues: list[Issue] = []
    for r in records:
        m = symbol_code_mismatch(r.symbol, r.fields["ISA Function"].value)
        if m:
            issues.append(Issue(severity=S.MAJOR, category=C.ENGINEERING, entity_id=f"{r.bubble_id} {r.tag_as_drawn}",
                                field_id="ISA Function", rule_id="QA-SYM-01", description=m))
    tags = Counter(r.fields["Tag No"].value for r in records if r.fields["Tag No"].value)
    for tag, n in tags.items():
        if n > 1:
            ids = [r.bubble_id for r in records if r.fields["Tag No"].value == tag]
            issues.append(Issue(severity=S.MAJOR, category=C.ENGINEERING, entity_id=tag, field_id="F002",
                                rule_id="QA-DUP-01", description=f"Tag {tag} is drawn {n} times on the sheet ({', '.join(ids)})",
                                evidence_refs=ids))
    for r in records:
        conflicts: dict[str, list[str]] = {}
        for header, fv in r.fields.items():
            if fv.disposition is D.CONFLICT:
                conflicts.setdefault("; ".join(fv.notes) or "conflicting sources", []).append(header)
        for cause, headers in conflicts.items():
            issues.append(Issue(severity=S.MAJOR, category=C.EXTRACTION, entity_id=f"{r.bubble_id} {r.tag_as_drawn}",
                                field_id=", ".join(headers), rule_id="QA-CONFLICT-01", description=cause,
                                recommended_action=A.REVIEW))
        source_notes = {n for fv in r.fields.values() for n in fv.notes
                        if n.startswith(("FLUID_CODE_NOT_IN_INDEX", "LINE_LABEL_INCOMPLETE", "INFO AREA", "LINE_ONE_END", "LINE_ENDS_DISAGREE"))}
        for n in sorted(source_notes):
            sev = S.INFO if n.startswith("INFO") else S.MINOR
            issues.append(Issue(severity=sev, category=C.SOURCE, entity_id=f"{r.bubble_id} {r.tag_as_drawn}",
                                rule_id="QA-SRC-01", description=n))
    for u in unreadable:
        issues.append(Issue(severity=S.MAJOR, category=C.EXTRACTION, entity_id=u["bubble_id"], rule_id="QA-READ-01",
                            description=f"Instrument bubble not readable: {u['findings']}", evidence_refs=[str(u["bbox"])],
                            recommended_action=A.REVIEW))
    for f in prefix_consistency([parse_tag(r.tag_as_drawn) for r in records]):
        issues.append(Issue(severity=S.INFO, category=C.ENGINEERING, rule_id="QA-PREFIX-01", description=f))
    if records and records[0].fields["Area/Unit"].disposition is D.UNKNOWN:
        issues.append(Issue(severity=S.INFO, category=C.MAPPING, rule_id="QA-AREA-01", field_id="F003",
                            description="Area/Unit unknown for this sheet by decision"))
    return issues
