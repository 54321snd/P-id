import pytest

from backend.app.engineering.line_label import decode_line_label


def test_full_label():
    lb = decode_line_label("L4012/150/SS4/SWV/H(50)")
    assert lb.valid and (lb.line_no, lb.size, lb.moc, lb.fluid_code, lb.insulation_mm) == ("L4012", "150", "SS4", "SWV", "50")
    assert lb.fluid == "Spent wash vapour" and not lb.findings


def test_spaces_from_ocr_are_ignored():
    lb = decode_line_label("L4019B/ 25 / SS4/ALV")
    assert lb.valid and lb.line_no == "L4019B" and lb.fluid == "Alcohol vapour"


def test_fluid_not_in_index_is_reported():
    lb = decode_line_label("L4706/80/MSB/CWR")
    assert lb.valid and lb.fluid is None
    assert lb.findings[0].startswith("FLUID_CODE_NOT_IN_INDEX")


@pytest.mark.parametrize("raw", ["L4601A/150/STM/SS304", "L4012/150/SS+/SWL/H(50)", "L4012/159"])
def test_malformed_or_noisy_labels_are_not_repaired(raw):
    lb = decode_line_label(raw)
    assert not lb.valid and lb.size is None
    assert lb.findings[0].startswith("LINE_LABEL_INCOMPLETE")
    assert lb.line_no and lb.line_no.startswith("L")
