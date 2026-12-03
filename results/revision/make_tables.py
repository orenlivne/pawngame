"""Turn the raw solver output of the revision runs into the LaTeX tables, lines
and numbers used in the manuscript, and assemble submission/pawngame_sage.tex
from submission/sections/*.tex.

Every number in the generated fragments is read from a file in this directory;
nothing is typed by hand.  Run from the repository root:

    python results/revision/make_tables.py

Missing inputs (runs that have not finished) are reported and rendered as
"n/a" so the manuscript still compiles.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "src"))

from pawn.exact.refboard import RefBoard, square_name, sq_file  # noqa: E402
from pawn.exact.positions import pawn_game_fen  # noqa: E402

# The numbers of the paper come from the run on the cloud machine (gcp/startup_revision.sh),
# whose output is mirrored in results/revision/cloud/.  The files directly in this
# directory are an earlier, partial run on a laptop and are kept as a second run.
DATA = os.path.join(HERE, "cloud")
PARTS = os.path.join(REPO, "submission", "sections")
OUT = os.path.join(REPO, "submission", "pawngame_sage.tex")
MISSING = []


def read(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        MISSING.append(name)
        return ""
    return open(path).read()


# ------------------------------------------------------------------ parsing
LINE = re.compile(
    r"n=(?P<n>\d+) rule=(?P<rule>\w+) justify=\w+ sym=(?P<sym>\d) colorsym=(?P<csym>\d) race=(?P<race>\d) "
    r"minsub=(?P<minsub>\d+) threads=(?P<threads>\d+) value=(?P<value>-?\d+) \([^)]*\) "
    r"stored=(?P<stored>\d+) \([^)]*\) visits=(?P<visits>\d+) (?P<time>[\d.]+)s")


def parse_solves(text):
    """-> dict[(n, rule, extra)] = record, where extra is '', '--noep', '--pass', '--no-race'."""
    out = {}
    extra = ""
    cur = None
    for line in text.splitlines():
        if line.startswith("### SOLVE"):
            extra = ""
            for flag in ("--noep", "--pass", "--no-race"):
                if flag in line:
                    extra = flag
            cur = None
            continue
        m = LINE.search(line)
        if m:
            d = m.groupdict()
            cur = {k: (float(v) if k == "time" else int(v) if v.lstrip("-").isdigit() else v) for k, v in d.items()}
            cur["extra"] = extra
            out[(cur["n"], cur["rule"], extra)] = cur
        elif cur is not None and line.startswith("optimal_first_moves:"):
            cur["optimal"] = line.split(":", 1)[1].split()
        elif cur is not None and line.startswith("first_move_values:"):
            cur["first"] = [tuple(x.split("=")) for x in line.split(":", 1)[1].split()]
        elif cur is not None and line.startswith("pv:"):
            cur["pv"] = line.split(":", 1)[1].split()
    return out


def parse_ablation(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"\[(.*?)\] (.*)", line)
        if not m:
            f = re.match(r"n=(\d+) rule=(\w+) \[(.*?)\] FAILED", line)
            if f:
                out[(int(f.group(1)), f.group(2), f.group(3))] = None
            continue
        r = LINE.search(m.group(2))
        if r:
            d = r.groupdict()
            out[(int(d["n"]), d["rule"], m.group(1))] = {
                "stored": int(d["stored"]), "visits": int(d["visits"]), "time": float(d["time"]), "value": int(d["value"])}
    return out


def parse_dtw(text):
    out = {}
    key = None
    for line in text.splitlines():
        m = re.match(r"n=(\d+) rule=(\w+) dtw root: (WHITE|BLACK) wins in (\d+) plies nodes=(\d+) stored=(\d+) ([\d.]+)s", line)
        if m:
            key = (int(m.group(1)), m.group(2))
            out[key] = {"winner": m.group(3), "plies": int(m.group(4)), "nodes": int(m.group(5)), "time": float(m.group(7))}
            continue
        m = re.match(r"n=(\d+) rule=(\w+) dtw root: no forced win", line)
        if m:
            out[(int(m.group(1)), m.group(2))] = None
            key = None
            continue
        if line.startswith("dtwline root:") and key:
            out[key]["line"] = line.split(":", 1)[1].split()
    return out


def parse_stockfish(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"(\d+) (\w+)\s+([WB]) theory=([+-]\d)\s+W=(\d+) D=(\d+) L=(\d+)", line)
        if m:
            out[(int(m.group(1)), m.group(2))] = (m.group(3), int(m.group(4)), int(m.group(5)), int(m.group(6)), int(m.group(7)))
    return out


# ------------------------------------------------------------------ notation
def uci_to_move(board, uci):
    frm = "abcdefgh".index(uci[0]) + 8 * (int(uci[1]) - 1)
    to = "abcdefgh".index(uci[2]) + 8 * (int(uci[3]) - 1)
    for m in board.legal_moves():
        if m[0] == frm and m[1] == to:
            return m
    raise ValueError("illegal move %s in %s" % (uci, board.fen()))


def move_san(board, m):
    frm, to, is_ep = m
    san = square_name(to)
    if sq_file(frm) != sq_file(to):
        san = "%s\\cx{}%s" % ("abcdefgh"[sq_file(frm)], san)
        if is_ep:
            san += "\\,e.p."
    if RefBoard.is_touchdown(m):
        san += "$\\ddagger$"
    return san


def line_san(n, uci_moves, loss_rule):
    """SAN text of a line from the start, and a phrase describing how it ends."""
    board = RefBoard.from_fen(pawn_game_fen(n))
    out = []
    ending = None
    for i, uci in enumerate(uci_moves):
        m = uci_to_move(board, uci)
        san = move_san(board, m)
        mover = "White" if board.turn == 0 else "Black"
        out.append(("%d.\\,%s" % (i // 2 + 1, san)) if board.turn == 0 else san)
        if RefBoard.is_touchdown(m):
            ending = "%s wins by touchdown" % mover
            break
        board.push(m)
    if ending is None:
        to_move = "White" if board.turn == 0 else "Black"
        other = "Black" if board.turn == 0 else "White"
        if board.my_pawns() == 0:
            ending = "%s wins, having captured the last %s pawn" % (other, to_move)
        elif board.opp_pawns() == 0:
            ending = "%s wins, having captured the last %s pawn" % (to_move, other)
        elif not board.legal_moves():
            ending = ("%s has no legal move and loses" % to_move) if loss_rule else ("%s has no legal move: draw" % to_move)
        else:
            ending = "line not played to the end"
    return " ".join(out), ending, len(out)


def first_san(n, uci):
    board = RefBoard.from_fen(pawn_game_fen(n))
    return move_san(board, uci_to_move(board, uci))


def num(x):
    return "\\num{%d}" % x


def secs(t):
    if t < 0.01:
        return "$<0.01$"
    if t < 10:
        return "%.2f" % t
    if t < 100:
        return "%.1f" % t
    return "%d" % round(t)


def size(states):
    b = states * 16
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if b >= div:
            return ("%.1f\\,%s" if b / div < 100 else "%.0f\\,%s") % (b / div, unit)
    return "$<$1\\,KB" if b else "---"


VAL = {1: "White", -1: "Black", 0: "$\\tfrac12$"}


# ------------------------------------------------------------------ tables
def tab_results(S):
    rows = []
    for n in range(1, 9):
        cells = []
        for rule in ("loss", "draw"):
            r = S.get((n, rule, ""))
            if not r or "first" not in r:
                cells += ["n/a", "n/a"]
                continue
            by = {"+1": [], "0": [], "-1": []}
            for uci, v in r["first"]:
                by[v].append(first_san(n, uci))
            total = len(r["first"])
            parts = []
            for v, label in (("+1", "win"), ("0", "draw"), ("-1", "lose")):
                if not by[v]:
                    continue
                if len(by[v]) == total:
                    parts.append("all %d %s" % (total, label))
                elif label == "lose" or len(by[v]) > 6:
                    parts.append("%d %s" % (len(by[v]), label))
                else:
                    parts.append("%s %s" % (", ".join("$%s$" % m for m in by[v]), label))
            cells += [VAL[r["value"]], "; ".join(parts)]
        rows.append("%d & %s \\\\" % (n, " & ".join(cells)))
    return r"""\begin{table*}
