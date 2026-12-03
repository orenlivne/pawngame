"""Unit tests for the table generator of the revision (make_tables.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_tables as mt  # noqa: E402

SOLVE = """### SOLVE n=4 rule=loss minsub=16 --noep
n=4 rule=loss justify=left sym=1 colorsym=1 race=1 minsub=16 threads=18 value=1 (WHITE wins) stored=5676 (0.0GB) visits=68422 0.00s (39.3M/s)
optimal_first_moves: b2b4 c2c4
first_move_values: a2a3=-1 a2a4=-1 b2b3=-1 b2b4=+1 c2c3=-1 c2c4=+1 d2d3=-1 d2d4=-1
pv: b2b4 a7a5 b4a5 b7b5 a5a6 b5b4 a6a7 b4b3 a2b3 c7c5 a7a8
### SOLVE n=1 rule=draw minsub=16 
n=1 rule=draw justify=left sym=1 colorsym=1 race=1 minsub=16 threads=18 value=0 (DRAW) stored=0 (0.0GB) visits=6 0.00s (0.0M/s)
pv: a2a4 a7a5
"""


def test_parse_solves_keys_values_and_moves():
    s = mt.parse_solves(SOLVE)
    r = s[(4, "loss", "--noep")]
    assert r["value"] == 1 and r["stored"] == 5676 and r["visits"] == 68422 and r["minsub"] == 16
    assert r["optimal"] == ["b2b4", "c2c4"]
    assert ("b2b4", "+1") in r["first"] and ("a2a3", "-1") in r["first"] and len(r["first"]) == 8
    assert r["pv"][-1] == "a7a8"
    assert s[(1, "draw", "")]["value"] == 0


def test_parse_ablation_and_failure():
    text = ("[no race evaluator] n=7 rule=loss justify=left sym=1 colorsym=1 race=0 minsub=16 threads=18 "
            "value=1 (WHITE wins) stored=229367036 (3.7GB) visits=2539304624 49.70s (51.1M/s)\n"
            "n=7 rule=loss [none of the above] FAILED rc=3 (table of 2^31 entries, 34 GB, overflowed)\n")
    a = mt.parse_ablation(text)
    assert a[(7, "loss", "no race evaluator")] == {"stored": 229367036, "visits": 2539304624, "time": 49.70, "value": 1}
    assert a[(7, "loss", "none of the above")] is None


def test_parse_dtw():
    text = ("n=4 rule=loss dtw root: WHITE wins in 21 plies nodes=71396 stored=34883 0.0s\n"
            "dtwline root: b2b4 b7b5\n"
            "n=3 rule=draw dtw root: no forced win for either side within 62 plies\n")
    d = mt.parse_dtw(text)
    assert d[(4, "loss")]["plies"] == 21 and d[(4, "loss")]["winner"] == "WHITE"
    assert d[(4, "loss")]["line"] == ["b2b4", "b7b5"]
    assert d[(3, "draw")] is None


def test_parse_stockfish():
    assert mt.parse_stockfish("5 draw W theory=+0  W=95 D=5 L=0\n")[(5, "draw")] == ("W", 0, 95, 5, 0)


def test_line_san_endings():
    # n=1: 1.a4 a5 and White cannot move
    san, ending, plies = mt.line_san(1, ["a2a4", "a7a5"], True)
    assert san == "1.\\,a4 a5" and plies == 2 and ending == "White has no legal move and loses"
    assert mt.line_san(1, ["a2a4", "a7a5"], False)[1] == "White has no legal move: draw"
    # capture of the last pawn, en passant, and touchdown
    san, ending, _ = mt.line_san(2, "a2a4 a7a5 b2b4 a5b4 a4a5 b4b3 a5a6 b7a6".split(), True)
    assert ending == "Black wins, having captured the last White pawn" and "a\\cx{}b4" in san
    san, ending, _ = mt.line_san(4, "b2b4 a7a5 b4a5 b7b5 a5b6".split(), True)
    assert san.endswith("3.\\,a\\cx{}b6\\,e.p.") and ending == "line not played to the end"
    san, ending, _ = mt.line_san(4, "b2b4 a7a5 b4a5 b7b5 a5a6 b5b4 a6a7 b4b3 a2b3 c7c5 a7a8".split(), True)
    assert san.endswith("a8$\\ddagger$") and ending == "White wins by touchdown"


def test_formatting_helpers():
    assert mt.size(0) == "---" and mt.size(2) == "$<$1\\,KB"
    assert mt.size(68970752) == "1.1\\,GB"
    assert mt.secs(0.001) == "$<0.01$" and mt.secs(16.31) == "16.3" and mt.secs(218.5) == "218"
    assert mt.first_san(4, "b2b4") == "b4"


# ----------------------------------------------------- boards with fewer ranks
SMALL = """### SMALL K=7 n=8 rule=loss start 2026-12-03 15:21:14
board ranks=7
n=8 rule=loss justify=left sym=1 colorsym=1 race=1 minsub=16 threads=24 value=1 (WHITE wins) stored=49766721 (0.8GB) visits=582141469 31.68s (18.4M/s)
optimal_first_moves: a2a4 b2b4
first_move_values: a2a3=-1 a2a4=+1 b2b3=-1 b2b4=+1
### SMALL K=7 n=8 rule=loss exit=0 end 2026-12-03 15:21:58
### SMALL K=7 n=8 rule=draw start 2026-12-03 15:21:58
board ranks=7
n=8 rule=draw justify=left sym=1 colorsym=1 race=1 minsub=16 threads=24 value=0 (DRAW) stored=221032741 (3.5GB) visits=2546424749 158.66s (16.0M/s)
first_move_values: a2a3=0 b2b3=-1 g2g3=-1
### SMALL K=7 n=8 rule=draw exit=0 end 2026-12-03 15:24:51
"""

RC = """### RACECHECK K=5 n=5 rule=loss --noep
board ranks=5
n=5 rule=loss racecheck positions=39775
  evaluator=reach    decided=100 (1.00%) contradicted_by_search=0
  evaluator=triangle decided=90 (0.90%) contradicted_by_search=0
  evaluator=cone     decided=120 (1.20%) contradicted_by_search=3
