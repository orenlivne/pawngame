// Exact pawn-game solver (C++ core).
//
// Mirrors the validated Python reference (pawn.exact): identical rules, the same
// *proven* passed-pawn race evaluator (loss-rule only), and the same board
// symmetries.  Values are exact: -1 loss, 0 draw, +1 win from the side to move.
//
// Transposition table: open-addressing with 16-byte packed entries.  A position
// (two 48-bit pawn masks on ranks 2-7, side to move, a 5-bit en-passant code) is
// packed into 102 bits; the 2-bit value code is stored in the low bits, so each
// slot is a single 128-bit integer and there is no separate key storage.
//
// Symmetries fold each position to a canonical representative:
//   * left-right file mirror (always), and
//   * color-swap + vertical flip (optional, --colorsym), roughly another 2x.
// Both are validated against the Python oracle.
//
// Build:  clang++ -O3 -std=c++17 -o pawnsolver pawnsolver.cpp
// Usage:  pawnsolver <n> <loss|draw> [--no-race] [--no-sym] [--colorsym]
//                    [--justify=left|center|right] [--bits=K]
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <string>
#include <atomic>
#include <thread>
#include <vector>
#include <unordered_set>
#include <unordered_map>
#include <cmath>
#include <sstream>
#include <iostream>
#include <cctype>
#include <unistd.h>

typedef uint64_t u64;
typedef unsigned __int128 u128;

// Per-thread counter of new internal nodes (drives the subtree-threshold cache
// gate).  A solve() call and all its recursion run on one thread, so this is a
// correct per-subtree measure without cross-thread interference.
static thread_local unsigned long long tl_nodes = 0;

// 64-bit finalizer (MurmurHash3 fmix64): every output bit depends on every input
// bit, so the low bits used to index a power-of-two table are well spread.
static inline u64 mix64(u64 x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdULL; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL; x ^= x >> 33; return x; }
static inline u64 hash128(u128 p) { return mix64((u64)p ^ mix64((u64)(p >> 64) + 0x9E3779B97F4A7C15ULL)); }

// libstdc++ (Linux) has no std::hash<unsigned __int128>, so supply one for the
// task-dedup set below.
struct U128Hash {
    size_t operator()(u128 p) const {
        u64 lo = (u64)p, hi = (u64)(p >> 64);
        return (size_t)mix64(lo ^ mix64(hi + 0x9E3779B97F4A7C15ULL));
    }
};

static const int WHITE = 0, BLACK = 1;
static const int INF_STEPS = 99;
static const int NONE = 2;               // race "no decision"
static const u64 MASK48 = 0xFFFFFFFFFFFFULL;
// --ranks=K: play on a board with K ranks (4 <= K <= 8; default 8).  White starts
// on the second rank and promotes on rank K; Black starts on rank K-1 and
// promotes on the first.  Squares above rank K are never used.
static int g_K = 8;
static int g_noep = 0;  // --noep: play the variant with en passant disabled
static int g_pass = 0;  // --pass: a player may pass, but not right after the
                        // opponent passed (no two consecutive passes).

// ------------------------------------------------------------------ board
// `canpass` = may the side to move pass? (i.e. the opponent did not just pass).
// It matters only under --pass; otherwise it stays 1 for every position and the
// key bit it occupies is constant.
struct Board { u64 wp, bp; int8_t turn; int8_t ep; int8_t canpass; };

static inline u64 my_pawns(const Board& b)  { return b.turn == WHITE ? b.wp : b.bp; }
static inline u64 opp_pawns(const Board& b) { return b.turn == WHITE ? b.bp : b.wp; }

static const uint16_t PASS = 0x4000;  // sentinel move: pass (bit 14, out of the
                                      // 13-bit from/to/ep encoding).
static inline uint16_t mk_move(int from, int to, int is_ep) { return (uint16_t)(from | (to << 6) | (is_ep << 12)); }
static inline int mv_from(uint16_t m) { return m & 63; }
static inline int mv_to(uint16_t m)   { return (m >> 6) & 63; }
static inline int mv_ep(uint16_t m)   { return (m >> 12) & 1; }
static inline bool is_pass(uint16_t m) { return (m & PASS) != 0; }
static inline bool is_touchdown(uint16_t m) { if (is_pass(m)) return false; int r = mv_to(m) >> 3; return r == 0 || r == g_K - 1; }

// ------------------------------------------------------- precomputed tables
static u64 g_obstacle[2][64];
static void init_triangle();
static uint8_t g_rev[256];

static void init_tables() {
    for (int color = 0; color < 2; ++color) {
        int step = (color == WHITE) ? 8 : -8;
        for (int sq = 0; sq < 64; ++sq) {
            int f = sq & 7; u64 mask = 0;
            for (int adj = -1; adj <= 1; ++adj) {
                int nf = f + adj; if (nf < 0 || nf > 7) continue;
                int s = sq + step + adj;
                while (s >= 0 && s < 64) { mask |= (1ULL << s); s += step; }
            }
            g_obstacle[color][sq] = mask;
        }
    }
    init_triangle();
    for (int i = 0; i < 256; ++i) { uint8_t r = 0; for (int b = 0; b < 8; ++b) if (i & (1 << b)) r |= (1 << (7 - b)); g_rev[i] = r; }
}

// ----------------------------------------------------------- move generation
static int gen_moves(const Board& b, uint16_t* out) {
    int n = 0;
    u64 me = my_pawns(b), opp = opp_pawns(b);
    u64 occ = b.wp | b.bp, empty = ~occ;
    int d = (b.turn == WHITE) ? 8 : -8;
    int start_rank = (b.turn == WHITE) ? 1 : g_K - 2;
    u64 m = me;
    while (m) {
        int frm = __builtin_ctzll(m); m &= m - 1;
        int f = frm & 7, one = frm + d;
        if (empty & (1ULL << one)) {
            out[n++] = mk_move(frm, one, 0);
            if ((frm >> 3) == start_rank) { int two = frm + 2 * d; if (empty & (1ULL << two)) out[n++] = mk_move(frm, two, 0); }
        }
        if (f > 0) { int to = one - 1; if (opp & (1ULL << to)) out[n++] = mk_move(frm, to, 0); }
        if (f < 7) { int to = one + 1; if (opp & (1ULL << to)) out[n++] = mk_move(frm, to, 0); }
    }
    if (b.ep >= 0 && (opp & (1ULL << (b.ep - d)))) {
        for (int df = -1; df <= 1; df += 2) {
            int frm = b.ep - d - df;
            if (frm >= 0 && frm < 64) {
                int ff = frm & 7, ef = b.ep & 7;
                if ((ff - ef == 1 || ef - ff == 1) && (me & (1ULL << frm))) out[n++] = mk_move(frm, b.ep, 1);
            }
        }
    }
    if (g_pass && b.canpass) out[n++] = PASS;   // pass is legal unless the opponent just passed
    return n;
}

static Board apply_move(const Board& b, uint16_t mv) {
    Board c = b;
    if (is_pass(mv)) {                       // pass: only the turn, ep, and pass-right change
        c.ep = -1; c.turn = (b.turn == WHITE) ? BLACK : WHITE; c.canpass = 0;
        return c;
    }
    int frm = mv_from(mv), to = mv_to(mv), is_ep = mv_ep(mv);
    int d = (b.turn == WHITE) ? 8 : -8;
    u64 from_bit = 1ULL << frm, to_bit = 1ULL << to;
    if (b.turn == WHITE) c.wp = (c.wp & ~from_bit) | to_bit; else c.bp = (c.bp & ~from_bit) | to_bit;
    int captured = -1;
    if (is_ep) captured = to - d;
    else if ((b.turn == WHITE ? c.bp : c.wp) & to_bit) captured = to;
    if (captured >= 0) { u64 cb = 1ULL << captured; if (b.turn == WHITE) c.bp &= ~cb; else c.wp &= ~cb; }
    int new_ep = -1;
    if (!g_noep && ((to - frm == 16) || (frm - to == 16))) {
        int skipped = frm + d; u64 opp_now = (b.turn == WHITE) ? c.bp : c.wp; int tf = to & 7;
        for (int adj = -1; adj <= 1; adj += 2) {
            int a = to + adj;
            if (a >= 0 && a < 64) { int af = a & 7; if ((af - tf == 1 || tf - af == 1) && (opp_now & (1ULL << a))) { new_ep = skipped; break; } }
        }
    }
    c.ep = (int8_t)new_ep; c.turn = (b.turn == WHITE) ? BLACK : WHITE;
    c.canpass = 1;   // a real move was made, so the opponent may now pass
    return c;
}