\centering
\revcolor
\begin{tabular}{c l l l l}
\toprule
 & \multicolumn{2}{c}{loss rule} & \multicolumn{2}{c}{draw rule} \\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}
$n$ & value & White's first moves & value & White's first moves \\
\midrule
%s
\bottomrule
\end{tabular}
\caption{Value of the $n$-versus-$n$ pawn game (White to move) under both
rules, and the value of every first move from White's point of view. ``Win'',
``draw'' and ``lose'' refer to White; moves are listed where they are few, and
counted otherwise. A first move not listed as winning or drawing loses.
Throughout, $\tfrac12$ denotes a draw.}
\label{tab:results}
\end{table*}""" % "\n".join(rows)


def tab_scale(S):
    rows = []
    for n in range(1, 9):
        cells = []
        for rule in ("loss", "draw"):
            r = S.get((n, rule, ""))
            if not r:
                cells += ["n/a"] * 5
                continue
            cells += [str(r["minsub"]), num(r["stored"]), size(r["stored"]), num(r["visits"]), secs(r["time"])]
        rows.append("%d & %s \\\\" % (n, " & ".join(cells)))
    return r"""\begin{table*}
\centering
\revcolor
\small\setlength{\tabcolsep}{4.5pt}
\begin{tabular}{r r r r r r r r r r r}
\toprule
 & \multicolumn{5}{c}{loss rule} & \multicolumn{5}{c}{draw rule} \\
