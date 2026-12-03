"""Tests for the passed-pawn race evaluator (passers.py and the C++ core).

The evaluator's verdicts are claimed to be theorems, so they are compared with
plain minimax (ReferenceSolver, which uses only the rules) on hand-picked
positions, on random positions, and -- through the C++ ``--racecheck`` mode -- on
every position reachable from the start for small n.
"""
import os
import random
import re
import subprocess

import pytest

from pawn.exact.refboard import RefBoard, WHITE, BLACK
from pawn.exact.refsolver import ReferenceSolver
from pawn.exact.passers import race_value, enemy_reach

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CPP_SRC = os.path.join(REPO, "src", "cpp", "pawnsolver_par.cpp")
CPP_BIN = os.path.join(REPO, "src", "cpp", "pawnsolver_par")

# Reviewer's counterexample to the pre-revision test: White a4, b6; Black c7.
COUNTER = "8/2p5/1P6/8/P7/8/8/8 %s - - 0 1"


def _sq(name):
    return "abcdefgh".index(name[0]) + 8 * (int(name[1]) - 1)


def test_enemy_reach_follows_capture_chain():
    # Black c7 can capture b6 and then stand on the b-file below it.
    own = (1 << _sq("a4")) | (1 << _sq("b6"))
    reach = enemy_reach(1 << _sq("c7"), own, BLACK)
    for name in ("c7", "c6", "c1", "b6", "b5", "b1"):
        assert reach & (1 << _sq(name)), name
    # ... and from b5 it attacks a4; but it cannot reach the a-file without that capture
    assert reach & (1 << _sq("a4"))
    assert not reach & (1 << _sq("a5"))
    assert not reach & (1 << _sq("d6"))


def test_enemy_reach_without_victims_stays_on_file():
    reach = enemy_reach(1 << _sq("c7"), 1 << _sq("a4"), BLACK)
    assert reach == sum(1 << _sq("c%d" % r) for r in range(1, 8))


def test_enemy_reach_push_blocked_by_static_pawn():
    # A White pawn on c5 stops the c7 pawn at c6.
    reach = enemy_reach(1 << _sq("c7"), 1 << _sq("c5"), BLACK)
    assert reach == (1 << _sq("c7")) | (1 << _sq("c6"))


def test_enemy_reach_white_direction_and_ep_seed():
    reach = enemy_reach(1 << _sq("b5"), 0, WHITE, seed_extra=1 << _sq("c6"))
    assert reach & (1 << _sq("c7")) and reach & (1 << _sq("b8"))
    assert not reach & (1 << _sq("b4"))


@pytest.mark.parametrize("stm,expected", [("w", 1), ("b", 1)])
def test_reviewer_counterexample_true_value(stm, expected):
    """Either side to move wins this position (plain minimax)."""
    board = RefBoard.from_fen(COUNTER % stm)
    assert ReferenceSolver(stalemate_is_loss=True).value(board) == expected


def test_reviewer_counterexample_not_misjudged():
    """Black to move: a4 is not unstoppable (1...cxb6 2.a5 bxa5), so the
    evaluator must not call the position lost for Black."""
    assert race_value(RefBoard.from_fen(COUNTER % "b")) != -1
    # White to move does have a decided race through the b-pawn? b6 is attacked
    # by c7, so no verdict may rest on it being a passer; whatever is returned
    # must agree with minimax.
    rv = race_value(RefBoard.from_fen(COUNTER % "w"))
    assert rv in (None, 1)


def test_clear_passer_still_decided():
    # White b4 with no Black pawn able to reach files a-c; Black g7 needs 5 moves.
    board = RefBoard.from_fen("8/6p1/8/8/1P6/8/8/8 w - - 0 1")
    assert race_value(board) == 1
    board = RefBoard.from_fen("8/6p1/8/8/1P6/8/8/8 b - - 0 1")
    assert race_value(board) == -1


def _random_position(rng, max_pawns):
    squares = list(range(8, 56))
    rng.shuffle(squares)
    nw, nb = rng.randint(1, max_pawns), rng.randint(1, max_pawns)
    wp = sum(1 << s for s in squares[:nw])
    bp = sum(1 << s for s in squares[nw:nw + nb])
    return RefBoard(wp, bp, rng.choice([WHITE, BLACK]), None)


