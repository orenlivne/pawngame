# Response to the editor and reviewers

**Manuscript ICG-26-0069**, "Exact Solution of the Pawn Game for up to Eight Pawns per Side"
Oren Livne

Dear Prof. Winands, dear Dr. Hartisch,

Thank you for the opportunity to revise the manuscript, and thank you to both
reviewers for their reports. This letter has three parts:

- **Part A** lists three matters that affect the paper as a whole.
- **Part B** answers every reviewer comment. Each answer is followed by a line
  **"Change in the manuscript"** that states where the text was changed and how.
- **Part C** lists all changes section by section, so that the revised manuscript
  can be compared with the original.

Two files are supplied: a marked copy (`pawngame_sage_marked.pdf`), in which new
and changed text is set in blue, and a clean copy (`pawngame_sage.pdf`).
"Original" numbers below refer to the submitted manuscript and "revised" numbers
to the new one. The correspondence is:

| Original | Revised |
|---|---|
| §1 Introduction | §1 Introduction (rewritten) |
| — | §1.1 Related work (new) |
| §2 The game | §2 The game |
| §3 Structure | §3 Structure |
| — | §4 Complexity (new) |
| §4 The solver | §5 The solver |
| §5 Pruning (5.1–5.3) | §6 Pruning (6.1–6.3) |
| §6 Verification | §7 Verification (rewritten) |
| §7 Results | §8 Results, with new §8.1 Ablation, §8.2 Longest resistance and §8.3 Boards with fewer ranks |
| §8 What it means to chess players | §9 (shortened) |
| §9 A third rule: passing | §10 |
| — | §11 Discussion (new) |
| §10 Conclusion | §12 Conclusion (rewritten) |
| Appendix A Principal variations | Appendix A Lines of play |
| Fig. 1 start; Fig. 2 race; Fig. 3 grid; Fig. 4 break | Fig. 1 start; **Fig. 2 counterexample (new)**; Fig. 3 race; Fig. 4 grid; Fig. 5 break |
| Table 1 Stockfish; Table 2 values; Table 3 sizes; Table 4 en passant | **Table 1 complexity (new)**; Table 2 Stockfish; Table 3 values and first moves; Table 4 sizes; **Table 5 ablation (new)**; **Table 6 depth to win (new)**; **Table 7 smaller boards (new)**; Table 8 en passant |

---

# Part A. Matters affecting the whole paper

**A1. The race test of the submitted manuscript was incorrect (Reviewer 2, main
point 1).** The reviewer's counterexample is valid, and the error was in the
program as well as in the text. The test has been corrected, the proof rewritten,
and every experiment repeated with the corrected test. No game value changed.
Details are under Reviewer 2, main point 1.

**A2. An earlier computation of the eight-pawn game exists.** While preparing the
related-work section I found an unpublished program by S. Liedes
(github.com/sliedes/pawnsonly, 2012–2016). Its accompanying note states that the
eight-pawn game is won by White with 1.b4, 1.c4, 1.f4 or 1.g4, that all other
first moves lose, and that without en passant the game is a draw. The program
scores a position without a legal move as a draw. I was not aware of it when I
submitted.

*Change in the manuscript:* §1, third paragraph, now describes this program and
what its note states; the phrase "the previously open eight-pawn game" was
removed from §1 and the abstract; the abstract says that the eight-pawn
draw-rule value "agrees with an earlier unpublished computation"; §2 cites it as
a source for the draw rule; §7 item 5, §8 and §9 state where my draw-rule
results for n = 8 agree with it. The results under the loss rule, the results
for n < 8, the pass variant, the complexity estimates, the proved race test and
the analysis are, as far as I can determine, not in that work or elsewhere, and
§1 says "we are not aware of" such results without claiming priority beyond
that.

**A3. Two inefficiencies were found and removed.**
(a) The file-mirror symmetry of the submitted solver mirrored the whole board
(a↔h). For n < 8 this maps a left-justified position onto files that are never
occupied, so it identified no two reachable positions. It now mirrors the n
starting files.
(b) The hash function that indexes the transposition table distributed keys
poorly in its low bits; it was replaced.
Neither change affects any value.

*Change in the manuscript:* (a) §6.2 is rewritten; its second paragraph
explains why the mirror of the whole board identifies no positions for n < 8; §2 explains why no pawn leaves the n starting
files; the row "no file mirror" of Table 5 shows the cost of the whole-board
mirror (about 1.8 times the stored states for n = 7 under the loss rule).
(b) is an implementation detail and is recorded in the repository only.

---

# Part B. Replies to the reviewers

## Reviewer 1