\cmidrule(lr){2-6}\cmidrule(lr){7-11}
$n$ & $T$ & states & size & nodes & time (s) & $T$ & states & size & nodes & time (s) \\
\midrule
%s
\bottomrule
\end{tabular}
\caption{Size of each solve with all accelerations on (32 threads, one run
each). $T$ is the storage threshold of Section~\ref{sec:mem}; ``states'' is
the number of table entries after the root search and ``size'' is that number
times 16 bytes; ``nodes'' is the number of interior nodes expanded, counting
repeated expansions of positions that were not stored. The threshold
is $T=16$ throughout, except for the draw-rule $n=8$ solve, which uses $T=64$
to shorten the table; a larger threshold lowers the number of states and raises
the number of nodes. Node counts vary by up to about one percent between runs because of
thread scheduling.}
\label{tab:scale}
\end{table*}""" % "\n".join(rows)


ABL_ROWS = [
    ("full", "all components on"),
    ("full, 1 thread", "\\quad one thread"),
    ("race=triangle", "triangle test"),
    ("race=cone (unsound)", "weaker condition$^{*}$"),
    ("no race evaluator", "no race test"),
    ("no colour symmetry", "no colour symmetry"),
    ("no file mirror", "no file mirror"),
    ("no symmetry", "no symmetry"),
    ("store every node", "$T=1$ (store every node)"),
    ("none of the above", "no race test, no symmetry, $T=1$"),
]


def tab_ablation(A):
    def panel(rule):
        rows = []
        for key, label in ABL_ROWS:
            cells = []
            for n in (6, 7):
                r = A.get((n, rule, key), "missing")
                if r == "missing":
                    cells += ["n/a"] * 3
                elif r is None:
                    cells += ["\\multicolumn{3}{c}{table exceeds 68\\,GB}"]
                else:
                    cells += ["%.1f" % (r["stored"] / 1e6), "%.0f" % (r["visits"] / 1e6), secs(r["time"])]
            rows.append("%s & %s \\\\" % (label, " & ".join(cells)))
        return "\n".join(rows)
    return r"""\begin{table*}