"""


def test_parse_small_values_and_first_moves():
    sm = mt.parse_small(SMALL)
    assert sm[(7, 8, "loss")]["value"] == 1 and sm[(7, 8, "loss")]["nodes"] == 582141469
    assert sm[(7, 8, "draw")]["states"] == 221032741 and sm[(7, 8, "draw")]["time"] == 158.66
    assert ("b2b4", "+1") in sm[(7, 8, "loss")]["first"]


def test_small_text_names_largest_solve_and_first_moves():
    t = mt.small_text(mt.parse_small(SMALL))
    assert "$K=7$ and $n=8$ under the draw rule" in t
    assert "$a4$, $b4$" in t and "$b3$ and $g3$" in t


def test_tab_small_has_eight_rank_rows_from_main_results():
    sm = mt.parse_small(SMALL)
    S = {(n, rule, ""): {"value": v} for n in range(1, 9) for rule, v in (("loss", 1), ("draw", 0))}
    tex = mt.tab_small(sm, S)
    assert "\\label{tab:small}" in tex
    row8 = [l for l in tex.splitlines() if l.startswith("8 & ")][0]
    assert row8.count("W/D") == 8
    row7 = [l for l in tex.splitlines() if l.startswith("7 & ")][0]
    assert row7.split(" & ")[-1].startswith("W/D")
    assert "?" in tex  # boards not in SMALL are marked as missing, not invented


def test_parse_racecheck_small_and_verify_rejects_contradictions():
    r = mt.parse_racecheck_small(RC)
    key = (5, 5, "loss", "--noep")
    assert r[key] == {"positions": 39775, "reach": 0, "triangle": 0, "cone": 3}
    bad = {key: {"reach": 1, "triangle": 0}}
    try:
        mt.small_verify(bad, {})
    except AssertionError:
        pass
    else:
        raise AssertionError("small_verify accepted a contradicted race check")


def test_first_san_k():
    assert mt.first_san_k(8, 7, "b2b4") == "b4"
    assert mt.first_san_k(8, 4, "a2b3") == "a\\cx{}b3"


def test_dtw_note_reports_unfinished_and_missing_cases(monkeypatch):
    S = {(8, "loss", ""): {"value": 1}, (8, "draw", ""): {"value": 1}, (7, "draw", ""): {"value": 0}}
    monkeypatch.setattr(mt, "dtw_bound", lambda n, rule: 32 if (n, rule) == (8, "loss") else None)
    note = mt.dtw_note({}, S)
    assert "within 32 plies, so the depth to win is at least 33" in note
    assert "The case $n=8$ under the draw rule was not computed." in note
    assert "n=7" not in note  # drawn games have no depth to win
    assert mt.dtw_note({(8, "loss"): {"winner": "white", "plies": 35}, (8, "draw"): {"winner": "white", "plies": 40}}, S) == ""