### R1.1 Complexity and comparison with other solved games

> ... it does not fully address the challenge of pawn game solving, especially in
> terms of its computational complexity (e.g., the size of the state space
> compared with other solved games) and its relation to prior exact game solving
> work.

**Reply.** I computed the state-space and game-tree complexity of each game. The
number of reachable positions is exact, by enumeration, for n ≤ 5 (48,221,565
positions for n = 5) and exact up to symmetry for n = 6 (498,984,874 classes).
For n = 7 and n = 8 it is extrapolated: about 7 × 10^10 and 2.5 × 10^12. The
game-tree complexity of the eight-pawn game, from the average branching factor
(9.4) and game length (34.1 plies) of two million random games, is about 10^33.
The eight-pawn game is therefore close to Connect Four (4.5 × 10^12 positions)
and awari (about 10^12) in state-space size.

**Change in the manuscript.** New §4 "Complexity" with new Table 1 (reachable
positions, positions up to symmetry, a combinatorial upper bound, branching
factor, game length, game-tree complexity, longest game, for n = 1, ..., 8). The
second paragraph of §4 states which figures are exact and which are
extrapolated, and how. The third paragraph compares with Connect Four, awari,
nine men's morris and checkers, with references. Contribution (ii) in §1 and
one sentence of the abstract summarize this.

### R1.2 Related work on exact solving, tablebases and retrograde analysis

> The current paper lacks a systematic discussion about exact game solving, chess
> solving, or chess endgame analysis, such as endgame tablebases and retrograde
> analysis.

**Reply.** A related-work section has been added.

**Change in the manuscript.** New §1.1 "Related work", four paragraphs:
"Pawn-only games" (Hexapawn, Dawson's chess, Breakthrough); "Combinatorial game
theory in pawn endings" (Elkies); "Solved games" (Allis; van den Herik et al.;
Gasser; Romein and Bal; Schaeffer et al.; and chess tablebases by retrograde
analysis: Thompson; Nalimov et al.), ending with an explanation of why forward
search was used here although the position graph is acyclic; and "Search
techniques". In §5 a new paragraph, "The table as a tablebase", states what our
table contains and how it differs from an endgame tablebase. The revised
manuscript cites 36 works; the original cited 7.

### R1.3 Are the standard techniques sufficient, or is the race evaluator required?

> ... It would be better to clarify further whether using these techniques is
> already sufficiently feasible to solve the problem, or whether it requires the
> newly proposed passed-pawn race evaluator to solve in reasonable time.

**Reply.** The standard techniques are sufficient. With the race test switched
off the solver returns the same value in every case tested. For n = 7 it expands
3.3 times as many nodes under the loss rule and 1.2 times as many under the
draw rule, where the test gives only a bound. For n = 8 the solves without the
race test also completed and returned the same values: 3.7 times the nodes
under the loss rule (67.6 billion against 18.5 billion) and 1.3 times under the
draw rule (220 billion against 172 billion). The race test is an
accelerator and not a requirement.

**Change in the manuscript.** New §8.1 "Ablation", paragraph "Race test", states
this with the measured factors; Table 5, row "no race test". The claim was also
adjusted elsewhere: the abstract now says that the test "speeds up the loss-rule search about threefold but is not required"; §1.1, last paragraph, says that all other components are standard and gives
a reference for each; §12 says that the race test (under the loss rule) and symmetry "each reduce
the work about threefold". The earlier wording in the abstract and
introduction, which presented the evaluator as the main ingredient, was removed.

### R1.4 Ablation: time, nodes and memory without the evaluator and the other optimizations

> ... the corresponding solving cost is not reported. I suggest including the
> related work section and adding some ablation studies to demonstrate the
> solving performance (e.g., time, nodes, and memory) without the evaluator, and
> ideally without the other optimizations such as the subtree storage threshold.

**Reply.** Done for n = 6 and n = 7 under both rules. Each row of the new table
changes one component: the race test (switched off; replaced by the simpler
triangle test; replaced by the test of the submitted version), colour symmetry,
file-mirror symmetry, both symmetries, the storage threshold (T = 1, every node
stored), and the number of threads. A last row switches off the race test, the
symmetries and the threshold together. For n = 7 under the loss rule, relative
to the full configuration (68.9 million stored states, 781 million nodes,
43.8 s on 32 threads):

| Configuration | Stored states | Nodes | Time |
|---|---|---|---|
| no race test | 3.3× | 3.3× | 145 s |
| triangle test in place of the corrected test | 1.13× | 1.15× | 51.4 s |
| no symmetry | 3.0× | 3.0× | 107 s |
| T = 1 (every node stored) | 3.9× | 0.36× | 60.7 s |
| no race test, no symmetry, T = 1 | 35.6× | 3.3× | 472 s |
| one thread in place of 32 | 0.41× | 0.38× | 154 s |