// --------------------------------------------------- proven race evaluator
static inline int steps_lb(int sq, int color) {
    int rank = sq >> 3;
    if (color == WHITE) { int d = g_K - 1 - rank; if (rank == 1) d -= 1; return d; }
    int d = rank; if (rank == g_K - 2) d -= 1; return d;
}
static int min_promo_lb(u64 pawns, int color) {
    int best = INF_STEPS;
    while (pawns) { int sq = __builtin_ctzll(pawns); pawns &= pawns - 1; int s = steps_lb(sq, color); if (s < best) best = s; }
    return best;
}
// Race-evaluator variants (--race=reach|triangle|cone):
//   RACE_REACH    (default, sound): a pawn is an unstoppable passer if no square
//                 ahead of it on its own or an adjacent file can ever be occupied
//                 by an enemy pawn while its owner does nothing but advance it.
//   RACE_TRIANGLE (sound, coarser): no enemy pawn in the triangle in front of the
//                 pawn (rank difference >= max(1, file difference)).
//   RACE_CONE     (UNSOUND; the test of the originally submitted manuscript):
//                 only the three files ahead are inspected, which misses an enemy
//                 pawn that enters them by capturing (e.g. W a4,b6 / B c7, Black
//                 to move).  Kept only so that the difference can be measured.
enum { RACE_REACH = 0, RACE_TRIANGLE = 1, RACE_CONE = 2 };
static int g_race_mode = RACE_REACH;
static const u64 FILE_A = 0x0101010101010101ULL, FILE_H = 0x8080808080808080ULL;
static u64 g_triangle[2][64];

static void init_triangle() {
    for (int color = 0; color < 2; ++color)
        for (int sq = 0; sq < 64; ++sq) {
            int f = sq & 7, r = sq >> 3; u64 mask = 0;
            for (int s = 0; s < 64; ++s) {
                int df = (s & 7) - f; if (df < 0) df = -df;
                int dr = (color == WHITE) ? (s >> 3) - r : r - (s >> 3);
                if (dr >= (df > 1 ? df : 1)) mask |= 1ULL << s;
            }
            g_triangle[color][sq] = mask;
        }
}

// Over-approximation of every square an `enemy` pawn can ever occupy while the
// pawns in `own` never move, except for one that only advances along its file:
// an enemy pawn steps forward onto squares not held by `own`, and steps
// diagonally forward only by capturing a pawn of `own`.  `seed_extra` adds the
// en-passant target square when the enemy is to move and may capture en passant
// at once (the only capture that lands on an empty square).  Blocking by the
// enemy's own pawns is ignored, so the set can only be too large.
static inline u64 enemy_reach(u64 enemy, u64 own, int enemy_color, u64 seed_extra) {
    u64 R = enemy | seed_extra;
    for (;;) {
        u64 push, cap;
        if (enemy_color == BLACK) { push = R >> 8; cap = ((R >> 9) & ~FILE_H) | ((R >> 7) & ~FILE_A); }
        else                      { push = R << 8; cap = ((R << 9) & ~FILE_A) | ((R << 7) & ~FILE_H); }
        u64 N = R | (push & ~own) | (cap & own);
        if (N == R) return R;
        R = N;
    }
}

// Least promotion distance over `pawns` (of `color`) that are unstoppable
// passers.  `danger` is the set of squares the enemy may occupy: the enemy pawns
// themselves (triangle/cone modes) or enemy_reach() (reach mode).
static int min_unstoppable(u64 pawns, u64 danger, int color, u64 occ) {
    int best = INF_STEPS;
    const u64 (*zone)[64] = (g_race_mode == RACE_TRIANGLE) ? g_triangle : g_obstacle;
    while (pawns) {
        int sq = __builtin_ctzll(pawns); pawns &= pawns - 1;
        if (zone[color][sq] & danger) continue;
        int rank = sq >> 3, dist;
        if (color == WHITE) { dist = g_K - 1 - rank; if (rank == 1 && !(occ & (1ULL << (sq + 8))) && !(occ & (1ULL << (sq + 16)))) dist -= 1; }
        else                { dist = rank;     if (rank == g_K - 2 && !(occ & (1ULL << (sq - 8))) && !(occ & (1ULL << (sq - 16)))) dist -= 1; }
        if (dist < best) best = dist;
    }
    return best;
}
static int race_value(const Board& b) {
    u64 me = my_pawns(b), opp = opp_pawns(b), occ = b.wp | b.bp;
    int my_color = b.turn, opp_color = (b.turn == WHITE) ? BLACK : WHITE;
    // Squares the opponent may occupy while I only advance a passer of mine.
    u64 opp_danger = (g_race_mode == RACE_REACH) ? enemy_reach(opp, me, opp_color, 0) : opp;
    if (min_unstoppable(me, opp_danger, my_color, occ) <= min_promo_lb(opp, opp_color)) return 1;
    // Squares I may occupy while the opponent only advances a passer.  I move
    // first, so an en-passant capture available now is part of the seed.
    // With fewer than eight ranks the pawn just advanced two squares can be both
    // capturable en passant and close enough to promotion to satisfy b < c_w,
    // which the eight-rank proof excludes; there the verdict is not used when the
    // side to move holds an en-passant capture (Lemma 1 then applies directly).
    if (g_K != 8 && b.ep >= 0) return NONE;
    u64 my_danger = (g_race_mode == RACE_REACH) ? enemy_reach(me, opp, my_color, b.ep >= 0 ? (1ULL << b.ep) : 0) : me;
    if (min_unstoppable(opp, my_danger, opp_color, occ) < min_promo_lb(me, my_color)) return -1;
    return NONE;
}

// ------------------------------------------------------------- symmetries
static inline u64 fliplr_mask(u64 m) { u64 o = 0; for (int r = 0; r < 8; ++r) o |= (u64)g_rev[(m >> (8 * r)) & 0xFF] << (8 * r); return o; }
static inline int ep_code(int ep, int turn) {
    if (ep < 0) return 0;
    // K < 8: the side to move determines whose double step made the target, so
    // the file and the side suffice (on K = 5 both targets lie on the third rank).
    if (g_K != 8) return 1 + (ep & 7) + (turn == WHITE ? 8 : 0);
    if (ep >= 16 && ep <= 23) return 1 + (ep - 16);
    if (ep >= 40 && ep <= 47) return 9 + (ep - 40);
    return 0;
}
static inline u128 pack(u64 wp, u64 bp, int turn, int ep, int canpass) {
    u64 wp48 = (wp >> 8) & MASK48, bp48 = (bp >> 8) & MASK48;
    u128 p = (u128)wp48;
    p |= (u128)bp48 << 48;
    p |= (u128)(turn & 1) << 96;
    p |= (u128)(ep_code(ep, turn)) << 97;
    p |= (u128)(canpass & 1) << 102;   // pass-right (constant unless --pass); symmetry-invariant
    return p;
}
static int g_colorsym = 0;
// File mirror.  All pawns of the n-pawn game stay on the n starting files (a
// capture lands on a file that already holds an enemy pawn), so the useful
// mirror is the one that maps this strip of files onto itself: the board mirror
// f -> 7-f followed by a shift of g_mirror_shift files.  For a position with a
// pawn outside the strip (possible only for FENs supplied by hand) the plain
// board mirror is used; both are symmetries of the rules, so either key is valid.
static u64 g_strip = ~0ULL;       // squares on the n starting files
static int g_mirror_shift = 0;    // files to shift toward file a after the board mirror
static inline u64 shift_files(u64 m, int sh) { return sh >= 0 ? (m >> sh) : (m << -sh); }
static inline void mirror_board(const Board& b, u64& wp2, u64& bp2, int& ep2) {
    wp2 = fliplr_mask(b.wp); bp2 = fliplr_mask(b.bp);
    ep2 = (b.ep < 0) ? -1 : ((b.ep & ~7) | (7 - (b.ep & 7)));
    if (g_mirror_shift != 0 && !((b.wp | b.bp) & ~g_strip)) {
        wp2 = shift_files(wp2, g_mirror_shift); bp2 = shift_files(bp2, g_mirror_shift);
        if (ep2 >= 0) ep2 -= g_mirror_shift;
    }
}
static u128 canonical_packed(const Board& b) {
    int cp = b.canpass;
    u128 best = pack(b.wp, b.bp, b.turn, b.ep, cp);
    // file mirror
    {
        u64 wp2, bp2; int ep2;
        mirror_board(b, wp2, bp2, ep2);
        u128 p = pack(wp2, bp2, b.turn, ep2, cp);
        if (p < best) best = p;
    }
    if (g_colorsym) {
        // color-swap + vertical flip: white<->black pawns, rank r <-> K-1-r, turn flips
        // rank r <-> K-1-r: the byte swap maps r to 7-r, then shift down 8-K ranks
        u64 cwp = __builtin_bswap64(b.bp) >> (8 * (8 - g_K)), cbp = __builtin_bswap64(b.wp) >> (8 * (8 - g_K));
        int cep = (b.ep < 0) ? -1 : (8 * (g_K - 1 - (b.ep >> 3)) + (b.ep & 7));
        int ct = b.turn ^ 1;
        { u128 p = pack(cwp, cbp, ct, cep, cp); if (p < best) best = p; }
        // color-swap + vertical flip + file mirror
        Board cb2 = b; cb2.wp = cwp; cb2.bp = cbp; cb2.ep = (int8_t)cep;
        u64 cwp2, cbp2; int cep2;
        mirror_board(cb2, cwp2, cbp2, cep2);
        { u128 p = pack(cwp2, cbp2, ct, cep2, cp); if (p < best) best = p; }
    }
    return best;
}