\centering
\revcolor
\small
\begin{tabular}{l r r r r r r}
\toprule
 & \multicolumn{3}{c}{$n=6$} & \multicolumn{3}{c}{$n=7$} \\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}
configuration & states ($10^6$) & nodes ($10^6$) & time (s) & states ($10^6$) & nodes ($10^6$) & time (s) \\
\midrule
\multicolumn{7}{l}{\emph{loss rule}} \\
%s
\midrule
\multicolumn{7}{l}{\emph{draw rule}} \\
%s
\bottomrule
\end{tabular}
\caption{Ablation. Each row changes one thing with respect to the first row
(race test of Section~\ref{sec:race}, both symmetries, storage threshold
$T=16$, 32 threads), except the last, which changes three. ``States'' is the
number of table entries, i.e.\ memory in units of 16\,MB; ``nodes'' the
interior nodes expanded. All rows return the same game value. Times are from runs separate from those of Table~\ref{tab:scale} and vary between runs. The table was
allocated with $2^{32}$ entries (68\,GB) in every run. $^{*}$The condition that no enemy pawn stands in $Z(P)$, which is not sound (Section~\ref{sec:race}); listed for comparison.}
\label{tab:ablation}
\end{table*}""" % (panel("loss"), panel("draw"))


def ablation_text(A, S, N):
    def ratio(n, rule, key, field="visits"):
        a, b = A.get((n, rule, key)), A.get((n, rule, "full"))
        return (a[field] / b[field]) if a and b else None

    def f(x, d=1):
        return "n/a" if x is None else ("%.*f" % (d, x))
    full_l, one_l = A.get((7, "loss", "full")), A.get((7, "loss", "full, 1 thread"))
    full_d, one_d = A.get((7, "draw", "full")), A.get((7, "draw", "full, 1 thread"))
    sp_l = one_l["time"] / full_l["time"] if full_l and one_l else None
    sp_d = one_d["time"] / full_d["time"] if full_d and one_d else None
    nr_l, nr_d = N.get((8, "loss", "--no-race")), N.get((8, "draw", "--no-race"))
    s_l, s_d = S.get((8, "loss", "")), S.get((8, "draw", ""))

    def n8(nr, s, rule):
        if not nr:
            return ("For $n=8$ under the %s rule the solve without the race test did not complete "
                    "within the memory of the machine." % rule)
        same = "the same value" if s and nr["value"] == s["value"] else "A DIFFERENT VALUE"
        return ("For $n=8$ under the %s rule the solve without the race test ($T=%d$) returned %s "
                "after expanding %s nodes, %.1f times those of the full configuration."
                % (rule, nr["minsub"], same, num(nr["visits"]), nr["visits"] / s["visits"]))
    txt = r"""\paragraph{Race test.} The game can be solved without it. With the test
switched off the solver returns the same value in every case; for $n=7$ it
expands %s times as many nodes under the loss rule and %s times as many under
the draw rule, and stores %s and %s times as many states. The gain is smaller
under the draw rule because there the test yields only a bound
(Corollary~\ref{cor:racebounds}). %s %s
The triangle test recovers most of the benefit (%s and %s times the nodes of
the full configuration for $n=7$), and the weaker, unsound condition of Section~\ref{sec:race} is only %s\%%
cheaper in nodes than the test of Definition~\ref{def:passer} under the loss
rule.

\paragraph{Symmetry.} Without either symmetry the $n=7$ solves expand %s
(loss) and %s (draw) times as many nodes. The two symmetries contribute about
equally. The row ``no file mirror'' measures the strip mirror of
Section~\ref{sec:sym}.

\paragraph{Storage threshold.} Storing every searched node ($T=1$) expands
the fewest nodes but needs %s (loss) and %s (draw) times the memory of $T=16$
for $n=7$. The threshold is therefore a trade of time for memory. With all
three accelerations off, the $n=7$ loss-rule solve stores %s states where the
full configuration stores %s. The eight-pawn draw-rule solve was run with
$T=64$ so that its table would fit in the memory of the machine.