Under the draw rule at n = 7 the corresponding factors in nodes are 1.2 (no race
test), 1.02 (triangle test), 3.0 (no symmetry) and 0.33 (T = 1, at 3.4 times the
memory); with all three off the solve stores 12.2 times as many states.

Two further observations are stated in the paper. First, the storage
threshold trades time for memory: storing every node expands about a third of the nodes at n = 7 but needs about
four times the memory; the eight-pawn draw-rule solve was run with a larger threshold (T = 64) so that its table would fit in memory. Second, the parallel search is
not efficient: with 32 threads it expands 2.7 times the nodes of the
single-threaded search for a wall-time speed-up of about 3.5.

**Change in the manuscript.** New §8.1 "Ablation" with new Table 5 (stored
states, nodes, time) and four paragraphs: "Race test", "Symmetry", "Storage
threshold", "Threads". Table 4 gained a "nodes" column and a column for the
threshold used. §7 item 4 refers to Table 5 for the cost of each configuration.

---

## Reviewer 2

### R2.1 Main point 1: the definition of an unstoppable passer is not correct

> I do not think that in 5.1, the Definition 1 "unstoppable passer" works as
> advertised, and it needs to be fixed, and experiments re-run with a corrected
> static evaluator. ... if White has a4 and b6, and black has c7, then I think by
> the definition a4 would be a passer. However, after black captures b6 white
> cannot pass. A fix would be to check the triangle area in front of the pawn ...
> The "proof" needs to be fixed accordingly.

**Reply.** The reviewer is right, and I am grateful for the careful reading. With
Black to move in that position the submitted program returned a loss for Black,
whereas Black wins by 1...c×b6 2.a5 b×a5. The following was done.

1. *Extent of the error.* I added a mode to the solver that visits every position
   reachable from the start and compares each verdict of the race test with the
   value found by search without the test. The submitted test is contradicted on 2 of 313,137 non-terminal reachable positions (up to symmetry) for n = 4, and on 18 (loss
   rule) and 16 (draw rule) of 12,727,660 for n = 5, all of the kind the
   reviewer describes. None of them affects a game value (item 6).

2. *Correction.* The definition now starts from the set of squares that enemy
   pawns can reach while the owner only advances the candidate pawn: straight
   steps onto squares not held by the owner's pawns, and diagonal steps onto
   squares held by them, which are captures. A pawn is an unstoppable passer if
   none of the squares ahead of it on its own and the adjacent files is
   reachable. In the reviewer's position, b6 is held by White, so the diagonal
   step c7→b6 puts b6 and then b5 in the reachable set, and b5 lies in front of
   the a4 pawn.

3. *Proof.* A new lemma shows, by induction on the enemy's moves, that such a
   pawn is never blocked or captured. A capture en passant of the advancing pawn
   after its double step is covered by the lemma. When the enemy is to move and
   already holds an en-passant capture, the lemma does not apply; the proof of
   the theorem treats this case separately, using the fact that the capturing
   pawn is then three moves from promotion. The theorem for the loss rule and
   the corollary for the draw rule are proved from the lemma.

4. *The triangle.* The reviewer's suggested fix is also sound: if the triangle in
   front of the pawn holds no enemy pawn, no enemy pawn can reach the squares in
   front of it. It is implemented and included in the ablation. The corrected
   test decides somewhat more positions, because it takes into account whether
   the owner has pawns available to be captured; at n = 7 under the loss rule
   the triangle test expands 1.15 times the nodes.

5. *Verification of the corrected test.* The corrected test and the triangle test
   are never contradicted by search on any reachable position for n ≤ 6 in
   the base game (498,506,497 non-terminal positions up to symmetry for n = 6, under each
   rule) and for n ≤ 5 without en passant and in the pass variant, nor on
   10,680,001 random positions with up to six pawns per side. On the same
   positions the submitted test is contradicted 484 times for n = 6 under the
   loss rule. These checks are part of the test suite.

6. *Experiments re-run.* All solves (both rules, with and without en passant,
   and the pass variant), the Stockfish play-test and all tables were
   regenerated with the corrected test. Every game value is unchanged.
   In addition, the eight-pawn game was solved under both rules with the race
   test switched off, with the same values, so no value of the base game depends on the theorem.

The original verification missed the error because its comparison with unpruned
search covered only positions that the accelerated solver itself visited, for
n ≤ 4. That solver does not search below a node that the race test decides, and the positions on which the test erred were not among those it visited. The exhaustive check of
item 1 does not have this gap.