// ------------------------------------------------------------------ TT
struct TT {
    // Atomic 16-byte slots: on Apple Silicon these are lock-free, so a whole
    // entry is read/written without tearing.  Concurrent races can only cause a
    // benign recompute or overwrite of one *valid* entry by another; a probe
    // never sees a half-written slot, so parallel search stays exact.
    std::atomic<u128>* slots = nullptr;
    size_t mask = 0, cap = 0;
    std::atomic<size_t> count{0};
    void init(int bits) {
        cap = (size_t)1 << bits;
        slots = new (std::nothrow) std::atomic<u128>[cap]();
        if (!slots) { fprintf(stderr, "alloc failed for 2^%d slots\n", bits); exit(2); }
        mask = cap - 1;
    }
    static inline size_t hsh(u128 p) { return (size_t)hash128(p); }
    // Each slot: (position << 4) | (flag << 2) | (value+2).  flag: 0=EXACT,1=LOWER,2=UPPER.
    inline size_t probe(u128 p) const {
        size_t i = hsh(p) & mask;
        while (true) { u128 e = slots[i].load(std::memory_order_relaxed); if (e == 0) return i; if ((e >> 4) == p) return i; i = (i + 1) & mask; }
    }
};

enum { F_EXACT = 0, F_LOWER = 1, F_UPPER = 2 };

// ------------------------------------------------------------------ solver
struct Solver {
    bool stalemate_is_loss, use_race, use_sym;
    TT tt;
    std::atomic<unsigned long long> total_nodes{0};  // summed across threads for reporting
    unsigned long long minsub = 1;   // cache a node only if its subtree had >= minsub new nodes
    bool raceorder = false;          // race-aware move ordering (speed only)

    inline u128 keyof(const Board& b) { return use_sym ? canonical_packed(b) : pack(b.wp, b.bp, b.turn, b.ep, b.canpass); }

    // Fail-soft negamax alpha-beta.  Values in {-1,0,1}; call the root with a
    // wide window (-2,2) to get the exact value.  The transposition table stores
    // (value, EXACT/LOWER/UPPER); the passed-pawn race supplies exact leaves
    // under the loss-rule and proven +-window bounds under the draw-rule.
    int solve(const Board& b, int alpha, int beta) {
        const int alpha0 = alpha, beta0 = beta;
        u128 p = keyof(b);
        size_t idx = tt.probe(p);
        u128 e = tt.slots[idx].load(std::memory_order_relaxed);
        if (e != 0) {
            int code = (int)(e & 15), v = (code & 3) - 2, flag = code >> 2;
            if (flag == F_EXACT) return v;
            if (flag == F_LOWER) { if (v >= beta) return v; if (v > alpha) alpha = v; }
            else /* F_UPPER */   { if (v <= alpha) return v; if (v < beta) beta = v; }
            if (alpha >= beta) return v;
        }

        // Exact leaves -- cheap to recompute, so never cached.
        if (opp_pawns(b) == 0) return 1;
        if (my_pawns(b) == 0)  return -1;
        uint16_t moves[64];
        int nm = gen_moves(b, moves);
        if (nm == 0) return stalemate_is_loss ? -1 : 0;
        for (int i = 0; i < nm; ++i) if (is_touchdown(moves[i])) return 1;

        if (use_race) {
            int rv = race_value(b);   // +1: value>=0 ; -1: value<=0 ; NONE
            if (rv != NONE) {
                if (stalemate_is_loss) return rv;          // loss-rule: exact leaf
                // draw-rule: rv is a *bound* around 0.
                if (rv == 1) { if (0 >= beta) return 0; if (0 > alpha) alpha = 0; }
                else         { if (0 <= alpha) return 0; if (0 < beta) beta = 0; }
            }
        }

        unsigned long long nb = tl_nodes;
        ++tl_nodes;
        order_moves(b, moves, nm);
        int best = -2;
        for (int i = 0; i < nm; ++i) {
            Board c = apply_move(b, moves[i]);
            int cv = -solve(c, -beta, -alpha);
            if (cv > best) { best = cv; if (best > alpha) alpha = best; }
            if (alpha >= beta) break;   // alpha-beta cutoff
            if (best >= 1) break;       // +1 is the maximum value
        }

        // Cache only nodes whose subtree created >= minsub new nodes.
        if (tl_nodes - nb >= minsub) {
            int flag = (best <= alpha0) ? F_UPPER : (best >= beta0) ? F_LOWER : F_EXACT;
            u128 entry = (p << 4) | ((u128)flag << 2) | (u128)(best + 2);
            size_t idx2 = tt.probe(p);  // re-probe: children may have taken slots
            u128 e2 = tt.slots[idx2].load(std::memory_order_relaxed);
            if (e2 == 0) {
                // Claim the empty slot atomically so `count` is exact under races
                // (a plain store would let two racing threads both count it).
                u128 expected = 0;
                if (tt.slots[idx2].compare_exchange_strong(expected, entry, std::memory_order_relaxed)) {
                    size_t c = tt.count.fetch_add(1, std::memory_order_relaxed) + 1;
                    if ((c & ((1ULL << 25) - 1)) == 0)
                        fprintf(stderr, "  [progress] stored=%zu (%.1fGB)\n", c, (double)c * 16 / 1e9);
                    if (c * 10 > tt.cap * 9) { fprintf(stderr, "TT overflow (>90%% of 2^%zu). Increase --bits.\n", (size_t)__builtin_ctzll((unsigned long long)tt.cap)); exit(3); }
                }
                // if the CAS failed another thread claimed the slot: skip (benign)
            } else {
                // Non-empty: overwrite only with a more informative entry for the
                // same position (no count change). Every stored entry is a valid
                // bound/exact for p, so this is race-safe.
                int oc = (int)(e2 & 15), ov = (oc & 3) - 2, of = oc >> 2;
                if (of != F_EXACT && (flag == F_EXACT ||
                     (flag == F_LOWER && (of != F_LOWER || best > ov)) ||
                     (flag == F_UPPER && (of == F_UPPER && best < ov))))
                    tt.slots[idx2].store(entry, std::memory_order_relaxed);
            }
        }
        return best;
    }

    // ---- parallel driver: root-subtree splitting over a shared atomic TT ----
    // Collect distinct (canonical) non-terminal positions exactly `depth` plies
    // from the root; each becomes an independent work unit.
    void collect(const Board& b, int depth, std::unordered_set<u128, U128Hash>& seen, std::vector<Board>& out) {
        if (opp_pawns(b) == 0 || my_pawns(b) == 0) return;
        uint16_t moves[64];
        int nm = gen_moves(b, moves);
        if (nm == 0) return;
        if (depth == 0) { if (seen.insert(keyof(b)).second) out.push_back(b); return; }
        for (int i = 0; i < nm; ++i) {
            if (is_touchdown(moves[i])) continue;   // terminal child; handled in the final serial pass
            Board c = apply_move(b, moves[i]);
            collect(c, depth - 1, seen, out);
        }
    }

