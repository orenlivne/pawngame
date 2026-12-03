#!/bin/bash
# GCP VM startup script for the journal revision: build the solver with the
# corrected race test and run every experiment of the revised paper on one
# n2-highmem-32.  Results go to gs://$BUCKET/revision/ after every step (and
# every 10 minutes), never touching the files of the first submission.  The VM
# deletes itself at the end; --max-run-duration on the instance is the backstop.
set -x
exec > /var/log/pawn-rev.log 2>&1
meta(){ curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
BUCKET=$(meta attributes/bucket); NAME=$(meta name); ZONE=$(meta zone | awk -F/ '{print $NF}')
DST=gs://$BUCKET/revision
O=/root/out; mkdir -p $O
push(){ cp /var/log/pawn-rev.log $O/vm.log; gsutil -q -m rsync $O $DST/ ; }
hdr(){ echo "### $* $(date -u +%H:%M:%S)" >> $O/progress.log; push; }

export DEBIAN_FRONTEND=noninteractive PATH=/usr/games:$PATH
apt-get update -y
apt-get install -y clang stockfish python3-pip
pip3 install --break-system-packages python-chess 2>/dev/null || pip3 install python-chess

cd /root
gsutil cp $DST/pawngame.tar.gz . && tar xzf pawngame.tar.gz && cd pawngame
B=$PWD/src/cpp/pawnsolver_par
if ! clang++ -O3 -std=c++17 -pthread -mcx16 -latomic -o $B src/cpp/pawnsolver_par.cpp 2>$O/build.err; then
  echo "BUILD_FAIL" > $O/machine.txt; push; gcloud compute instances delete $NAME --zone $ZONE --quiet; exit 1
fi
export PAWN_SRV=$B PYTHONPATH=$PWD/src
T=$(nproc)
{ echo "BUILD_OK"; echo "machine: ${T} vCPU, $(free -g | awk '/Mem/{print $2}') GB, $(lscpu | grep 'Model name' | sed 's/.*: *//')";
  echo "started: $(date -u)"; clang++ --version | head -1; echo "stockfish: $(echo quit | stockfish | head -1)";
  python3 -c "import chess; print('python-chess', chess.__version__)"; } > $O/machine.txt
# smoke test: the reviewer's counterexample must be a win for the side to move
printf 'eval 8/2p5/1P6/8/P7/8/8/8 b - - 0 1\nquit\n' | $B 1 loss --serve | tail -1 | sed 's/^/counterexample (Black to move) value: /' >> $O/machine.txt
push
( while true; do sleep 600; push; done ) &

bits(){ case $1 in 5) echo 25;; 6) echo 28;; 7) echo 31;; 8) echo 33;; *) echo 22;; esac; }
solve(){ # file n rule minsub extra
  hdr "SOLVE n=$2 rule=$3 minsub=$4 $5"
  echo "### SOLVE n=$2 rule=$3 minsub=$4 $5" >> $O/$1
  $B $2 $3 --colorsym --threads=$T --minsub=$4 --bits=$(bits $2) $5 --pv 2>>$O/stderr.log | grep -v '^pvfirst' >> $O/$1
}

# ---- A. all values n<=7: base game, no en passant, pass variant ----
for extra in "" "--noep" "--pass"; do for r in loss draw; do for n in 1 2 3 4 5 6 7; do
  solve solves_n1-7.txt $n $r 16 "$extra"
done; done; done

# ---- B. n=8, base game (same thresholds as the first submission) ----
solve solves_n8.txt 8 loss 16 ""
solve solves_n8.txt 8 draw 64 ""

# ---- C. ablation (n=5,6,7) ----
abl(){ # n rule label flags...
  local n=$1 r=$2 label=$3; shift 3
  hdr "ABL n=$n rule=$r [$label]"
  out=$($B $n $r --bits=32 "$@" 2>>$O/stderr.log); rc=$?
  if [ $rc -ne 0 ]; then echo "n=$n rule=$r [$label] FAILED rc=$rc (table of 2^32 entries, 68 GB, overflowed)" >> $O/ablation.txt
  else echo "[$label] $out" >> $O/ablation.txt; fi
}
for n in 5 6 7; do for r in loss draw; do
  abl $n $r "full"                 --colorsym --threads=$T --minsub=16
  abl $n $r "full, 1 thread"       --colorsym --threads=1  --minsub=16
  abl $n $r "race=triangle"        --colorsym --threads=$T --minsub=16 --race=triangle
  abl $n $r "race=cone (unsound)"  --colorsym --threads=$T --minsub=16 --race=cone
  abl $n $r "no race evaluator"    --colorsym --threads=$T --minsub=16 --no-race
  abl $n $r "no colour symmetry"   --threads=$T --minsub=16
  abl $n $r "no file mirror"       --colorsym --boardmirror --threads=$T --minsub=16
  abl $n $r "no symmetry"          --no-sym --threads=$T --minsub=16
  abl $n $r "store every node"     --colorsym --threads=$T --minsub=1
  abl $n $r "none of the above"    --no-sym --no-race --threads=$T --minsub=1