**Change in the manuscript.**
- §6.1 (original §5.1) is rewritten. Original Definition 1 is replaced by
  Definition 1 "Reachable squares" and Definition 2 "Unstoppable passer". The
  paragraph after Definition 2 states that the weaker condition (no enemy pawn
  currently in the zone) is not sufficient and shows why with Figure 2(a).
- New Figure 2 shows the sets of Definitions 1 and 2 on two boards: (a) the
  reviewer's position, where the reachable set meets the front zone of the a4
  pawn; (b) the same position with White's second pawn on b3, where it does not.
- New Lemma 1 with proof. Theorem 1 and Corollary 2 are proved from it; the
  proof of Theorem 1 has a separate paragraph for the case of an en-passant
  capture held by the side to move. The sentence in the original proof, "That
  passer cannot be captured", which was asserted without argument, is now the
  content of the lemma.
- New "Remarks" after Corollary 2: (1) the triangle test and why it is sound;
  (2) why the program need not test for a friendly pawn ahead on the file;
  (3) why the result carries over to the pass variant; (4) the en-passant target
  in Definition 1 is not needed for the proofs and only makes the test more
  conservative.
- §7 item 2 "Race test, exhaustively" (new) reports the check of items 1 and 5.
  The finding that no game value changed is reported in this letter (item 6) and
  not in the paper, which presents the corrected test only.
- Table 5 has rows for the triangle test and for the weaker condition, which
  give the cost of the correction.
- Tables 2, 3, 4 and 8 and Appendix A are regenerated from the new runs.
- The text describes the corrected test without reference to the earlier
  version; the Acknowledgments thank the reviewers.

### R2.2 Main point 2: related work

> The work is closely related to much other work on games, and at least some
> references should be included. E.g. ... Pritchard (2007) ... breakthrough ...
> Elkies ... On the search algorithms side, at least some references for the main
> techniques used should be added.

**Reply and change in the manuscript.** New §1.1, with each item the reviewer
names:

- *Pritchard (2007).* Cited in §1. Pritchard's "Pawns Game" (p. 72, also called
  Endgame Chess) is played with kings, and §1 says so. For the kingless game §1
  cites printed and online teaching sources (see R2.6).
- *Breakthrough.* §1.1, "Pawn-only games": Troyka's game, the solution of the
  6 × 5 board by Saffidine, Jouandeau and Cazenave (2012), whose race patterns
  serve the same purpose as our race test, and the recent solution of the 6 × 6
  board (Björnsson et al., 2026). The paragraph notes the difference that
  matters here: in Breakthrough pawns do not block one another.
- *Elkies.* §1.1, "Combinatorial game theory in pawn endings", discusses both
  papers (1996, 2002) and the relation between his setting, in which the player
  who runs out of pawn moves loses, and our loss rule. §11 returns to it.
- *Search algorithms.* §1.1, "Search techniques", and §5 give references for
  alpha–beta in negamax form (Knuth and Moore), fail-soft (Fishburn),
  transposition tables (Greenblatt et al.; Breuker et al.), bitboards (Slate and
  Atkin) and a table shared without locks (Hyatt and Mann).

I also added Hexapawn (Gardner) and Dawson's chess (Guy and Smith; Berlekamp,
Conway and Guy), the closest pawn-only games in the literature.

### R2.3 Main point 3: computational complexity

> It would be good to estimate the complexity according to different measures for
> each solved variant.

**Reply.** See R1.1. The measures do not depend on the loss/draw rule, because
the two rules share one position graph. For the pass variant the number of
positions is at most doubled by the one extra bit of state; I did not tabulate
it separately.

**Change in the manuscript.** New §4 and Table 1, as under R1.1.

### R2.4 General comment: repetition

> There is some amount of repetition that could be reduced.

**Change in the manuscript.**
- The hardware description, given three times in the original (§4, §6, §7), is
  given once, in §5.
- The en-passant paragraph of §9 was cut from 18 lines to 8, and the caption of
  Table 8 was shortened.