    // Solve `root` using `threads` workers.  Each worker solves whole task
    // subtrees serially; they share the TT, so the exact value is unchanged --
    // parallelism only reorders work and shares transpositions.
    int solve_parallel(const Board& root, int threads, int split_depth) {
        std::unordered_set<u128, U128Hash> seen;
        std::vector<Board> tasks;
        collect(root, split_depth, seen, tasks);
        fprintf(stderr, "  [parallel] %zu task subtrees, %d threads\n", tasks.size(), threads);
        std::atomic<size_t> next{0};
        auto worker = [&]() {
            tl_nodes = 0;
            while (true) {
                size_t i = next.fetch_add(1, std::memory_order_relaxed);
                if (i >= tasks.size()) break;
                solve(tasks[i], -2, 2);
            }
            total_nodes.fetch_add(tl_nodes, std::memory_order_relaxed);
        };
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t) pool.emplace_back(worker);
        for (auto& th : pool) th.join();
        // Final serial pass: recurses only the shallow top (< split_depth), then
        // hits the TT the workers filled.  Returns the exact root value.
        tl_nodes = 0;
        int v = solve(root, -2, 2);
        total_nodes.fetch_add(tl_nodes, std::memory_order_relaxed);
        return v;
    }

    // ---- perfect-play analysis (run after solve(); reuses the populated TT) ----
    static std::string uci(uint16_t m) {
        if (is_pass(m)) return "pass";
        auto sq = [](int s) { std::string r; r += char('a' + (s & 7)); r += char('1' + (s >> 3)); return r; };
        return sq(mv_from(m)) + sq(mv_to(m));
    }

    // Optimal first moves for the side to move (all value-preserving moves).
    std::string optimal_first_moves(const Board& b, int v) {
        uint16_t moves[64];
        int nm = gen_moves(b, moves);
        std::string out;
        for (int i = 0; i < nm; ++i) {
            int cv;
            if (is_touchdown(moves[i])) cv = 1;
            else { Board c = apply_move(b, moves[i]); cv = -solve(c, -2, 2); }
            if (cv == v) { if (!out.empty()) out += " "; out += uci(moves[i]); }
        }
        return out;
    }

    // Value of every legal move at `b`, from the mover's point of view.
    std::string move_values(const Board& b) {
        uint16_t moves[64];
        int nm = gen_moves(b, moves);
        std::string out;
        for (int i = 0; i < nm; ++i) {
            int cv;
            if (is_touchdown(moves[i])) cv = 1;
            else { Board c = apply_move(b, moves[i]); cv = -solve(c, -2, 2); }
            if (!out.empty()) out += " ";
            out += uci(moves[i]) + "=" + (cv > 0 ? "+1" : cv < 0 ? "-1" : "0");
        }
        return out;
    }

    // A perfect line: at each node take a value-preserving move (touchdown first).
    std::string principal_variation(const Board& root, int maxply = 100) {
        Board b = root;
        std::string out;
        for (int ply = 0; ply < maxply; ++ply) {
            if (opp_pawns(b) == 0 || my_pawns(b) == 0) break;
            uint16_t moves[64];
            int nm = gen_moves(b, moves);
            if (nm == 0) break;
            int v = solve(b, -2, 2);
            order_moves(b, moves, nm);
            int chosen = -1;
            for (int i = 0; i < nm && chosen < 0; ++i) {
                if (is_touchdown(moves[i])) { if (v == 1) chosen = i; continue; }
                Board c = apply_move(b, moves[i]);
                if (-solve(c, -2, 2) == v) chosen = i;
            }
            if (chosen < 0) chosen = 0;
            if (!out.empty()) out += " ";
            out += uci(moves[chosen]);
            bool td = is_touchdown(moves[chosen]);
            b = apply_move(b, moves[chosen]);
            if (td) break;
        }
        return out;
    }

    void order_moves(const Board& b, uint16_t* mv, int nm) {
        u64 opp = opp_pawns(b); int white = (b.turn == WHITE); int score[64];
        for (int i = 0; i < nm; ++i) {
            int to = mv_to(mv[i]); int s = 0;
            // Race-aware ordering (pure ordering: never changes a value): try
            // moves that leave the opponent in a proven-lost race first, so the
            // alpha-beta cutoff fires before the losing siblings are searched.
            if (raceorder && use_race) {
                Board c = apply_move(b, mv[i]);
                if (opp_pawns(c) == 0) s += 50000;          // captured last pawn
                else { int rv = race_value(c); if (rv == -1) s += 50000; else if (rv == 1) s -= 50000; }
            }
            if (mv_ep(mv[i]) || (opp & (1ULL << to))) s += 100;
            int r = to >> 3; s += white ? r : (7 - r); score[i] = s;
        }
        for (int i = 1; i < nm; ++i) { uint16_t m = mv[i]; int s = score[i]; int j = i - 1; while (j >= 0 && score[j] < s) { mv[j + 1] = mv[j]; score[j + 1] = score[j]; --j; } mv[j + 1] = m; score[j + 1] = s; }
    }
};


// ================================================================ analysis tools
static std::string to_fen(const Board& b) {
    std::string out;
    for (int r = 7; r >= 0; --r) {
        int run = 0;
        for (int f = 0; f < 8; ++f) {
            u64 bit = 1ULL << (r * 8 + f);
            char c = (b.wp & bit) ? 'P' : (b.bp & bit) ? 'p' : 0;
            if (!c) { ++run; continue; }
            if (run) { out += char('0' + run); run = 0; }
            out += c;
        }
        if (run) out += char('0' + run);
        if (r) out += '/';
    }
    out += (b.turn == WHITE) ? " w - " : " b - ";
    if (b.ep >= 0) { out += char('a' + (b.ep & 7)); out += char('1' + (b.ep >> 3)); } else out += "-";
    return out + " 0 1";
}

// Open-addressing map from a packed position (<= 103 bits) to a small payload
// (PAYLOAD_BITS bits), one 16-byte word per entry, single-threaded.
struct KeyMap {
    static const int PAYLOAD_BITS = 24;
    u128* slots = nullptr; size_t mask = 0, cap = 0, count = 0;
    void init(int bits) {
        cap = (size_t)1 << bits; mask = cap - 1;
        slots = (u128*)calloc(cap, sizeof(u128));
        if (!slots) { fprintf(stderr, "alloc failed for 2^%d slots\n", bits); exit(2); }
    }
    // Returns the slot for p (existing or empty).  Entry = ((p+1) << 24) | payload.
    inline size_t find(u128 p) const {
        size_t i = (size_t)hash128(p) & mask; u128 want = p + 1;
        while (true) { u128 e = slots[i]; if (e == 0 || (e >> PAYLOAD_BITS) == want) return i; i = (i + 1) & mask; }
    }
    inline bool has(size_t i) const { return slots[i] != 0; }
    inline unsigned payload(size_t i) const { return (unsigned)(slots[i] & ((1u << PAYLOAD_BITS) - 1)); }
    bool cache_only = false;   // true: when nearly full, drop new entries instead of aborting
    inline void put(size_t i, u128 p, unsigned payload) {
        if (slots[i] == 0) {
            if ((count + 1) * 10 > cap * 9) {
                if (cache_only) return;            // the table is a cache; losing an entry costs time only
                fprintf(stderr, "KeyMap overflow; increase --bits\n"); exit(3);
            }
            ++count;
        }
        slots[i] = ((p + 1) << PAYLOAD_BITS) | payload;
    }
};