def _decided_by_rules(board):
    """True if the solver would not consult the evaluator at this node."""
    if board.my_pawns() == 0 or board.opp_pawns() == 0:
        return True
    moves = board.legal_moves()
    return not moves or any(RefBoard.is_touchdown(m) for m in moves)


@pytest.mark.parametrize("stalemate_is_loss", [True, False])
def test_race_value_agrees_with_minimax_on_random_positions(stalemate_is_loss):
    rng = random.Random(2026)
    oracle = ReferenceSolver(stalemate_is_loss=stalemate_is_loss)
    decided = 0
    for _ in range(4000):
        board = _random_position(rng, 4)
        if _decided_by_rules(board):
            continue
        rv = race_value(board)
        if rv is None:
            continue
        decided += 1
        truth = oracle.value(board)
        if stalemate_is_loss:
            assert truth == rv, board.fen()
        elif rv == 1:
            assert truth >= 0, board.fen()
        else:
            assert truth <= 0, board.fen()
    assert decided > 500


# ------------------------------------------------------------------ C++ core
@pytest.fixture(scope="module")
def cpp_bin():
    if not os.path.exists(CPP_BIN) or os.path.getmtime(CPP_BIN) < os.path.getmtime(CPP_SRC):
        r = subprocess.run(["clang++", "-O3", "-std=c++17", "-pthread", "-o", CPP_BIN, CPP_SRC],
                           capture_output=True, text=True)
        if r.returncode != 0:
            pytest.skip("clang++ build failed: %s" % r.stderr)
    return CPP_BIN


def _contradictions(out):
    return {m.group(1): int(m.group(2))
            for m in re.finditer(r"evaluator=(\w+)\s+decided=\d+ \([^)]*\) contradicted_by_search=(\d+)", out)}


@pytest.mark.parametrize("n", [2, 3, 4])
@pytest.mark.parametrize("rule", ["loss", "draw"])
@pytest.mark.parametrize("extra", [[], ["--pass"], ["--noep"]])
def test_cpp_racecheck_all_reachable_positions(cpp_bin, n, rule, extra):
    """The corrected evaluator (reach) and the coarser triangle test are never
    contradicted by search without the evaluator, on any reachable position."""
    out = subprocess.run([cpp_bin, str(n), rule, "--colorsym", "--racecheck", "--bits=22"] + extra,
                         capture_output=True, text=True, timeout=300).stdout
    got = _contradictions(out)
    assert got["reach"] == 0 and got["triangle"] == 0, out


def test_cpp_racecheck_detects_the_pre_revision_flaw(cpp_bin):
    """The three-file (cone) test of the submitted manuscript is contradicted on
    reachable positions of the four-pawn game; this pins the reason for the fix."""
    out = subprocess.run([cpp_bin, "4", "loss", "--colorsym", "--racecheck", "--bits=22"],
                         capture_output=True, text=True, timeout=300).stdout
    assert _contradictions(out)["cone"] > 0, out


@pytest.mark.parametrize("rule", ["loss", "draw"])
def test_cpp_racefuzz_random_positions(cpp_bin, rule):
    out = subprocess.run([cpp_bin, "4", rule, "--racefuzz=200000", "--bits=24"],
                         capture_output=True, text=True, timeout=300).stdout
    got = _contradictions(out)
    assert got["reach"] == 0 and got["triangle"] == 0, out


def _eval(cpp_bin, fen, flags):
    out = subprocess.run([cpp_bin, "1", "loss", "--serve"] + flags, input="eval %s\nquit\n" % fen,
                         capture_output=True, text=True, timeout=60).stdout
    return int(out.strip().splitlines()[-1])


@pytest.mark.parametrize("stm", ["w", "b"])
def test_cpp_counterexample(cpp_bin, stm):
    fen = COUNTER % stm
    assert _eval(cpp_bin, fen, []) == _eval(cpp_bin, fen, ["--no-race"]) == 1