- Three paragraphs of the original §8 ("The winning method ...", "The winning
  opening ...", "Material is subordinate ...") were merged into two shorter ones.
- The paragraph "Symmetry breaks in White's favor ..." of the original §8 was
  removed; it restated the values.
- The "Patterns" paragraph moved from the pass section to the new §11, and the
  restatement of the pass results in the original conclusion was shortened.
- The depth columns of the original Table 3 moved to Table 1, and the text that described them is now the last paragraph of §4.

### R2.5 Keywords

> Keywords has "combinatorial game theory" ... but the paper does not further
> mention or use that theory.

**Change in the manuscript.** "Combinatorial game theory" and "exact game
solving" were removed from the keywords; "solved games" and "game complexity"
were added.

### R2.6 Introduction: references for the game; "n.d." dates

> Introduction: word of mouth is not a good reference. If it is a "standard"
> teaching tool, then there should be some mention in the literature?
> "n.d." instead of a date: try to find the real dates, this is sloppy.

**Reply.** Sources were found and the dates corrected.

**Change in the manuscript.** §1, first paragraph, is rewritten and cites: a
children's primer that gives the kingless game with the loss rule used here
(Chevannes, 2013, "Pawn wars", pp. 16–17); a FIDE teaching curriculum (Karlovich
and Skogvall, 2023); Weeramantry (2020), who writes that the game "has been
widely used to teach chess to beginning students"; two instructional web pages
that attribute the game to the course of Pelts and Alburt (Chess Corner;
Tikhomirov, 1999); and Pritchard (2007) for the version with kings. Limited
the personal remark to one sentence. In the reference list, the four entries that read "n.d." now carry dates: the
rules repository (Hammod, 2025), the Lichess forum thread (trothan, 11 December
2022), python-chess (Fiekas, version 1.11.2, 2025) and Stockfish (version 15.1,
2022). The versions are those used for the revision runs.

### R2.7 State that all games are on the 8 × 8 board

> p.1 Line 57 mention that all games are on a standard 8x8 chess board.

**Change in the manuscript.** Stated in the first sentence of the abstract and
in the second paragraph of §1.

### R2.8 The bound of 96 plies

> p.2 line 26, 96 plies. This can easily improved to 81 ... it would be an
> interesting search or logic puzzle to find the longest game.

**Reply.** Thank you. The bound is now 10n + 1 plies, 81 for n = 8, with the
reviewer's argument. I also computed the exact maximum by exhaustive
enumeration of the position graph for n ≤ 6: the longest possible game lasts 4,
17, 28, 38, 47 and 57 plies for n = 1, ..., 6. For n = 7 and n = 8 it remains
open; adding one pawn per side lengthens the longest game by at least four
plies, which gives lower bounds of 61 and 65 plies.

**Change in the manuscript.** Proposition 1 and its proof in §3 are replaced;
a new paragraph after the proof gives the exact maxima for n ≤ 6 and the lower
bounds for n = 7, 8; Table 1 has the columns
"longest game: exact" and "10n + 1"; §11, paragraph "Longest game", lists the
cases n = 7, 8 as open, with these bounds.

### R2.9 "Wide window"

> p.2 col 2 line 3 "wide window" confusing, certainly it never needs to be wider
> than [-1,1]?

**Reply.** Correct; the wording was poor.

**Change in the manuscript.** §5, paragraph "Search": "the root is searched with
a wide window" is replaced by "the root is searched with the full window,
α < −1 and β > +1, so the value returned is exact".

### R2.10 "Least image"

> p.3 line 61 "least ...image" how is it defined? 128 bit code interpreted as an
> unsigned int? make it clear

**Change in the manuscript.** §6.2, first paragraph: "Each position is stored
under a canonical key, the smallest of the packed 102-bit keys of its up to four
images when these are compared as unsigned integers."

### R2.11 "A fixed ply depth"

> p.3 col 2 line 12 "a fixed ply depth" which? Give enough information to make
> the work "reproducible-in-principle".

**Change in the manuscript.** §6.3, second paragraph, now reads: root splitting
over "the distinct positions three plies below the root", followed by "a final
single-threaded search from the root". §5 "Search" also states the move
ordering (captures first, then by advance of the moved pawn) and that table
entries are never evicted, which were not stated before.

### R2.12 "Fuzzed"

> line 25 "fuzzed" I do not know that term, I assume it means some kind of
> randomised testing? Explain what is done.

**Change in the manuscript.** §7 item 1: the word is replaced by a description:
pawns are placed at random on ranks 2–7, random games are played out from those
positions, and at every position the two move generators must return the same
set of legal pawn moves.

### R2.13 The tablebase

> line 51 "the tablebase" - this is actually the first time a tb is mentioned. It
> deserves its own paragraph at the end of search, to describe that it
> exists/is created by the searches, and what is permanently stored and what is
> not.

**Change in the manuscript.** New paragraph "The table as a tablebase" in §5. It
states that the table is what the search leaves in memory; that it holds an
entry for each searched position whose search created at least T new interior nodes (the storage threshold);
that terminal positions, positions decided by the race test and positions with
small subtrees are not stored; that it is kept in memory and not written to
disk; and that a position not in the table is searched on demand. Elsewhere the
word "tablebase" was replaced by "the solver" where the program is meant.

### R2.14 Placement of the kings for Stockfish

> line 52/53: I did not understand how to place the kings without interfering
> with the pawns? For larger n it seems impossible on a regular chess board?

**Reply.** In a non-terminal position all pawns stand on ranks 2–7, so the first
and eighth ranks are empty for every n, and the kings are placed there. The
reviewer's doubt is justified in one respect: the kings do not move in the game
that is played, but they are present in Stockfish's own look-ahead, so Stockfish
is evaluating a different game and is not a strong player of this one.

**Change in the manuscript.** §7 item 6 explains the placement (white king on
the first rank, black king on the eighth, on the first pair of squares that
gives a legal position; Stockfish's move for the side to move is taken, with a
fall-back to its best-scored pawn move if it prefers a king move) and states the
limitation in the words above. The passage of the original that drew a
conclusion about Stockfish's play in "kingless pawn races" was removed, since
the test does not support it.

### R2.15 Table 1, column "table"

> p.5 Table 1: what does the "table" entry indicate? Are these separate files, or
> sections of one table? Maybe show the numbers of entries, and discuss size of
> each entry in the text section on tb?

**Change in the manuscript.** In Table 2 (original Table 1) the column is now
"states", the number of entries of the single in-memory table after the root
search. The caption gives the entry size (16 bytes) and refers to the tablebase
paragraph of §5, which says that there is one table per solve and no files.

### R2.16 Table 2: which other first moves draw and which lose

> Table 2: for the winning side, can you add which other moves draw and which
> lose?

**Reply.** The value of every first move is now given for every n under both
rules. For n ≤ 7: where White wins (n = 4, 6, 7 under the loss rule; n = 4, 6
under the draw rule), every other first move loses and none draws. In the drawn
games under the draw rule, five of six first moves hold the draw for n = 3, two
of ten for n = 5 (b4, d4) and five of fourteen for n = 7 (a4, c4, d3, e4, g4).
For n = 8 under both rules the four moves b4, c4, f4 and g4 win and the other
twelve first moves lose.

**Change in the manuscript.** Table 3 (original Table 2) is replaced: for each n
and rule it lists the winning, drawing and losing first moves. A new second
paragraph of §8 summarizes it.

### R2.17 Appendix: result of each game, and a picture

> Appendix, PV: add the result in each game, and maybe a picture.

**Change in the manuscript.** Every line in Appendix A now ends with the outcome,
the way the game ends (touchdown, capture of the last pawn, or no legal move)
and the length in plies. Positions from these lines are shown in Figures 4 and
5; I did not add further diagrams to the appendix, for reasons of length.

### R2.18 Figure 3: labels

> Fig 3: I found the labeling super confusing here, e.g. loss: Black means that
> Black wins in the "loss rule"... make it self-consistent ...

**Change in the manuscript.** In Figure 4 (original Figure 3) each label now
reads in full, for example "Black wins (loss rule); draw (draw rule)", followed
by what happens in the position shown. The caption states this: "Each label
gives the value of the n-pawn game from the starting position under the two
rules, and what happens in the position shown." The diagrams are enlarged and
arranged in order, n = 1 to 4 in the top row and n = 5 to 8 in the bottom row.
The n = 2 label now describes the line correctly: 2...a×b4 wins, and Black goes
on to capture White's last pawn.

### R2.19 Figure 3, n = 4: why not a6?

> Also, I did not understand the picture for n=4. Wouldn't it be much easier to
> just go a6?

**Reply.** The reviewer is right: 3.a6 also wins. I evaluated every move in that
position; all eight White moves win it under both rules.

**Change in the manuscript.** Figure 4, n = 4 label: "a×b6 e.p. opens the b-file;
every White move wins here, including a6". The caption no longer calls the
marked capture "the decisive capture"; it says that the positions for n = 4, 6, 8
are already won, that the marked move is not the only winning one, and that
the same exchange recurs in all three White wins. The statement
in the original §8 that "the break in every White win ... is made with an
en-passant capture" was removed.

### R2.20 Figure 3, n = 6: no passer; zugzwang; what if passing is allowed?

> Also, the comment for n=6 is cryptic. There is no "passer" that I can see at
> this point. Isn't it more a question of zugzwang much later? Is it still a loss
> if pass is allowed here?

**Reply.** The comment was wrong as written: no passed pawn exists after the
capture. In that position seven White moves win. To answer the last question I
evaluated the position in the pass variant: White still wins it under both
rules. The win in this position therefore does not depend on zugzwang, whereas
the draw-rule win of the six-pawn game from the start does: with passing
allowed it is a draw.

**Change in the manuscript.** Figure 4, n = 6 label: "c×b6 e.p. is one of seven
winning moves; White also wins here if passing is allowed". The words "makes
the outside passer" were removed from the labels for n = 4, 6 and 8.

### R2.21 Suggested future work: smaller boards; other starting positions; Elkies

> Also solve smaller boards where the pawn chains are closer together ...
> Try other starting positions, e.g. where the pawn columns are separated. Can
> you use Elkies' approach to solve positions earlier?

**Reply.** *Smaller boards.* Done. The solver now takes the number of ranks K
as a parameter. All games with K = 4, ..., 7 ranks and n = 1, ..., 8 pawns per
side were solved under both rules; each solve took less than three minutes on 24 threads.
Under the draw rule White wins on no board with fewer than eight ranks. Under
the loss rule the value depends more on K than on n: Black wins for every
n ≥ 2 when K = 4 or 6, and White wins for every n ≥ 2 when K = 7.

The values were checked as for eight ranks: against a separate plain minimax
program written from the rules (n ≤ 3 on every K, n = 4 on K ≤ 7), against the
solver with the race test and symmetry switched off, and by the exhaustive
race-test check on every reachable position (n ≤ 5 on every K, with and without
en passant and in the pass variant; n = 6 on K = 5, 6, 7). That check found positions on which the race test gave a wrong verdict, which cannot happen on eight ranks: with six or fewer ranks, a pawn that has just
made its double step can be captured en passant while being close enough to
promotion to satisfy the race condition for the opponent. The en-passant
paragraph of the proof of Theorem 1 relies on eight ranks. For K < 8 the
program therefore does not apply the condition b < c_w (side to move loses) when the side to move has
an en-passant capture; with this restriction the check finds no contradiction.

*Separated starting positions and Elkies.* Not implemented yet. Elkies's theory
evaluates a sum of independent components under the convention that a player
without a move loses, which is our loss rule. A pawn-game position is such a sum
only if the groups cannot interact and no group contains a pawn that can break
through, because a touchdown ends the whole game. From the starting positions
of the paper the pawns form one group; such sums arise only after exchanges,
where the race test already decides many positions, and we expect little
saving. In starting positions with separated groups the theory could replace
the search of the product of the groups by the values of the components. This
needs the combinatorial-game value of each component, not only its game value,
and is left for future work.

**Change in the manuscript.** New §8.3 "Boards with fewer ranks" with new
Table 7 (values for K = 4, ..., 8 and n = 1, ..., 8 under both rules), a
paragraph on the race test for K < 8, and a paragraph on verification.
Contribution (i) in §1 mentions these results. In §11 the paragraph "Other
boards and starting positions" is replaced by "Separated starting positions",
which cites Elkies (1996, the paper the reviewer links, and 2002), gives the
conditions under which his theory applies to the pawn game, states that we
expect little gain from it for the games of this paper, and says what an
implementation would require.

### R2.22 Suggested future work: lines of longest resistance

> Some of the given lines (e.g. n=8, b4) the losing side seems to quicken its own
> demise ... It would be more interesting to show strongest (e.g. longest)
> resistance from the losing side. One easy way to set this up is with iterative
> deepening. It would be nice to have this data in the revised paper.

**Reply.** Done by iterative deepening, as suggested. For each decided game I
computed the depth to win, with the winner minimizing and the loser maximizing
the length of the game. Under the loss rule the depths are 4, 8, 14, 21, 26, 27
and 31 plies for n = 1, ..., 7; under the draw rule 10, 21 and 29 plies for
n = 2, 4, 6. The line of longest resistance is longer than the line
printed before (for n = 6, 27 plies against 25; for n = 4, 21 against 15). For
n = 8 under the loss rule the search did not finish in the time available: it
established that White cannot force a win within 32 plies, so the depth is at
least 33, and the paper says so. The eight-pawn draw-rule case was not run.

**Change in the manuscript.** New §8.2 "Longest resistance" describes the method
and states which lines Appendix A prints;
new Table 6 gives the winner and the depth to win for each n and rule;
Appendix A prints a line of longest resistance next to each value-preserving
line.

---

# Part C. List of changes by section

**Title, author, affiliation.** Title and author unchanged. The affiliation now reads "Pine Birch Analytics, LLC, Penn Valley, PA, USA", and the correspondence address is 528 Sprague Rd, Penn Valley, PA 19072-1235, USA.

**Abstract.** Rewritten (under 200 words). Added: the 8 × 8 board; the draw-rule
values; agreement with an earlier unpublished computation; first-move values
and lines of longest resistance; the complexity figures; the exhaustive check
of the race test; the ablation result; the draw-rule result on boards with four
to seven ranks. Removed: "previously open"; the
description of the winning technique; the statement that the solver was
"verified against ... a Stockfish play-test the tablebase never loses".

**Keywords.** "exact game solving" and "combinatorial game theory" removed;
"solved games" and "game complexity" added.

**§1 Introduction.** First paragraph rewritten with literature sources for the
game. New second paragraph: all games are on the 8 × 8 board. New third
paragraph: prior work (Lichess forum analysis; Liedes's program). The paragraph
on Philidor is kept and shortened by one sentence. The list of contributions is
rewritten (six items in place of four).

**§1.1 Related work.** New.

**§2 The game** (original §2). The sentence on left-justification now gives the
reason it is only a labelling convention. Sources are cited for each of the two
rules. New sentence on other conventions in the literature.

**§3 Structure** (original §3). Proposition 1: bound changed from 96 to 10n + 1
plies; proof replaced. New paragraph with the exact longest game for n ≤ 6.
Corollary 1 unchanged.

**§4 Complexity.** New, with new Table 1.

**§5 The solver** (original §4). "Search": window wording corrected; eviction
policy and move ordering stated; references added. New paragraph "The table as
a tablebase". "Implementation and hardware": machine unchanged; the claim of equal
node counts between the two implementations removed; agreement on values stated
through n = 5, the range covered by the tests.

**§6.1 Race test** (original §5.1). Rewritten: Definitions 1 and 2, new
Figure 2, new Lemma 1, new proofs of Theorem 1 and Corollary 2, new Remarks.
The final two paragraphs and Figure 3 (original Figure 2) are unchanged.

**§6.2 Symmetry** (original §5.2). Rewritten: mirror of the n starting files;
definition of the canonical key; note on the whole-board mirror.

**§6.3 Memory and parallelism** (original §5.3). Storage threshold defined and
named T; root splitting described with its depth; a sentence on run-to-run
variation of node counts added.

**§7 Verification** (original §6). Rewritten as six items: move generation;
exhaustive check of the race test (new); solver against oracle; invariance to
the accelerations; independent result for n = 8 (new); play against Stockfish,
with the king placement and the limits of the test stated. Table 2 (original
Table 1) regenerated; column "table" replaced by "states".

**§8 Results** (original §7). Table 3 (original Table 2) replaced by values plus
first-move classification; new paragraph on first moves. Figure 4 (original
Figure 3): labels and caption rewritten; the diagrams are enlarged and arranged
in order of n.
Table 4 (original Table 3): regenerated; columns for threshold and nodes added;
depth columns moved to Table 1. New §8.1 Ablation with Table 5. New §8.2
Longest resistance with Table 6. New §8.3 Boards with fewer ranks with Table 7.

**§9 What it means to chess players** (original §8). Shortened from six
paragraphs to four. Removed: the claim that every White win is made with an
en-passant break; the comparison with the Ruy Lopez and the quotation of
Fischer; the paragraph on symmetry breaking; the remark that Stockfish "defends
soundly". Figure 5 (original Figure 4): caption rewritten; it states the side to move and
that no Black pawn can reach the a-, b- or c-file. Table 8 (original
Table 4): values unchanged, caption shortened.

**§10 A third rule: passing** (original §9). Values unchanged, including the eight-pawn
loss-rule game. The paragraph on memory limits was shortened. A sentence states that the race test
was checked exhaustively in the pass variant for n ≤ 5, and the play-test against Stockfish was repeated without a loss. The
statement that the values match an independent reference "through n = 6" now
reads "through n = 4", the range covered by the test suite. The "Patterns"
paragraph moved to §11. "Up to eight pawns per side" corrected to "up to seven"
in the sentence about the draw rule with passing, which is solved through n = 7.

**§11 Discussion.** New: patterns in n; more than eight pawns; separated
starting positions and the theory of Elkies; longest game.

**§12 Conclusion** (original §10). Rewritten and shortened.

**Acknowledgments.** A sentence thanking the anonymous reviewers added.

**Appendix A.** Renamed "Lines of play". All lines regenerated from the new
runs; outcome and length added to each; lines of longest resistance added.

**References.** 7 entries in the original, 36 in the revision. The four "n.d."
entries are dated.

**Software and data.** The repository contains the corrected solver, the new
analysis modes (exhaustive race-test check, enumeration of reachable positions,
depth to win, ablation switches), the raw output of every run of the revision,
and the script that generates the tables of the paper from that output.

Sincerely,
Oren Livne