// --racecheck: visit every position reachable from the start and compare each
// race-evaluator variant with the value found by search without the evaluator.
struct RaceCheck {
    Solver* truth; KeyMap seen; bool loss;
    unsigned long long npos = 0, fired[3] = {0, 0, 0}, wrong[3] = {0, 0, 0};
    void visit(const Board& b) {
        if (opp_pawns(b) == 0 || my_pawns(b) == 0) return;
        uint16_t moves[64]; int nm = gen_moves(b, moves);
        if (nm == 0) return;
        u128 k = truth->keyof(b);
        size_t i = seen.find(k);
        if (seen.has(i)) return;
        seen.put(i, k, 0);
        ++npos;
        bool td = false;
        for (int j = 0; j < nm; ++j) if (is_touchdown(moves[j])) td = true;
        if (!td) {
            int rv[3]; bool any = false;
            for (int m = 0; m < 3; ++m) { g_race_mode = m; rv[m] = race_value(b); if (rv[m] != NONE) any = true; }
            if (any) {
                int t = truth->solve(b, -2, 2);
                for (int m = 0; m < 3; ++m) {
                    if (rv[m] == NONE) continue;
                    ++fired[m];
                    bool ok = loss ? (t == rv[m]) : (rv[m] == 1 ? t >= 0 : t <= 0);
                    if (!ok) { if (wrong[m]++ < 3) printf("  mismatch mode=%d verdict=%d true=%d fen=%s\n", m, rv[m], t, to_fen(b).c_str()); }
                }
            }
        }
        for (int j = 0; j < nm; ++j) { if (is_touchdown(moves[j])) continue; visit(apply_move(b, moves[j])); }
    }
};

// --enumerate: count the positions reachable from the start (pawns on ranks
// 2-7; the position after a touchdown is not counted) and the longest game.
struct Enumerator {
    KeyMap map; bool use_sym;
    unsigned long long nonterminal = 0, terminal = 0, edges = 0;
    inline u128 keyof(const Board& b) { return use_sym ? canonical_packed(b) : pack(b.wp, b.bp, b.turn, b.ep, b.canpass); }
    // Longest number of plies playable from b.
    int visit(const Board& b) {
        u128 k = keyof(b);
        size_t i = map.find(k);
        if (map.has(i)) return (int)map.payload(i);
        uint16_t moves[64]; int nm = 0;
        bool term = (opp_pawns(b) == 0 || my_pawns(b) == 0);
        if (!term) { nm = gen_moves(b, moves); if (nm == 0) term = true; }
        if (term) { ++terminal; map.put(i, k, 0); return 0; }
        ++nonterminal; edges += nm;
        int best = 0;
        for (int j = 0; j < nm; ++j) {
            int len = is_touchdown(moves[j]) ? 1 : 1 + visit(apply_move(b, moves[j]));
            if (len > best) best = len;
        }
        map.put(map.find(k), k, (unsigned)best);   // re-find: children were inserted
        return best;
    }
};

// --dtw: depth to win.  For a decided position, the number of plies to the end
// of the game when the winner plays to finish as soon as possible and the loser
// to hold out as long as possible.  Computed by iterative deepening over the
// bound d on two mutually recursive predicates:
//   win_within(b,d):  the side to move can force a win in at most d plies;
//   lose_within(b,d): the side to move loses in at most d plies whatever it does.
// Each table entry holds four 6-bit numbers for its position:
//   wl: win_within is false for all d <= wl      wu: win_within is true for all d >= wu
//   ll: lose_within is false for all d <= ll     lu: lose_within is true for all d >= lu
// (63 = "not known to be true for any d").  The race evaluator is used only for
// what it proves: a side that cannot lose is never lose_within, and a side that
// cannot win is never win_within.
struct Dtw {
    KeyMap map; bool loss; bool use_race = true; bool use_sym = true;
    unsigned long long nodes = 0;
    static const int UNK = 63;
    inline u128 keyof(const Board& b) { return use_sym ? canonical_packed(b) : pack(b.wp, b.bp, b.turn, b.ep, b.canpass); }
    struct E { int wl, wu, ll, lu; };
    static inline unsigned enc(const E& e) { return (unsigned)(e.wl | (e.wu << 6) | (e.ll << 12) | (e.lu << 18)); }
    inline E get(size_t i) const {
        if (!map.has(i)) return E{0, UNK, 0, UNK};
        unsigned v = map.payload(i); return E{(int)(v & 63), (int)((v >> 6) & 63), (int)((v >> 12) & 63), (int)((v >> 18) & 63)};
    }
    int mind = 2;   // queries with d < mind are neither looked up nor stored (--dtw-mind)
    void update(u128 k, bool win_q, int d, bool res) {
        if (d < mind) return;
        size_t i = map.find(k); E e = get(i);
        if (win_q) { if (res) { if (d < e.wu) e.wu = d; } else if (d > e.wl) e.wl = d; }
        else       { if (res) { if (d < e.lu) e.lu = d; } else if (d > e.ll) e.ll = d; }
        map.put(i, k, enc(e));
    }
    void order(const Board& b, uint16_t* mv, int nm) {
        u64 opp = opp_pawns(b); int white = (b.turn == WHITE); int score[64];
        for (int i = 0; i < nm; ++i) {
            int to = mv_to(mv[i]); int s = 0;
            if (!is_pass(mv[i])) { if (mv_ep(mv[i]) || (opp & (1ULL << to))) s += 100; int r = to >> 3; s += white ? r : (7 - r); }
            score[i] = s;
        }
        for (int i = 1; i < nm; ++i) { uint16_t m = mv[i]; int sc = score[i]; int j = i - 1; while (j >= 0 && score[j] < sc) { mv[j + 1] = mv[j]; score[j + 1] = score[j]; --j; } mv[j + 1] = m; score[j + 1] = sc; }
    }
    bool win_within(const Board& b, int d) {
        if (opp_pawns(b) == 0) return true;          // already won
        if (my_pawns(b) == 0) return false;
        if (d <= 0) return false;
        uint16_t moves[64]; int nm = gen_moves(b, moves);
        if (nm == 0) return false;
        for (int i = 0; i < nm; ++i) if (is_touchdown(moves[i])) return true;
        if (d == 1) {   // only a capture of the last enemy pawn (or a stalemating move, loss rule) wins in one
            for (int i = 0; i < nm; ++i) if (lose_within(apply_move(b, moves[i]), 0)) return true;
            return false;
        }
        u128 k = 0; E e{0, UNK, 0, UNK};
        if (d >= mind) { k = keyof(b); e = get(map.find(k)); }
        if (d >= e.wu) return true;
        if (d <= e.wl) return false;
        if (use_race && race_value(b) == -1) { update(k, true, UNK - 1, false); return false; }   // cannot win at all
        ++nodes;
        order(b, moves, nm);
        bool res = false;
        for (int i = 0; i < nm && !res; ++i) if (lose_within(apply_move(b, moves[i]), d - 1)) res = true;
        update(k, true, d, res);
        return res;
    }
    bool lose_within(const Board& b, int d) {
        if (opp_pawns(b) == 0) return false;
        if (my_pawns(b) == 0) return true;            // already lost
        uint16_t moves[64]; int nm = gen_moves(b, moves);
        if (nm == 0) return loss;                     // no move: lost only under the loss rule
        if (d <= 0) return false;
        for (int i = 0; i < nm; ++i) if (is_touchdown(moves[i])) return false;
        u128 k = 0; E e{0, UNK, 0, UNK};
        if (d >= mind) { k = keyof(b); e = get(map.find(k)); }
        if (d >= e.lu) return true;
        if (d <= e.ll) return false;
        if (use_race && race_value(b) == 1) { update(k, false, UNK - 1, false); return false; }   // cannot lose at all
        ++nodes;
        order(b, moves, nm);
        bool res = true;
        for (int i = 0; i < nm && res; ++i) if (!win_within(apply_move(b, moves[i]), d - 1)) res = false;
        update(k, false, d, res);
        return res;
    }
    // Exact depth to win (side to move wins) or to loss; -1 if not within maxd.
    int dtw_win(const Board& b, int maxd)  { for (int d = 0; d <= maxd; ++d) if (win_within(b, d)) return d; return -1; }
    int dtw_lose(const Board& b, int maxd) { for (int d = 0; d <= maxd; ++d) if (lose_within(b, d)) return d; return -1; }
    // A line in which the winner always takes a fastest win and the loser a
    // longest defence.  `d` = exact depth of `b`; `winner_to_move` says who moves.
    std::string line(Board b, int d, bool winner_to_move) {
        std::string out;
        while (d > 0) {
            uint16_t moves[64]; int nm = gen_moves(b, moves);
            order(b, moves, nm);
            int chosen = -1;
            if (winner_to_move) {
                for (int i = 0; i < nm && chosen < 0; ++i) {
                    if (is_touchdown(moves[i])) { chosen = i; break; }
                    if (lose_within(apply_move(b, moves[i]), d - 1)) chosen = i;
                }
            } else {
                for (int i = 0; i < nm && chosen < 0; ++i) {
                    if (is_touchdown(moves[i])) continue;
                    Board c = apply_move(b, moves[i]);
                    if (win_within(c, d - 1) && !win_within(c, d - 2)) chosen = i;
                }
            }
            if (chosen < 0) { out += " ??"; break; }
            if (!out.empty()) out += " ";
            out += Solver::uci(moves[chosen]);
            if (is_touchdown(moves[chosen])) break;
            b = apply_move(b, moves[chosen]);
            --d; winner_to_move = !winner_to_move;
        }
        return out;
    }
};

