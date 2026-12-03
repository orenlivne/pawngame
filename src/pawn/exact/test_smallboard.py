"""Tests for boards with fewer ranks: the Python checker (smallboard.py) and the
C++ solver's --ranks option.

The checker is plain minimax written from the rules; the C++ solver uses the
race test, symmetry and the storage threshold.  Agreement of the two on every
small case, and the exhaustive race-test check on small boards, are the
evidence for the values reported for boards with fewer ranks.
"""
import os
import re
import subprocess

import pytest

from pawn.exact.smallboard import WHITE, BLACK, moves, solve, start_position

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CPP_SRC = os.path.join(REPO, "src", "cpp", "pawnsolver_par.cpp")
CPP_BIN = os.path.join(REPO, "src", "cpp", "pawnsolver_par")


# ------------------------------------------------------------ Python checker
def test_start_position_ranks():
    w, b, turn, ep = start_position(3, 5)
    assert w == {(0, 1), (1, 1), (2, 1)}
    assert b == {(0, 3), (1, 3), (2, 3)}
    assert turn == WHITE and ep is None


@pytest.mark.parametrize("n,K", [(0, 8), (9, 8), (3, 3), (3, 9)])
def test_start_position_rejects_bad_sizes(n, K):
    with pytest.raises(ValueError):
        start_position(n, K)


def test_double_step_reaches_promotion_on_four_ranks():
    # One white pawn on b2, nothing ahead: on four ranks b2-b4 is a touchdown.
    mv = moves(frozenset({(1, 1)}), frozenset({(0, 2)}), WHITE, None, 3, 4)
    assert ((1, 1), (1, 3), None, True) in mv


def test_black_double_step_from_its_starting_rank():
    mv = moves(frozenset({(0, 1)}), frozenset({(1, 4)}), BLACK, None, 2, 6)
    assert ((1, 4), (1, 2), None, True) in mv


def test_en_passant_capture_generated_and_disabled():
    # Six ranks: Black has just played c5-c3; White's b3 pawn may take on c4.
    w, b = frozenset({(1, 2)}), frozenset({(2, 2)})
    with_ep = moves(w, b, WHITE, (2, 3), 3, 6)
    assert ((1, 2), (2, 3), (2, 2), False) in with_ep
    without = moves(w, b, WHITE, (2, 3), 3, 6, allow_ep=False)
    assert all(m[1] != (2, 3) for m in without)


@pytest.mark.parametrize("n,rule,value", [
    (1, "loss", -1), (1, "draw", 0),
    (2, "loss", -1), (2, "draw", -1),
    (3, "loss", -1), (3, "draw", 0),
])
def test_eight_ranks_reproduce_known_values(n, rule, value):
    assert solve(n, 8, rule == "loss") == value


# ------------------------------------------------------------------ C++ core
@pytest.fixture(scope="module")
def cpp_bin():
    if not os.path.exists(CPP_BIN) or os.path.getmtime(CPP_BIN) < os.path.getmtime(CPP_SRC):
        r = subprocess.run(["clang++", "-O3", "-std=c++17", "-pthread", "-o", CPP_BIN, CPP_SRC],
                           capture_output=True, text=True)
        if r.returncode != 0:
            pytest.skip("clang++ build failed: %s" % r.stderr)
    return CPP_BIN


def _cpp_value(cpp_bin, n, K, rule, extra=()):
    out = subprocess.run([cpp_bin, str(n), rule, "--ranks=%d" % K, "--colorsym", "--threads=2"] + list(extra),
                         capture_output=True, text=True, check=True).stdout
    return int(re.search(r"value=(-?\d)", out).group(1))


CASES = [(n, K) for K in (4, 5, 6, 7) for n in (1, 2, 3)] + [(4, 4), (4, 5), (4, 6), (4, 7)]


@pytest.mark.parametrize("n,K", CASES)
@pytest.mark.parametrize("rule", ["loss", "draw"])
def test_cpp_matches_checker(cpp_bin, n, K, rule):
    assert _cpp_value(cpp_bin, n, K, rule) == solve(n, K, rule == "loss")


@pytest.mark.parametrize("n,K", [(3, 5), (3, 6), (4, 5)])
@pytest.mark.parametrize("rule", ["loss", "draw"])
def test_cpp_matches_checker_without_en_passant(cpp_bin, n, K, rule):
    assert _cpp_value(cpp_bin, n, K, rule, ["--noep"]) == solve(n, K, rule == "loss", allow_ep=False)


@pytest.mark.parametrize("n,K", [(3, 5), (4, 6)])
@pytest.mark.parametrize("rule", ["loss", "draw"])
def test_cpp_without_race_test_agrees(cpp_bin, n, K, rule):
    assert _cpp_value(cpp_bin, n, K, rule) == _cpp_value(cpp_bin, n, K, rule, ["--no-race", "--no-sym"])


@pytest.mark.parametrize("K", [4, 5, 6, 7])
@pytest.mark.parametrize("rule", ["loss", "draw"])
@pytest.mark.parametrize("extra", [[], ["--noep"], ["--pass"]])
def test_race_test_never_contradicted_on_small_boards(cpp_bin, K, rule, extra):
    out = subprocess.run([cpp_bin, "4", rule, "--ranks=%d" % K, "--colorsym", "--racecheck", "--bits=24"] + extra,
                         capture_output=True, text=True, check=True).stdout
    found = {m.group(1): int(m.group(2))
             for m in re.finditer(r"evaluator=(\w+)\s+decided=\d+ \([^)]*\) contradicted_by_search=(\d+)", out)}
    assert found["reach"] == 0 and found["triangle"] == 0


def test_en_passant_case_that_breaks_the_unguarded_test(cpp_bin):
    # Six ranks, White to move: Black's c-pawn has just made its double step to c3
    # and can be taken en passant.  Without the guard for K < 8 the race test
    # called this a loss for White; White wins (exhaustive check, K = 6, n = 4).
    out = subprocess.run([cpp_bin, "4", "loss", "--ranks=6", "--colorsym", "--racecheck", "--bits=24"],
                         capture_output=True, text=True, check=True).stdout
    assert "mismatch" not in out


def test_rejects_unsupported_rank_counts(cpp_bin):
    r = subprocess.run([cpp_bin, "3", "loss", "--ranks=3"], capture_output=True, text=True)
    assert r.returncode != 0


def test_eight_ranks_unchanged_by_option(cpp_bin):
    a = subprocess.run([cpp_bin, "5", "loss", "--colorsym", "--threads=1"], capture_output=True, text=True).stdout
    b = subprocess.run([cpp_bin, "5", "loss", "--colorsym", "--threads=1", "--ranks=8"], capture_output=True, text=True).stdout
    pick = lambda s: re.search(r"value=.*visits=\d+", s).group(0)
    assert pick(a) == pick(b)