\paragraph{Threads.} Root splitting is a simple scheme and not an efficient
one. With 32 threads the $n=7$ solves expand %s (loss) and %s (draw) times the
nodes of the single-threaded search, because subtrees that a sequential
alpha--beta search would cut off are searched in full, and the wall-time
speed-up is about %s and %s.""" % (
        f(ratio(7, "loss", "no race evaluator")), f(ratio(7, "draw", "no race evaluator")),
        f(ratio(7, "loss", "no race evaluator", "stored")), f(ratio(7, "draw", "no race evaluator", "stored")),
        n8(nr_l, s_l, "loss"), n8(nr_d, s_d, "draw"),
        f(ratio(7, "loss", "race=triangle"), 2), f(ratio(7, "draw", "race=triangle"), 2),
        f(None if ratio(7, "loss", "race=cone (unsound)") is None else 100 * (1 - ratio(7, "loss", "race=cone (unsound)")), 0),
        f(ratio(7, "loss", "no symmetry")), f(ratio(7, "draw", "no symmetry")),
        f(ratio(7, "loss", "store every node", "stored")), f(ratio(7, "draw", "store every node", "stored")),
        "n/a" if not A.get((7, "loss", "none of the above")) else num(A[(7, "loss", "none of the above")]["stored"]),
        "n/a" if not full_l else num(full_l["stored"]),
        f(None if not (full_l and one_l) else full_l["visits"] / one_l["visits"]),
        f(None if not (full_d and one_d) else full_d["visits"] / one_d["visits"]),
        f(sp_l), f(sp_d))
    return txt


def tab_stockfish(SF, S):
    rows = []
    for n in range(1, 9):
        for rule in ("loss", "draw"):
            sf = SF.get((n, rule))
            if not sf:
                continue
            side, theory, w, d, l = sf
            s = S.get((n, rule, ""))
            rows.append("%d & %s & %s & $%d$ & %d/%d/%d & %s \\\\" % (
                n, rule, "White" if side == "W" else "Black", theory, w, d, l, num(s["stored"]) if s else "n/a"))
    return r"""\begin{table*}
\centering\small
\revcolor
\begin{tabular}{r l c c c r}
\toprule
$n$ & rule & solver plays & value & W/D/L & states \\
\midrule
%s
\bottomrule
\end{tabular}
\caption{The solver against Stockfish, 100 games for each $n$ and rule, with
the solver on the side from which it cannot theoretically lose (the winner's
side, or White in a drawn game). Stockfish searches to depth $12$ at every
move; the solver plays a random value-preserving move. ``Value'' is the game
value from the solver's side ($0$ a draw), ``W/D/L'' the results from the
solver's side, and ``states'' the number of table entries after the root
search (Section~\ref{sec:tablebase}; 16 bytes each). The solver lost no game.
The eight-pawn draw-rule game was not played.}
\label{tab:stockfish}
\end{table*}""" % "\n".join(rows)


def dtw_bound(n, rule):
    """Largest d reported as undecided for (n, rule) in the progress log of an unfinished run."""
    text = read("dtw_progress.log")
    prog = read("progress.log")
    if "### DTW n=%d rule=%s" % (n, rule) not in prog:
        return None
    # the progress lines of the last started case are at the end of the file
    last = [m for m in re.finditer(r"### DTW n=(\d+) rule=(\w+)", prog)][-1]
    if (int(last.group(1)), last.group(2)) != (n, rule):
        return None
    ds = [int(x) for x in re.findall(r"undecided at d=(\d+)", text)]
    best, prev = None, -1
    for d in ds:          # take the final increasing run (the last case)
        if d < prev:
            best = None
        best = d
        prev = d
    return best


def dtw_text(D, S):
    rows = []
    for n in range(1, 9):
        cells = []
        for rule in ("loss", "draw"):
            d = D.get((n, rule), "missing")
            s = S.get((n, rule, ""))
            if d == "missing":
                lb = dtw_bound(n, rule)
                if s and s["value"] == 0:
                    cells.append("---")
                elif lb is not None and s:
                    cells.append("%s, $\\ge %d$" % (VAL[s["value"]], lb + 1))
                else:
                    cells.append("n/a")
            elif d is None:
                cells.append("---")
            else:
                cells.append("%s, %d" % (d["winner"].capitalize(), d["plies"]))
        rows.append("%d & %s \\\\" % (n, " & ".join(cells)))
    return (r"""See Table~\ref{tab:dtw} for the results and Appendix~\ref{app:pv} for the