static Board parse_fen(const std::string& fen) {
    Board b; b.wp = 0; b.bp = 0; b.turn = WHITE; b.ep = -1; b.canpass = 1;
    std::istringstream ss(fen);
    std::string place, turn = "w", ep = "-", tmp;
    ss >> place >> turn >> tmp >> ep;
    int rank = 7, file = 0;
    for (char c : place) {
        if (c == '/') { rank--; file = 0; }
        else if (isdigit((unsigned char)c)) file += c - '0';
        else { int sq = rank * 8 + file; if (c == 'P') b.wp |= 1ULL << sq; else if (c == 'p') b.bp |= 1ULL << sq; file++; }
    }
    b.turn = (turn == "b") ? BLACK : WHITE;
    if (ep.size() >= 2 && ep[0] != '-') b.ep = (ep[1] - '1') * 8 + (ep[0] - 'a');
    return b;
}

static int g_boardmirror = 0;   // --boardmirror: use the plain 8-file mirror (the pre-revision behaviour)
static Board start_board(int n, const std::string& justify) {
    int space = 8 - n, left;
    if (justify == "left") left = 0; else if (justify == "right") left = space; else left = space / 2;
    if (!g_boardmirror) {
        g_strip = 0; for (int f = left; f < left + n; ++f) g_strip |= FILE_A << f;
        g_mirror_shift = 8 - n - 2 * left;
    }
    Board b; b.wp = 0; b.bp = 0; b.turn = WHITE; b.ep = -1; b.canpass = 1;
    for (int f = left; f < left + n; ++f) { b.wp |= 1ULL << (8 + f); b.bp |= 1ULL << (8 * (g_K - 2) + f); }
    return b;
}

static int default_bits(int n) {
    switch (n) { case 8: return 32; case 7: return 29; case 6: return 26; case 5: return 23; default: return 20; }
}

// --dtw checkpoints (--ckpt=FILE, --resume=FILE).  After each completed depth
// the whole depth-to-win table is written to FILE.tmp and renamed to FILE, so
// FILE is always a complete snapshot.  The header records the parameters of the
// search; a resume is refused unless they match.
struct DtwCkptHeader {
    char magic[8];
    int32_t n, K, loss, noep, pass, colorsym, use_sym, use_race, mind, bits, d_next, pad;
    uint64_t nodes, count;
    char fen[120];
};
static DtwCkptHeader dtw_header(int n, bool loss, bool use_sym, bool use_race, int mind, int bits, const std::string& fen) {
    DtwCkptHeader h; memset(&h, 0, sizeof h); memcpy(h.magic, "PAWNDTW1", 8);
    h.n = n; h.K = g_K; h.loss = loss; h.noep = g_noep; h.pass = g_pass; h.colorsym = g_colorsym;
    h.use_sym = use_sym; h.use_race = use_race; h.mind = mind; h.bits = bits;
    strncpy(h.fen, fen.c_str(), sizeof h.fen - 1);
    return h;
}
static bool same_search(const DtwCkptHeader& a, const DtwCkptHeader& b) {
    return !memcmp(a.magic, b.magic, 8) && a.n == b.n && a.K == b.K && a.loss == b.loss && a.noep == b.noep &&
           a.pass == b.pass && a.colorsym == b.colorsym && a.use_sym == b.use_sym && a.use_race == b.use_race &&
           a.mind == b.mind && a.bits == b.bits && !strncmp(a.fen, b.fen, sizeof a.fen);
}
static bool dtw_save(const std::string& path, DtwCkptHeader h, const KeyMap& m, int d_next, unsigned long long nodes) {
    h.d_next = d_next; h.nodes = nodes; h.count = m.count;
    std::string tmp = path + ".tmp";
    FILE* f = fopen(tmp.c_str(), "wb");
    if (!f) { fprintf(stderr, "checkpoint: cannot open %s\n", tmp.c_str()); return false; }
    bool ok = fwrite(&h, sizeof h, 1, f) == 1;
    const size_t CH = (size_t)1 << 24;
    for (size_t i = 0; ok && i < m.cap; i += CH) { size_t k = std::min(CH, m.cap - i); ok = fwrite(m.slots + i, sizeof(u128), k, f) == k; }
    ok = ok && fflush(f) == 0 && fsync(fileno(f)) == 0;
    ok = (fclose(f) == 0) && ok;
    if (!ok || rename(tmp.c_str(), path.c_str()) != 0) { fprintf(stderr, "checkpoint: write failed for %s\n", path.c_str()); return false; }
    return true;
}
static bool dtw_load(const std::string& path, const DtwCkptHeader& want, KeyMap& m, int& d_next, unsigned long long& nodes) {
    FILE* f = fopen(path.c_str(), "rb");
    if (!f) { fprintf(stderr, "resume: cannot open %s\n", path.c_str()); return false; }
    DtwCkptHeader h;
    if (fread(&h, sizeof h, 1, f) != 1 || !same_search(h, want)) { fprintf(stderr, "resume: %s does not match this search\n", path.c_str()); fclose(f); return false; }
    const size_t CH = (size_t)1 << 24; bool ok = true;
    for (size_t i = 0; ok && i < m.cap; i += CH) { size_t k = std::min(CH, m.cap - i); ok = fread(m.slots + i, sizeof(u128), k, f) == k; }
    fclose(f);
    if (!ok) { fprintf(stderr, "resume: %s is truncated\n", path.c_str()); return false; }
    m.count = h.count; d_next = h.d_next; nodes = h.nodes;
    return true;
}