done; done

# ---- D. n=8 without en passant, and the pass variant ----
solve solves_n8.txt 8 loss 16 "--noep"
solve solves_n8.txt 8 draw 64 "--noep"
solve solves_n8.txt 8 loss 16 "--pass"

# ---- E. Stockfish play-test (base game) ----
sf(){ hdr "SF n=$1 rule=$2"; python3 -m pawn.exact.play_batch_cpp $1 $2 --games 100 --depth 12 --side auto \
        --extra "--colorsym --minsub=16 --bits=$(bits $1) --threads=$T" 2>>$O/stderr.log >> $O/stockfish.txt; }
for n in 1 2 3 4 5 6 7; do sf $n loss; sf $n draw; done
sf 8 loss

# ---- F. race test against search: exhaustive and random ----
for extra in "--pass" "--noep"; do for r in loss draw; do
  hdr "RACECHECK n=5 $r $extra"; $B 5 $r --colorsym --racecheck --bits=27 $extra >> $O/racecheck_more.txt 2>>$O/stderr.log
done; done
for r in loss draw; do
  hdr "RACECHECK n=5 $r"; $B 5 $r --colorsym --racecheck --bits=27 >> $O/racecheck_more.txt 2>>$O/stderr.log
  hdr "RACEFUZZ $r"; $B 6 $r --racefuzz=20000000 --bits=28 >> $O/racecheck_more.txt 2>>$O/stderr.log
done
for r in loss draw; do
  hdr "RACECHECK n=6 $r"; $B 6 $r --colorsym --racecheck --bits=31 >> $O/racecheck_more.txt 2>>$O/stderr.log
done

# ---- G. n=8 with the race test switched off ----
solve solves_n8_norace.txt 8 draw 64 "--no-race"
solve solves_n8_norace.txt 8 loss 16 "--no-race"

# ---- H. depth to win, n<=7 (serial) ----
for r in loss draw; do for n in 1 2 3 4 5 6 7; do
  hdr "DTW n=$n rule=$r"; $B $n $r --colorsym --dtw --bits=31 2>>$O/dtw_progress.log >> $O/dtw.txt
done; done

# ---- I. pass-variant play-test ----
for r in loss draw; do for n in 1 2 3 4 5 6 7; do
  [ "$r$n" = "draw7" ] && continue
  hdr "SFPASS n=$n rule=$r"
  python3 -m pawn.exact.play_pass_cpp $n $r --games 100 --depth 12 --side auto \
     --extra "--pass --colorsym --minsub=16 --bits=$(bits $n) --threads=$T" 2>>$O/stderr.log >> $O/stockfish_pass.txt
done; done

# ---- J. counts that do not depend on the machine (for the record) ----
hdr "ENUMERATE"
for n in 1 2 3 4 5; do $B $n loss --no-sym --enumerate --bits=28 >> $O/enumerate.txt; done
for n in 1 2 3 4 5 6; do $B $n loss --colorsym --enumerate --bits=31 >> $O/enumerate.txt; done
for n in 1 2 3 4 5 6 7 8; do $B $n loss --colorsym --sampledepth=2000000 >> $O/depth.txt; done

# ---- K. depth to win, n=8 (serial; open-ended, runs until done or the VM's time limit) ----
hdr "DTW n=8 rule=loss"; $B 8 loss --colorsym --dtw --dtw-mind=4 --bits=33 2>>$O/dtw_progress.log >> $O/dtw.txt
hdr "DTW n=8 rule=draw"; $B 8 draw --colorsym --dtw --dtw-mind=4 --bits=32 2>>$O/dtw_progress.log >> $O/dtw.txt

hdr "ALL DONE"
gcloud compute instances delete $NAME --zone $ZONE --quiet