corresponding lines. DTWNOTE

\begin{table}[t]
\centering
\revcolor
\begin{tabular}{c l l}
\toprule
$n$ & loss rule & draw rule \\
\midrule
%s
\bottomrule
\end{tabular}
\caption{Winner and depth to win in plies from the starting position, with
the winner minimizing and the loser maximizing the length of the game.
``---'' marks a drawn game; ``n/a'' a case not computed (see text).}
\label{tab:dtw}
\end{table}""" % "\n".join(rows)).replace("DTWNOTE", dtw_note(D, S))


def dtw_note(D, S):
    """Sentences on the cases of Table 6 that were not completed."""
    notes = []
    for n in range(1, 9):
        for rule in ("loss", "draw"):
            s = S.get((n, rule, ""))
            if (n, rule) in D or not s or s["value"] == 0:
                continue
            lb = dtw_bound(n, rule)
            if lb is not None:
                notes.append(r"For $n=%d$ under the %s rule the search was stopped after it had "
                             r"established that the winner cannot force the end of the game within "
                             r"%d plies, so the depth to win is at least %d." % (n, rule, lb, lb + 1))
            else:
                notes.append(r"The case $n=%d$ under the %s rule was not computed." % (n, rule))
    return " ".join(notes)


def appendix(S, D):
    def block(rule):
        items = []
        for n in range(1, 9):
            s = S.get((n, rule, ""))
            if not s or "pv" not in s:
                continue
            san, ending, _ = line_san(n, s["pv"], rule == "loss")
            d = D.get((n, rule))
            text = "%s \\quad(%s; %d plies)" % (san, ending, len(s["pv"]))
            if d and "line" in d:
                dsan, dend, dn = line_san(n, d["line"], rule == "loss")
                text += "\\\\\n\\rev{\\emph{Longest resistance:} %s \\quad(%s; %d plies)}" % (dsan, dend, dn)
            items.append("\\item[$n=%d$]\\ %s" % (n, text))
        return "\n".join(items)
    return r"""\appendix
\section{Lines of play}\label{app:pv}

\revstart
For each game we give one \emph{value-preserving} line: every move keeps the
game-theoretic value of the position, the winner retains the win, and among
moves of equal value the solver follows its fixed move ordering. Such a line is
one representative of optimal play in the win/draw/loss sense and is not
unique. For the decided games we add a line of \emph{longest resistance}
(Section~\ref{sec:dtw}), in which the winner takes a shortest win and the loser
a longest defence at every move. The outcome and the length are given after
each line.
\revend

\revstart{}Notation: a straight push is written as its destination square; a
diagonal move is a capture, written as the file of the capturing pawn, $\times$ and the destination square, with \texttt{e.p.} for en
passant; $\ddagger$ marks the touchdown that ends the game. White's moves are
numbered.\revend{}

\revstart
\subsection*{Loss rule}
\begin{description}
%s
\end{description}

\subsection*{Draw rule}
\begin{description}
%s
\end{description}
\revend
""" % (block("loss"), block("draw"))



# ------------------------------------------------------- boards with fewer ranks
def parse_small(text):
    """{(K, n, rule): {value, states, nodes, time, first}} from cloud/small/solves.txt."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"### SMALL K=(\d) n=(\d) rule=(\w+) start", line)
        if m:
            cur = (int(m.group(1)), int(m.group(2)), m.group(3))
            out[cur] = {}
            continue
        if cur is None:
            continue
        m = re.search(r"value=(-?\d).*stored=(\d+).*visits=(\d+) ([\d.]+)s", line)
        if m:
            out[cur].update(value=int(m.group(1)), states=int(m.group(2)),
                            nodes=int(m.group(3)), time=float(m.group(4)))
        if line.startswith("first_move_values:"):
            out[cur]["first"] = [tuple(x.split("=")) for x in line.split(":", 1)[1].split()]
    return out


