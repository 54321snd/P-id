"""Bubble detection and voting on a synthetic vector drawing (no client data)."""
import pymupdf
import pytest

from backend.app.agents.pid_intelligence.bubbles import (
    find_bubbles, normalise_function_line, normalise_loop_line, read_bubble,
)


@pytest.fixture
def page():
    doc = pymupdf.open()
    pg = doc.new_page(width=400, height=300)
    pg.draw_circle((50, 50), 8)                      # local bubble
    pg.draw_circle((150, 50), 8)                     # DCS bubble in a square
    pg.draw_rect(pymupdf.Rect(142, 42, 158, 58))
    pg.draw_line((142, 50), (158, 50))
    pg.draw_circle((250, 50), 40)                    # too large: equipment, not a bubble
    pg.draw_line((10, 200), (390, 200))
    yield pg
    doc.close()


def test_finds_only_bubble_sized_circles(page):
    bubbles = find_bubbles(page)
    assert len(bubbles) == 2
    dcs = [b for b in bubbles if b.in_square]
    assert len(dcs) == 1 and dcs[0].has_midline


@pytest.mark.parametrize("raw,expected", [
    ("D-TT", "D-TT"), ("6-TT", "D-TT"), ("-TT", "D-TT"), ("LIC", "LIC"),
    ("D-QQQ", None), ("", None), ("X-TT", None),
])
def test_function_line_normalisation(raw, expected):
    assert normalise_function_line(raw)[0] == expected


def test_function_line_normalisation_is_recorded():
    _, notes = normalise_function_line("6-TT")
    assert notes == ["prefix char '6' read as 'D'"]


@pytest.mark.parametrize("raw,expected", [("403A", "403A"), ("401", "401"), ("+12A", None), ("4", None)])
def test_loop_line_normalisation(raw, expected):
    assert normalise_loop_line(raw) == expected


class FakeEngine:
    def __init__(self, name, answers):
        self.name, self._answers = name, answers

    def read(self, image, kind):
        return self._answers[kind]


def test_vote_and_confidence(page):
    b = find_bubbles(page)[0]
    a = FakeEngine("a", {"function": "D-TT", "loop": "403A", "whole": ""})
    c = FakeEngine("c", {"function": "-TT", "loop": "4034", "whole": ""})
    r = read_bubble(page, b, [(a, 100, 0, {"function", "loop"}), (a, 100, 0, {"function", "loop"}),
                              (c, 100, 0, {"function", "loop"})])
    assert r.tag == "D-TT 403A"
    assert r.confidence == pytest.approx(2 / 3, abs=1e-3)
    assert len(r.raw_readings) == 3


def test_unreadable_bubble_is_reported_not_guessed(page):
    b = find_bubbles(page)[0]
    blank = FakeEngine("b", {"function": "", "loop": "", "whole": ""})
    r = read_bubble(page, b, [(blank, 100, 0, {"function", "loop"})])
    assert r.tag is None and r.confidence == 0
    assert "function line unreadable" in r.findings
