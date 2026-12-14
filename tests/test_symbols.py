"""ISA 5.1 symbol detectors on synthetic vector drawings (no client data)."""
import pymupdf

from backend.app.agents.pid_intelligence.symbols import (find_control_valves, find_variable_area_meters,
                                                         symbol_pipe_ends)
from backend.app.agents.pid_intelligence.topology import SegmentIndex, TextBox, trace_inline_symbol
from backend.app.quality.checks import symbol_code_mismatch


def _page():
    doc = pymupdf.open()
    return doc, doc.new_page(width=1000, height=700)


def _valve(page, bx=300, by=300, w=12, h=8):
    s = page.new_shape()
    # bow-tie: self-crossing quad (ISA 5.1 Table 5.4.1 No1)
    s.draw_quad(pymupdf.Quad((bx - w / 2, by - h / 2), (bx + w / 2, by + h / 2),
                             (bx - w / 2, by + h / 2), (bx + w / 2, by - h / 2)))
    s.finish(color=(0, 0, 0), width=0.3)
    s.draw_line((bx, by), (bx, by - 14))
    s.finish(color=(0, 0, 0), width=0.3)
    # diaphragm dome (Table 5.4.2 No1): two curves
    s.draw_bezier((bx - 5, by - 14), (bx - 5, by - 18), (bx - 1, by - 18), (bx, by - 18))
    s.draw_bezier((bx, by - 18), (bx + 1, by - 18), (bx + 5, by - 18), (bx + 5, by - 14))
    s.finish(color=(0, 0, 0), width=0.3, closePath=False)
    s.commit()


def test_control_valve_found_and_pipe_ends():
    doc, page = _page()
    _valve(page)
    hits = find_control_valves(page)
    assert len(hits) == 1 and hits[0].orientation == "horizontal"
    ends, dirs = symbol_pipe_ends(hits[0])
    assert ends == [(294.0, 300.0), (306.0, 300.0)] and dirs == [(-1, 0), (1, 0)]


def test_bowtie_without_actuator_is_not_a_control_valve():
    doc, page = _page()
    s = page.new_shape()
    s.draw_quad(pymupdf.Quad((294, 296), (306, 304), (294, 304), (306, 296)))
    s.finish(color=(0, 0, 0)); s.commit()
    assert find_control_valves(page) == []


def test_variable_area_meter_found():
    doc, page = _page()
    s = page.new_shape()
    s.draw_circle((400, 300), 4.5)
    s.finish(color=(0, 0, 0), width=0.3)
    # integral-valve triangle: two tangent lines meeting at an apex below
    s.draw_line((396.0, 302.0), (400, 309))
    s.draw_line((404.0, 302.0), (400, 309))
    s.finish(color=(0, 0, 0), width=0.3); s.commit()
    hits = find_variable_area_meters(page)
    assert len(hits) == 1 and hits[0].orientation == "vertical"


def test_inline_trace_needs_both_ends_to_agree():
    doc, page = _page()
    _valve(page)
    s = page.new_shape()
    s.draw_line((200, 300), (294, 300))
    s.draw_line((306, 300), (420, 300))
    s.finish(color=(0, 0, 0)); s.commit()
    index = SegmentIndex(page)
    hit = find_control_valves(page)[0]
    ends, dirs = symbol_pipe_ends(hit)
    left = TextBox("L0001/50/SS/ALL", 0.9, 220, 292, 280, 298)
    right = TextBox("L0001/50/SS/ALL", 0.9, 330, 292, 390, 298)
    other = TextBox("L0002/50/SS/ALL", 0.9, 330, 292, 390, 298)
    ok = trace_inline_symbol(index, ends, [], [left, right], directions=dirs)
    assert ok.line_numbers == ["L0001"]
    one = trace_inline_symbol(index, ends, [], [left], directions=dirs)
    assert one.line_numbers == [] and sorted(map(bool, one.per_end)) == [False, True]
    bad = trace_inline_symbol(index, ends, [], [left, other], directions=dirs)
    assert bad.line_numbers == []


def test_symbol_code_consistency():
    assert symbol_code_mismatch("CONTROL_VALVE_DIAPHRAGM", "LCV") is None
    assert symbol_code_mismatch("CONTROL_VALVE_DIAPHRAGM", "LT")
    assert symbol_code_mismatch("VARIABLE_AREA_METER_WITH_VALVE", "FI") is None
    assert symbol_code_mismatch("VARIABLE_AREA_METER_WITH_VALVE", "PI")
    assert symbol_code_mismatch("INSTRUMENT_BUBBLE", "PI") is None