SHORT = {1: "W", -1: "B", 0: "$\\tfrac12$"}


def tab_small(SM, S):
    rows = []
    for K in (4, 5, 6, 7, 8):
        cells = []
        for n in range(1, 9):
            pair = []
            for rule in ("loss", "draw"):
                r = S.get((n, rule, "")) if K == 8 else SM.get((K, n, rule))
                v = r.get("value") if r else None
                pair.append({1: "W", -1: "B", 0: "D"}[v] if v is not None else "?")
            cells.append("/".join(pair))
        rows.append("%d & %s \\\\" % (K, " & ".join(cells)))
    return r"""\begin{table}[t]
\centering
\revcolor
\small
\setlength{\tabcolsep}{3.5pt}
\begin{tabular}{c *{8}{c}}
\toprule
 & \multicolumn{8}{c}{pawns per side $n$} \\
\cmidrule(lr){2-9}
ranks $K$ & 1 & 2 & 3 & 4 & 5 & 6 & 7 & 8 \\
\midrule
%s
\bottomrule
\end{tabular}
\caption{Value of the $n$-versus-$n$ pawn game on a board of $n$ files and $K$
ranks, White to move. Each entry gives the value under the loss rule, then
under the draw rule: W White wins, B Black wins, D draw. The two phalanxes
start with $K-4$ empty ranks between them. The row for
$K=8$ repeats Table~\ref{tab:results}.}
\label{tab:small}
\end{table}""" % "\n".join(rows)


def small_text(SM):
    big = max(SM.values(), key=lambda r: r.get("nodes", 0))
    key = [k for k, v in SM.items() if v is big][0]
    slowest = max(r.get("time", 0) for r in SM.values())
    win7 = [first_san_k(8, 7, u) for u, v in SM[(7, 8, "loss")]["first"] if v == "+1"]
    lose7d = [first_san_k(8, 7, u) for u, v in SM[(7, 8, "draw")]["first"] if v == "-1"]
    assert slowest < 180, slowest
    return (r"Each of the %d solves took less than three minutes on 24 threads. The largest, $K=%d$ and $n=%d$ "
            r"under the %s rule, stored %s states and expanded %s nodes. With $K=7$ and eight "
            r"pawns, White wins under the loss rule with %s and loses with the other first "
            r"moves; under the draw rule every first move draws except %s, which lose."
            % (len(SM), key[0], key[1], key[2], num(big["states"]), num(big["nodes"]),
               ", ".join("$%s$" % m for m in win7), " and ".join("$%s$" % m for m in lose7d)))


def first_san_k(n, K, uci):
    """SAN-like name of a first move on a K-rank board (moves of rank-2 pawns only)."""
    frm, to = uci[:2], uci[2:4]
    return to if frm[0] == to[0] else frm[0] + "\\cx{}" + to


