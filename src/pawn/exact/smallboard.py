"""Plain minimax solver for the pawn game on a board of n files and K ranks.

Written from the rules alone, with no pruning, symmetry or race test, as an
independent check of the C++ solver's --ranks option.  White's pawns start on
the second rank and promote on rank K; Black's start on rank K-1 and promote on
the first.  A pawn on its starting rank may advance two squares if both are
empty, and the opponent may then capture it en passant (unless ``ep=False``).
The game ends when a pawn reaches its last rank (that side wins), when a side
has no pawns (it loses), or when the side to move has no legal move (it loses
under the loss rule; the game is drawn under the draw rule).

Squares are (file, rank) with ranks numbered 0..K-1.  Values are from the point
of view of the side to move: +1 win, 0 draw, -1 loss.
"""
from __future__ import annotations

import sys
from functools import lru_cache

WHITE, BLACK = 0, 1


def start_position(n: int, K: int):
    """Return (white, black, turn, ep) for n pawns per side on K ranks."""
    if not (1 <= n <= 8 and 4 <= K <= 8):
        raise ValueError("need 1 <= n <= 8 and 4 <= K <= 8")
    white = frozenset((f, 1) for f in range(n))
    black = frozenset((f, K - 2) for f in range(n))
    return white, black, WHITE, None


def moves(white, black, turn, ep, n, K, allow_ep=True):
    """Legal moves as (from, to, captured_square_or_None, is_double_step)."""
    me, opp = (white, black) if turn == WHITE else (black, white)
    d = 1 if turn == WHITE else -1
    start = 1 if turn == WHITE else K - 2
    occ = white | black
    out = []
    for (f, r) in me:
        one = (f, r + d)
        if 0 <= one[1] < K and one not in occ:
            out.append(((f, r), one, None, False))
            two = (f, r + 2 * d)
            if r == start and 0 <= two[1] < K and two not in occ:
                out.append(((f, r), two, None, True))
        for df in (-1, 1):
            t = (f + df, r + d)
            if 0 <= t[0] < n and t in opp:
                out.append(((f, r), t, t, False))
            if allow_ep and ep is not None and t == ep:
                out.append(((f, r), t, (t[0], r), False))
    return out


def solve(n: int, K: int, loss_rule: bool, allow_ep: bool = True) -> int:
    """Value of the starting position for White (+1, 0, -1)."""
    sys.setrecursionlimit(10000)

    @lru_cache(maxsize=None)
    def value(white, black, turn, ep):
        mv = moves(white, black, turn, ep, n, K, allow_ep)
        if not mv:
            return -1 if loss_rule else 0
        last = K - 1 if turn == WHITE else 0
        best = -2
        for frm, to, cap, dbl in mv:
            if to[1] == last:
                return 1
            me, opp = (white, black) if turn == WHITE else (black, white)
            me2 = (me - {frm}) | {to}
            opp2 = opp - {cap} if cap is not None else opp
            if not opp2:
                return 1
            nep = None
            if dbl:
                skipped = (frm[0], (frm[1] + to[1]) // 2)
                if any((to[0] + df, to[1]) in opp2 for df in (-1, 1)):
                    nep = skipped
            w2, b2 = (me2, opp2) if turn == WHITE else (opp2, me2)
            v = -value(frozenset(w2), frozenset(b2), 1 - turn, nep)
            if v > best:
                best = v
                if best == 1:
                    break
        return best

    w, b, t, ep = start_position(n, K)
    return value(w, b, t, ep)


if __name__ == "__main__":
    n, K, rule = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    print(solve(n, K, rule == "loss"))
