"""Deterministic instrument tag parser.

Grammar (DRAFT, hold point OD-03):
    [project prefix] FUNCTION <sep> LOOP [SUFFIX] [-SEQ]
    UT-FUNCTION-NN                      (untagged item, user-approved convention)

The parser reports what it finds. It never corrects a tag: unknown function
codes, missing or inconsistent prefixes and odd loop numbers become findings
for review.
"""
import re
from dataclasses import dataclass, field

from backend.app.reference.registry import code_status, project_prefixes, untagged_prefix

LOOP_DIGITS = (3, 4)  # DRAFT: observed on pilot drawings, not approved.


@dataclass
class ParsedTag:
    raw: str
    valid_syntax: bool
    prefix: str | None = None
    function_code: str | None = None
    loop_number: str | None = None
    suffix: str | None = None
    sequence: str | None = None
    untagged: bool = False
    code_status: str | None = None
    findings: list[str] = field(default_factory=list)

    @property
    def loop_key(self) -> str | None:
        """Function's first letter + loop + suffix, ignoring the project prefix."""
        if not (self.function_code and self.loop_number):
            return None
        return f"{self.function_code[0]}-{self.loop_number}{self.suffix or ''}"

    @property
    def index_tag(self) -> str | None:
        """Tag No for the Instrument Index: project prefix excluded (rule TAG-IDX-01)."""
        n = self.normalized
        if n is None or self.untagged or not self.prefix:
            return n
        return n[len(self.prefix):]

    @property
    def normalized(self) -> str | None:
        """The tag as drawn, in canonical spacing, including any project prefix."""
        if not self.valid_syntax:
            return None
        if self.untagged:
            return f"{untagged_prefix()}{self.function_code}-{self.sequence}"
        tail = f"-{self.sequence}" if self.sequence else ""
        return f"{self.prefix or ''}{self.function_code} {self.loop_number}{self.suffix or ''}{tail}"


def _tag_regex() -> re.Pattern:
    prefixes = "|".join(re.escape(p) for p in project_prefixes())
    lo, hi = LOOP_DIGITS
    return re.compile(
        rf"^(?P<prefix>{prefixes})?(?P<code>[A-Z]{{1,5}})[ \-]?"
        rf"(?P<loop>\d{{{lo},{hi}}})(?P<suffix>[A-Z])?(?:-(?P<seq>\d{{1,2}}))?$"
    )


def _untagged_regex() -> re.Pattern:
    return re.compile(rf"^{re.escape(untagged_prefix())}(?P<code>[A-Z]{{1,5}})-(?P<seq>\d{{2}})$")


def parse_tag(raw: str) -> ParsedTag:
    text = " ".join(str(raw).strip().upper().split())
    m = _untagged_regex().match(text)
    if m:
        t = ParsedTag(raw=raw, valid_syntax=True, function_code=m["code"], sequence=m["seq"], untagged=True)
    else:
        m = _tag_regex().match(text)
        if not m:
            return ParsedTag(raw=raw, valid_syntax=False, findings=["TAG_SYNTAX: does not match the draft tag grammar"])
        t = ParsedTag(
            raw=raw, valid_syntax=True, prefix=m["prefix"], function_code=m["code"],
            loop_number=m["loop"], suffix=m["suffix"], sequence=m["seq"],
        )
    t.code_status = code_status(t.function_code)
    if t.code_status is None:
        t.findings.append(f"UNKNOWN_FUNCTION_CODE: {t.function_code} is not in the function-code dictionary")
    elif t.code_status == "NON_INSTRUMENT":
        t.findings.append(f"NON_INSTRUMENT: {t.function_code} is registered as a non-instrument item")
    return t


def prefix_consistency(tags: list[ParsedTag]) -> list[str]:
    """Note loops where some tags carry a project prefix and others do not.

    The prefix is optional (user decision 2026-12-11), so these are INFO notes
    for traceability, not errors.
    """
    by_loop: dict[str, set[str | None]] = {}
    for t in tags:
        if t.valid_syntax and not t.untagged and t.loop_key:
            by_loop.setdefault(t.loop_key, set()).add(t.prefix)
    return [
        f"INFO PREFIX_MIXED: loop {loop} has tags with and without the optional project prefix"
        for loop, prefixes in sorted(by_loop.items())
        if None in prefixes and len(prefixes) > 1
    ]