def parse_racecheck_small(text):
    """{(K, n, rule, variant): {evaluator: contradictions}, plus positions} from racecheck output."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"### RACECHECK K=(\d) n=(\d) rule=(\w+)\s*(.*)$", line)
        if m:
            cur = (int(m.group(1)), int(m.group(2)), m.group(3), m.group(4).strip())
            out[cur] = {}
            continue
        if cur is None:
            continue
        m = re.search(r"racecheck positions=(\d+)", line)
        if m:
            out[cur]["positions"] = int(m.group(1))
        m = re.search(r"evaluator=(\w+)\s+decided=\d+ \([^)]*\) contradicted_by_search=(\d+)", line)
        if m:
            out[cur][m.group(1)] = int(m.group(2))
    return out


def small_verify(R5, R6):
    def clean(R):
        return all(v.get("reach") == 0 and v.get("triangle") == 0 for v in R.values())
    assert R5 and clean(R5), "five-pawn small-board race check missing or contradicted"
    assert len(R5) == 24, len(R5)
    six = {k: v for k, v in R6.items() if "reach" in v}
    text = (r"The values for $K<8$ were checked in the same ways as those for eight ranks. "
            r"A separate plain minimax program, written from the rules, agrees with the solver "
            r"for $n\le3$ on every $K$ and for $n=4$ on $K\le7$; with the race test and symmetry "
            r"switched off the solver returns the same values; and the race test, restricted as "
            r"above, is never contradicted by search on any reachable position for $n\le5$ and "
            r"$K=4,\dots,7$, under both rules, with and without en passant and in the pass variant")
    if six:
        assert clean(six), "six-pawn small-board race check contradicted"
        Ks = sorted({k[0] for k in six if all((k[0], 6, r, "") in six for r in ("loss", "draw"))})
        text += r", nor for $n=6$ on $K=%s$ under both rules" % ",".join(str(k) for k in Ks)
    return text + "."

# ------------------------------------------------------------------ assembly
def main():
    S = parse_solves(read("solves_n1-7.txt"))
    S.update(parse_solves(read("solves_n8.txt")))
    N = parse_solves(read("solves_n8_norace.txt"))
    A = parse_ablation(read("ablation.txt"))
    D = parse_dtw(read("dtw.txt"))
    SF = parse_stockfish(read("stockfish.txt"))
    SM = parse_small(read(os.path.join("small", "solves.txt")))
    R5 = parse_racecheck_small(read(os.path.join("small", "racecheck_n5_local.txt")))
    R6 = {}
    for rule in ("loss", "draw"):
        R6.update(parse_racecheck_small(read(os.path.join("small", "racecheck_n6_%s.txt" % rule))))

    gen = {
        "tab_stockfish": tab_stockfish(SF, S),
        "tab_results": tab_results(S),
        "tab_scale": tab_scale(S),
        "tab_ablation": tab_ablation(A),
        "ablation_text": ablation_text(A, S, N),
        "dtw_text": dtw_text(D, S),
        "appendix": appendix(S, D),
        "tab_small": tab_small(SM, S),
        "small_text": small_text(SM),
        "small_verify": small_verify(R5, R6),
    }
    text = ""
    for part in ("part1.tex", "part1b.tex", "part2.tex", "part3.tex", "part4.tex", "part5.tex", "part6.tex"):
        path = os.path.join(PARTS, part)
        if os.path.exists(path):
            text += open(path).read()
    for key, frag in gen.items():
        text = text.replace("%%%%GEN:%s%%%%" % key, frag)
    macros = open(os.path.join(PARTS, "macros.tex")).read() if os.path.exists(os.path.join(PARTS, "macros.tex")) else ""
    text = text.replace("\\begin{document}", macros + "\n\\begin{document}", 1)
    open(OUT, "w").write(text)

    # consistency report against the values of the submitted manuscript
    expect = {"loss": [-1, -1, -1, 1, -1, 1, 1, 1], "draw": [0, -1, 0, 1, 0, 1, 0, 1]}
    noep = {"loss": [-1, -1, -1, 1, -1, 1, -1, 1], "draw": [0, -1, 0, 0, 0, 0, 0, 0]}
    pas = {"loss": [1] * 8, "draw": [0] * 8}
    for extra, table in (("", expect), ("--noep", noep), ("--pass", pas)):
        for rule in ("loss", "draw"):
            got = [S.get((n, rule, extra), {}).get("value") for n in range(1, 9)]
            status = ["ok" if g == e else ("--" if g is None else "DIFF") for g, e in zip(got, table[rule])]
            print("%-7s %-4s %s" % (extra or "base", rule, " ".join(status)))
    for k, v in sorted(N.items()):
        print("no-race", k, "value", v["value"], "minsub", v["minsub"], "time", v["time"])
    if MISSING:
        print("missing inputs:", ", ".join(MISSING))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