int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "usage: pawnsolver <n> <loss|draw> [--no-race] [--no-sym] [--colorsym] [--justify=left] [--bits=K]\n"); return 1; }
    init_tables();
    int n = atoi(argv[1]);
    bool loss = (std::string(argv[2]) == "loss");
    bool use_race = true, use_sym = true;
    std::string justify = "left";
    int bits = -1;
    unsigned long long minsub = 1;
    bool raceorder = false;
    bool want_pv = false, serve = false, depthstats = false, racecheck = false, enumerate = false, dtw = false;
    int dtw_first = 0, dtw_mind = 2; std::string dtw_fen, dtw_ckpt, dtw_resume; double ckpt_every = 1800;
    long long racefuzz = 0;
    long long sampledepth = 0;
    int threads = 1, split_depth = 3;
    for (int i = 3; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--no-race") use_race = false;
        else if (a == "--race=reach") g_race_mode = RACE_REACH;
        else if (a == "--race=triangle") g_race_mode = RACE_TRIANGLE;
        else if (a == "--race=cone") g_race_mode = RACE_CONE;
        else if (a.rfind("--race=", 0) == 0) { fprintf(stderr, "unknown %s (reach|triangle|cone)\n", a.c_str()); return 1; }
        else if (a == "--no-sym") use_sym = false;
        else if (a == "--boardmirror") g_boardmirror = 1;
        else if (a == "--colorsym") g_colorsym = 1;
        else if (a.rfind("--justify=", 0) == 0) justify = a.substr(10);
        else if (a.rfind("--bits=", 0) == 0) bits = atoi(a.c_str() + 7);
        else if (a.rfind("--minsub=", 0) == 0) minsub = strtoull(a.c_str() + 9, nullptr, 10);
        else if (a == "--raceorder") raceorder = true;
        else if (a == "--pv") want_pv = true;
        else if (a == "--noep") g_noep = 1;
        else if (a.rfind("--ranks=", 0) == 0) { g_K = atoi(a.c_str() + 8); if (g_K < 4 || g_K > 8) { fprintf(stderr, "--ranks must be 4..8\n"); return 1; } }
        else if (a == "--pass") g_pass = 1;
        else if (a == "--serve") serve = true;
        else if (a == "--depthstats") depthstats = true;
        else if (a == "--racecheck") racecheck = true;
        else if (a.rfind("--racefuzz=", 0) == 0) racefuzz = strtoll(a.c_str() + 11, nullptr, 10);
        else if (a == "--enumerate") enumerate = true;
        else if (a == "--dtw") dtw = true;
        else if (a == "--dtw-first") { dtw = true; dtw_first = 1; }
        else if (a.rfind("--fen=", 0) == 0) dtw_fen = a.substr(6);
        else if (a.rfind("--ckpt=", 0) == 0) dtw_ckpt = a.substr(7);
        else if (a.rfind("--resume=", 0) == 0) dtw_resume = a.substr(9);
        else if (a.rfind("--ckpt-every=", 0) == 0) ckpt_every = atof(a.c_str() + 13);
        else if (a.rfind("--dtw-mind=", 0) == 0) dtw_mind = atoi(a.c_str() + 11);
        else if (a.rfind("--sampledepth=", 0) == 0) sampledepth = strtoll(a.c_str() + 14, nullptr, 10);
        else if (a.rfind("--threads=", 0) == 0) threads = atoi(a.c_str() + 10);
        else if (a.rfind("--splitdepth=", 0) == 0) split_depth = atoi(a.c_str() + 13);
    }
    if (bits < 0) bits = default_bits(n);

    Board b = start_board(n, justify);
    if (g_K != 8) {
        printf("board ranks=%d\n", g_K);
        if (racefuzz > 0) { fprintf(stderr, "--racefuzz assumes eight ranks\n"); return 1; }
    }


    if (racecheck || racefuzz > 0) {
        // Truth = alpha-beta search without the race evaluator.
        Solver truth; truth.stalemate_is_loss = loss; truth.use_race = false; truth.use_sym = use_sym; truth.minsub = minsub;
        truth.tt.init(bits);
        RaceCheck rc; rc.truth = &truth; rc.loss = loss;
        static const char* names[3] = {"reach", "triangle", "cone"};
        if (racecheck) {
            rc.seen.init(bits);
            rc.visit(b);
            printf("n=%d rule=%s%s%s racecheck positions=%llu\n", n, loss ? "loss" : "draw", g_pass ? " pass" : "", g_noep ? " noep" : "", rc.npos);
        } else {
            // Random positions (not necessarily reachable): 1..n pawns per side on
            // ranks 2-7 of all eight files, random side to move, no en-passant right.
            g_strip = ~0ULL; g_mirror_shift = 0;
            unsigned long long rng = 0x2545F4914F6CDD1DULL;
            auto nr = [&]() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; };
            for (long long g = 0; g < racefuzz; ++g) {
                Board x; x.wp = 0; x.bp = 0; x.ep = -1; x.canpass = 1; x.turn = (int8_t)(nr() & 1);
                int nw = 1 + (int)(nr() % n), nbk = 1 + (int)(nr() % n);
                while (__builtin_popcountll(x.wp) < nw) { int sq = 8 + (int)(nr() % 48); if (!((x.wp | x.bp) >> sq & 1)) x.wp |= 1ULL << sq; }
                while (__builtin_popcountll(x.bp) < nbk) { int sq = 8 + (int)(nr() % 48); if (!((x.wp | x.bp) >> sq & 1)) x.bp |= 1ULL << sq; }
                uint16_t mv[64]; int nm = gen_moves(x, mv); if (nm == 0) continue;
                bool td = false; for (int j = 0; j < nm; ++j) if (is_touchdown(mv[j])) td = true;
                if (td) continue;
                ++rc.npos;
                int rv[3]; bool any = false;
                for (int m = 0; m < 3; ++m) { g_race_mode = m; rv[m] = race_value(x); if (rv[m] != NONE) any = true; }
                if (!any) continue;
                int t = truth.solve(x, -2, 2);
                for (int m = 0; m < 3; ++m) {
                    if (rv[m] == NONE) continue;
                    ++rc.fired[m];
                    bool ok = loss ? (t == rv[m]) : (rv[m] == 1 ? t >= 0 : t <= 0);
                    if (!ok) { if (rc.wrong[m]++ < 3) printf("  mismatch mode=%s verdict=%d true=%d fen=%s\n", names[m], rv[m], t, to_fen(x).c_str()); }
                }
            }
            printf("maxpawns=%d rule=%s racefuzz positions=%llu\n", n, loss ? "loss" : "draw", rc.npos);
        }
        for (int m = 0; m < 3; ++m)
            printf("  evaluator=%-8s decided=%llu (%.2f%%) contradicted_by_search=%llu\n", names[m], rc.fired[m],
                   rc.npos ? 100.0 * rc.fired[m] / rc.npos : 0.0, rc.wrong[m]);
        return 0;
    }

    if (enumerate) {
        Enumerator en; en.use_sym = use_sym; en.map.init(bits);
        auto t0 = std::chrono::steady_clock::now();
        int longest = en.visit(b);
        double dt = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        printf("n=%d enumerate sym=%d colorsym=%d%s%s positions=%llu (nonterminal=%llu terminal=%llu) moves=%llu meanbranch=%.3f longest_game=%d %.1fs\n",
               n, use_sym, g_colorsym, g_pass ? " pass" : "", g_noep ? " noep" : "", en.nonterminal + en.terminal, en.nonterminal, en.terminal,
               en.edges, en.nonterminal ? (double)en.edges / en.nonterminal : 0.0, longest, dt);
        return 0;
    }

    if (dtw) {
        Dtw D; D.loss = loss; D.use_race = use_race; D.use_sym = use_sym; D.map.init(bits);
        D.map.cache_only = true; D.mind = dtw_mind;
        Board root = dtw_fen.empty() ? b : parse_fen(dtw_fen);
        auto t0 = std::chrono::steady_clock::now();
        const int MAXD = 62;
        if ((!dtw_ckpt.empty() || !dtw_resume.empty()) && dtw_first) { fprintf(stderr, "--ckpt/--resume need a single root (not --dtw-first)\n"); return 1; }
        DtwCkptHeader hdr = dtw_header(n, loss, use_sym, use_race, dtw_mind, bits, dtw_fen);
        int d_start = 0; double last_ckpt = 0;
        if (!dtw_resume.empty()) {
            if (!dtw_load(dtw_resume, hdr, D.map, d_start, D.nodes)) return 4;
            fprintf(stderr, "  [dtw] resumed from %s at d=%d nodes=%llu stored=%zu\n", dtw_resume.c_str(), d_start, D.nodes, D.map.count);
        }
        auto report = [&](const Board& x, const std::string& tag) {
            // Deepen both predicates together; the first to succeed decides.
            // Depths below d_start were shown undecided before the checkpoint.
            int res = 0, d = 0;
            for (d = d_start; d <= MAXD; ++d) {
                if (D.win_within(x, d)) { res = 1; break; }
                if (D.lose_within(x, d)) { res = -1; break; }
                fprintf(stderr, "  [dtw %s] undecided at d=%d nodes=%llu stored=%zu %.0fs\n", tag.c_str(), d, D.nodes, D.map.count,
                        std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
                // A checkpoint costs a write of the whole table, so it is taken only
                // after a depth that ends at least ckpt_every seconds after the last one.
                double now = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                if (!dtw_ckpt.empty() && now - last_ckpt >= ckpt_every && dtw_save(dtw_ckpt, hdr, D.map, d + 1, D.nodes) && ((last_ckpt = now), true))
                    fprintf(stderr, "  [dtw %s] checkpoint written, next d=%d %.0fs\n", tag.c_str(), d + 1,
                            std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
            }
            double dt = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            if (res == 0) { printf("n=%d rule=%s dtw %s: no forced win for either side within %d plies\n", n, loss ? "loss" : "draw", tag.c_str(), MAXD); return; }
            const char* who = ((res == 1) == (x.turn == WHITE)) ? "WHITE" : "BLACK";
            printf("n=%d rule=%s dtw %s: %s wins in %d plies nodes=%llu stored=%zu %.1fs\n", n, loss ? "loss" : "draw", tag.c_str(), who, d, D.nodes, D.map.count, dt);
            printf("dtwline %s: %s\n", tag.c_str(), D.line(x, d, res == 1).c_str());
            fflush(stdout);
        };
        if (!dtw_first) report(root, "root");
        else {
            uint16_t fm[64]; int nfm = gen_moves(root, fm);
            for (int i = 0; i < nfm; ++i) { if (is_touchdown(fm[i])) continue; report(apply_move(root, fm[i]), "after " + Solver::uci(fm[i])); }
        }
        return 0;
    }

    if (sampledepth > 0) {
        // Monte-Carlo estimate of game depth: play uniform-random legal games from
        // the start to a terminal (touchdown, all-captured, or no legal move) and
        // record the number of plies. Game length is a property of the game graph,
        // so it does not depend on the loss/draw rule.
        unsigned long long rng = 88172645463325252ULL;
        auto nr = [&]() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; };
        double sum = 0, sumsq = 0; int mx = 0;
        double bsum = 0, blogsum = 0; unsigned long long bcnt = 0; int bmax = 0;
        for (long long g = 0; g < sampledepth; ++g) {
            Board cur = b; int d = 0;
            for (;;) {
                if (opp_pawns(cur) == 0 || my_pawns(cur) == 0) break;   // all captured
                uint16_t mv[64]; int nm = gen_moves(cur, mv);
                if (nm == 0) break;                                     // no legal move
                bsum += nm; blogsum += std::log10((double)nm); ++bcnt; if (nm > bmax) bmax = nm;
                uint16_t m = mv[nr() % nm];
                ++d;
                if (is_touchdown(m)) break;                            // reached last rank
                cur = apply_move(cur, m);
            }
            sum += d; sumsq += (double)d * d; if (d > mx) mx = d;
        }
        double mean = sum / sampledepth, var = sumsq / sampledepth - mean * mean;
        // meanbranch: mean number of legal moves over the positions met in the
        // random games; log10tree: mean over games of sum(log10(moves)), i.e. the
        // log of the geometric-mean number of move sequences per game.
        printf("n=%d sampledepth samples=%lld maxdepth=%d meandepth=%.2f stddepth=%.2f meanbranch=%.3f maxbranch=%d log10_b^d=%.1f log10tree=%.1f\n",
               n, sampledepth, mx, mean, var > 0 ? std::sqrt(var) : 0.0, bsum / bcnt, bmax,
               mean * std::log10(bsum / bcnt), blogsum / sampledepth);
        return 0;
    }

    if (depthstats) {
        // BFS from the start over the reachable (canonical) position graph.
        // A position's depth is its minimum ply-distance from the start; this is
        // a property of the game graph and does not depend on the loss/draw rule.
        auto keyf = [&](const Board& x){ return use_sym ? canonical_packed(x)
                                                        : pack(x.wp, x.bp, x.turn, x.ep, x.canpass); };
        std::unordered_map<u128, int, U128Hash> dist;
        dist.reserve(1u << 20);
        dist[keyf(b)] = 0;
        std::vector<Board> frontier{b};
        int depth = 0;
        while (!frontier.empty()) {
            std::vector<Board> next;
            for (const Board& cur : frontier) {
                if (opp_pawns(cur) == 0 || my_pawns(cur) == 0) continue;  // terminal
                uint16_t mv[64]; int nm = gen_moves(cur, mv);
                for (int i = 0; i < nm; ++i) {
                    Board c = apply_move(cur, mv[i]);
                    u128 k = keyf(c);
                    if (dist.emplace(k, depth + 1).second) {              // first (=min) time seen
                        bool terminal = is_touchdown(mv[i]) || opp_pawns(c) == 0 || my_pawns(c) == 0;
                        if (!terminal) next.push_back(c);
                    }
                }
            }
            frontier.swap(next);
            ++depth;
        }
        double sum = 0, sumsq = 0; int mx = 0; size_t cnt = dist.size();
        for (const auto& kv : dist) { int d = kv.second; sum += d; sumsq += (double)d * d; if (d > mx) mx = d; }
        double mean = sum / cnt, var = sumsq / cnt - mean * mean, sd = var > 0 ? std::sqrt(var) : 0.0;
        printf("n=%d depthstats positions=%zu maxdepth=%d meandepth=%.2f stddepth=%.2f\n",
               n, cnt, mx, mean, sd);
        return 0;
    }

    Solver s; s.stalemate_is_loss = loss; s.use_race = use_race; s.use_sym = use_sym; s.minsub = minsub; s.raceorder = raceorder;
    s.tt.init(bits);

    auto t0 = std::chrono::steady_clock::now();
    int v;
    if (threads > 1) v = s.solve_parallel(b, threads, split_depth);
    else { v = s.solve(b, -2, 2); s.total_nodes.store(tl_nodes); }
    auto t1 = std::chrono::steady_clock::now();
    double dt = std::chrono::duration<double>(t1 - t0).count();

    unsigned long long visits = s.total_nodes.load();
    size_t stored = s.tt.count.load();
    const char* lab = v > 0 ? "WHITE wins" : (v < 0 ? "BLACK wins" : "DRAW");
    double gb = (double)stored * 16.0 / 1e9;
    printf("n=%d rule=%s justify=%s sym=%d colorsym=%d race=%d minsub=%llu threads=%d value=%d (%s) stored=%zu (%.1fGB) visits=%llu %.2fs (%.1fM/s)\n",
           n, loss ? "loss" : "draw", justify.c_str(), use_sym, g_colorsym, use_race, minsub, threads,
           v, lab, stored, gb, visits, dt, visits / dt / 1e6);
    if (want_pv) {
        printf("optimal_first_moves: %s\n", s.optimal_first_moves(b, v).c_str());
        printf("first_move_values: %s\n", s.move_values(b).c_str());
        printf("pv: %s\n", s.principal_variation(b).c_str());
        // A line for each optimal first move (e.g. both 1.c4 and 1.b4 at n=8).
        uint16_t fm[64]; int nfm = gen_moves(b, fm);
        for (int i = 0; i < nfm; ++i) {
            int cv = is_touchdown(fm[i]) ? 1 : -s.solve(apply_move(b, fm[i]), -2, 2);
            if (cv == v) printf("pvfirst %s: %s %s\n", Solver::uci(fm[i]).c_str(),
                                Solver::uci(fm[i]).c_str(), s.principal_variation(apply_move(b, fm[i])).c_str());
        }
    }

    if (serve) {
        // Move server: the root solve above filled the TT with all positions
        // reachable from the start. Read a kingless FEN per line, reply with a
        // random value-preserving (optimal) move in UCI, or "none"/"terminal".
        unsigned long long rng = 88172645463325252ULL;
        auto next_rand = [&]() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; };
        int cur_canpass = 1;   // --pass: whether the queried side may pass (set via "cp <0|1>")
        std::cout << "READY" << std::endl;
        std::string line;
        while (std::getline(std::cin, line)) {
            if (line.rfind("seed ", 0) == 0) { rng = strtoull(line.c_str() + 5, nullptr, 10) | 1ULL; std::cout << "ok" << std::endl; continue; }
            if (line.rfind("cp ", 0) == 0) { cur_canpass = (line.substr(3) == "0") ? 0 : 1; std::cout << "ok" << std::endl; continue; }
            if (line == "quit") break;
            if (line.empty()) continue;
            // "eval <fen>" -> the exact value from the side to move (+1/0/-1).
            if (line.rfind("eval ", 0) == 0) {
                Board eb = parse_fen(line.substr(5)); eb.canpass = cur_canpass;
                std::cout << s.solve(eb, -2, 2) << std::endl; continue;
            }
            // "opts <fen>" -> all value-preserving moves; "<fen>" -> one random one.
            bool want_opts = (line.rfind("opts ", 0) == 0);
            Board pb = parse_fen(want_opts ? line.substr(5) : line); pb.canpass = cur_canpass;
            if (opp_pawns(pb) == 0 || my_pawns(pb) == 0) { std::cout << "terminal" << std::endl; continue; }
            uint16_t moves[64];
            int nm = gen_moves(pb, moves);
            if (nm == 0) { std::cout << "none" << std::endl; continue; }
            int pv2 = s.solve(pb, -2, 2);
            std::vector<uint16_t> opts;
            for (int i = 0; i < nm; ++i) {
                int cv;
                if (is_touchdown(moves[i])) cv = 1;
                else { Board c = apply_move(pb, moves[i]); cv = -s.solve(c, -2, 2); }
                if (cv == pv2) opts.push_back(moves[i]);
            }
            if (want_opts) {
                std::string out;
                for (uint16_t m : opts) { if (!out.empty()) out += " "; out += Solver::uci(m); }
                std::cout << out << std::endl;
            } else {
                std::cout << Solver::uci(opts[next_rand() % opts.size()]) << std::endl;
            }
        }
        return 0;
    }
    return 0;
}
