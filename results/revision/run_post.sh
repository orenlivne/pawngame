#!/bin/zsh
# Follow-up batch; starts when run_all.sh has finished.
cd "$(dirname "$0")/../.."
B=./src/cpp/pawnsolver_par; O=results/revision; T=18
export PYTHONPATH=$PWD/src PAWN_SRV=$PWD/src/cpp/pawnsolver_par
hdr(){ echo "### $*" | tee -a $O/progress.log; }
while ! grep -q "ALL DONE" $O/progress.log; do sleep 30; done

# ---- E. Stockfish play-test ----
bits(){ case $1 in 8) echo 31;; 7) echo 30;; 6) echo 27;; *) echo 24;; esac; }
sf(){ hdr "SF n=$1 rule=$2 $3"; python3 -m pawn.exact.play_batch_cpp $1 $2 --games 100 --depth 12 --side auto \
        --extra "--colorsym --minsub=16 --bits=$(bits $1) --threads=$T" 2>>$O/stderr.log >> $O/stockfish.txt; }
for n in 1 2 3 4 5 6 7; do sf $n loss; sf $n draw; done
sf 8 loss

# ---- F. race test: larger exhaustive checks and random positions ----
for extra in "--pass" "--noep"; do for r in loss draw; do
  hdr "RACECHECK n=5 $r $extra"; $B 5 $r --colorsym --racecheck --bits=27 ${=extra} >> $O/racecheck_more.txt 2>>$O/stderr.log
done; done
for r in loss draw; do
  hdr "RACEFUZZ $r"; $B 6 $r --racefuzz=20000000 --bits=28 >> $O/racecheck_more.txt 2>>$O/stderr.log
done
for r in loss draw; do
  hdr "RACECHECK n=6 $r"; $B 6 $r --colorsym --racecheck --bits=30 --minsub=4 >> $O/racecheck_more.txt 2>>$O/stderr.log
done

# ---- F2. n=8 with the race test switched off (values must not depend on it) ----
bign(){ # rule minsub...
  local r=$1; shift
  for ms in "$@"; do
    hdr "SOLVE n=8 rule=$r minsub=$ms --no-race"
    echo "### SOLVE n=8 rule=$r minsub=$ms --no-race" >> $O/solves_n8_norace.txt
    $B 8 $r --colorsym --threads=$T --minsub=$ms --bits=31 --no-race --pv 2>>$O/stderr.log | grep -v '^pvfirst' >> $O/solves_n8_norace.txt
    [ ${pipestatus[1]} -eq 0 ] && return
    echo "### (table overflow at minsub=$ms)" >> $O/solves_n8_norace.txt
  done
}
bign draw 1024 4096 16384
bign loss 256 1024 4096 16384

# ---- G. depth to win, n=7 and n=8 (serial; may be long) ----
hdr "DTW n=7 loss"; $B 7 loss --colorsym --dtw --dtw-mind=4 --bits=31 >> $O/dtw.txt 2>>$O/dtw_progress.log
hdr "DTW n=8 loss"; $B 8 loss --colorsym --dtw --dtw-mind=4 --bits=31 >> $O/dtw.txt 2>>$O/dtw_progress.log
hdr "DTW n=8 draw"; $B 8 draw --colorsym --dtw --dtw-mind=4 --bits=31 >> $O/dtw.txt 2>>$O/dtw_progress.log
hdr "POST DONE"
