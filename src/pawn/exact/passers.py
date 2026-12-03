"""Passed-pawn *race* evaluation with proved verdicts.

This lets the solver decide many positions without searching below them.  It is
the only shortcut the fast solver relies on, and it is cross-validated against the
pure minimax oracle (see ``test_passers.py`` and the C++ ``--racecheck`` mode).

Definitions (side to move = "me"; I move on odd plies 1,3,5..., my k-th move is
ply 2k-1; the opponent moves on even plies, k-th move at ply 2k):

  * Fix a side (the *owner*) and suppose the owner's pawns never move, except
    for one pawn P that only advances along its file.  A square is *reachable*
    for the enemy if an enemy pawn can get to it by forward steps onto squares
    not held by the owner's pawns and by diagonal captures of the owner's pawns
    (plus, when the enemy is to move and holds an en-passant right, that one
    en-passant capture).  Blocking of enemy pawns by one another is ignored, so
    the reachable set can only be too large.
  * P is an **unstoppable passer** if no square ahead of it, on its own file or
    an adjacent file, is reachable for the enemy.  Then while the owner does
    nothing but advance P, no enemy pawn can ever stand in front of P or
    diagonally in front of it, so P is neither blocked nor captured and the
    owner promotes in exactly ``steps`` of its own moves.  (A friendly pawn
    ahead of P on its file is itself an unstoppable passer with fewer steps, so
    the per-side minimum is attained by a pawn whose file is clear.)
      a = min steps over MY  unstoppable passers   (INF if I have none)
      b = min steps over OPP unstoppable passers   (INF if none)
  * A **promotion lower bound** ignores all obstacles: the fewest moves a pawn
    could possibly need to reach the last rank (rank distance, minus one if it
    can still double from its start rank).
      cw = min lower bound over ALL my  pawns
      cb = min lower bound over ALL opp pawns

The earlier version of this module tested only for enemy pawns *currently* on
the three files ahead of P.  That is not sufficient: an enemy pawn two files
away can enter those files by capturing one of the owner's other pawns (White
a4, b6 against Black c7 with Black to move: 1...cxb6 2.a5 bxa5 and Black wins).
The reachability test closes that gap.

Theorems:

  (WIN)  if a <= cb:  return WIN
     I promote at ply 2a-1 by advancing my unstoppable passer every move.  It
     is never captured or blocked, so I always have a move and always have a
     pawn; the opponent can win only by promoting, which needs >= cb of its
     moves, i.e. not before ply 2*cb >= 2a > 2a-1.

  (LOSS) if b < cw:   return LOSS
     Symmetric: the opponent promotes at ply 2b.  I can win only by promoting,
     which needs >= cw of my moves, i.e. not before ply 2*cw-1 >= 2b+1 > 2b.

  otherwise: return None  (must search).

The two branches never conflict (a <= cb <= b and b < cw <= a is contradictory).

RULESET NOTE: the verdicts are exact only under the **loss-rule** (no legal
move = loss).  If the side without the passer runs out of moves before the
passer promotes, the loss rule scores that as a loss for it, consistent with
the verdict, whereas the draw rule scores it as a draw.  Under the draw-rule
the verdicts are therefore one-sided bounds (WIN means value >= 0, LOSS means
value <= 0); the Python fast solver does not use them there.
"""
from __future__ import annotations

from .refboard import WHITE, BLACK, bits

INF = 99

# _obstacle[color][sq] = squares ahead of `sq` in its file and the two adjacent
# files (an ENEMY pawn that can reach any of them stops the pawn).
_obstacle = [[0] * 64 for _ in range(2)]
for _color in (WHITE, BLACK):
    _step = 8 if _color == WHITE else -8
    for _sq in range(64):
        _f = _sq & 7
        _mask = 0
        for _adj in (0, -1, 1):
            _nf = _f + _adj
            if 0 <= _nf <= 7:
                _s = _sq + _step + _adj
                while 0 <= _s < 64:
                    _mask |= 1 << _s
                    _s += _step
        _obstacle[_color][_sq] = _mask


_FILE_A = 0x0101010101010101
_FILE_H = 0x8080808080808080
_ALL = (1 << 64) - 1


def enemy_reach(enemy: int, own: int, enemy_color: int, seed_extra: int = 0) -> int:
    """Over-approximate the squares ``enemy`` pawns can ever occupy while the
    pawns in ``own`` stay put (apart from one that only advances on its file).

    An enemy pawn steps forward onto squares not held by ``own`` and steps
    diagonally forward only onto a square held by ``own`` (a capture).
    ``seed_extra`` is the en-passant target square when the enemy is to move.
    """
    reach = enemy | seed_extra
    while True:
        if enemy_color == BLACK:
            push = reach >> 8
            cap = ((reach >> 9) & ~_FILE_H) | ((reach >> 7) & ~_FILE_A)
        else:
            push = (reach << 8) & _ALL
            cap = (((reach << 9) & ~_FILE_A) | ((reach << 7) & ~_FILE_H)) & _ALL
        new = reach | (push & ~own) | (cap & own)
        if new == reach:
            return reach
        reach = new


def _steps_lb(sq: int, color: int) -> int:
    """Promotion lower bound: fewest moves this pawn could need (double allowed)."""
    rank = sq >> 3
    if color == WHITE:
        dist = 7 - rank
        if rank == 1:  # can double from the start rank
            dist -= 1
    else:
        dist = rank
        if rank == 6:
            dist -= 1
    return dist


def _min_promo_lb(pawns: int, color: int) -> int:
    best = INF
    for sq in bits(pawns):
        s = _steps_lb(sq, color)
        if s < best:
            best = s
    return best


def _min_unstoppable_steps(pawns: int, danger: int, color: int, occ: int) -> int:
    """Min guaranteed moves-to-promote over this side's unstoppable passers.

    ``danger`` is the set of squares the enemy can reach (see ``enemy_reach``).
    """
    best = INF
    for sq in bits(pawns):
        if _obstacle[color][sq] & danger:
            continue  # an enemy pawn can get in front of it -> not unstoppable
        rank = sq >> 3
        if color == WHITE:
            dist = 7 - rank
            # Double only if genuinely on the start rank with both squares empty.
            if rank == 1 and not (occ & (1 << (sq + 8))) and not (occ & (1 << (sq + 16))):
                dist -= 1
        else:
            dist = rank
            if rank == 6 and not (occ & (1 << (sq - 8))) and not (occ & (1 << (sq - 16))):
                dist -= 1
        if dist < best:
            best = dist
    return best


def race_value(board):
    """Return WIN(+1)/LOSS(-1) if the passed-pawn race decides it, else None."""
    me = board.my_pawns()
    opp = board.opp_pawns()
    occ = board.wp | board.bp
    my_color = board.turn
    opp_color = BLACK if my_color == WHITE else WHITE

    a = _min_unstoppable_steps(me, enemy_reach(opp, me, opp_color), my_color, occ)
    cb = _min_promo_lb(opp, opp_color)
    if a <= cb:
        return 1

    # I move first, so an en-passant capture available to me now is a seed.
    ep = getattr(board, "ep_sq", None)
    seed = (1 << ep) if ep is not None and ep >= 0 else 0
    b = _min_unstoppable_steps(opp, enemy_reach(me, opp, my_color, seed), opp_color, occ)
    cw = _min_promo_lb(me, my_color)
    if b < cw:
        return -1

    return None
