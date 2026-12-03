#!/bin/bash
# GCP VM startup script: depth to win of the eight-pawn game, both rules.
#
# White's winning first moves at n = 8 are b4, c4 and their mirror images g4,
# f4 (results/revision/cloud/solves_n8.txt), so
#     depth(start) = 1 + min( depth(after b4), depth(after c4) ).
# One serial --dtw process is run from each of the two positions for each rule
# (four processes, one table each).  When one of a pair reports depth D, the
# other is stopped once it is undecided at D - 1, which shows it is not shorter.
# Results go to gs://$BUCKET/revision/dtw8/ every 10 minutes.  The VM deletes
# itself at the end; --max-run-duration on the instance is the backstop.
set -x
exec > /var/log/pawn-dtw8.log 2>&1
meta(){ curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
BUCKET=$(meta attributes/bucket); NAME=$(meta name); ZONE=$(meta zone | awk -F/ '{print $NF}')
BITS_LOSS=$(meta attributes/bits_loss); BITS_LOSS=${BITS_LOSS:-32}
BITS_DRAW=$(meta attributes/bits_draw); BITS_DRAW=${BITS_DRAW:-31}
DST=gs://$BUCKET/revision/dtw8
O=/root/out; mkdir -p $O
push(){ cp /var/log/pawn-dtw8.log $O/vm.log; gsutil -q -m rsync $O $DST/ ; }
note(){ echo "### $* $(date -u '+%F %T')" >> $O/progress.log; push; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y clang

cd /root
gsutil cp $DST/pawnsolver_par.cpp .
B=/root/pawnsolver_par
if ! clang++ -O3 -std=c++17 -pthread -mcx16 -latomic -o $B pawnsolver_par.cpp 2>$O/build.err; then
  echo "BUILD_FAIL" > $O/machine.txt; push; gcloud compute instances delete $NAME --zone $ZONE --quiet; exit 1
fi
{ echo "BUILD_OK"; echo "machine: $(nproc) vCPU, $(free -g | awk '/Mem/{print $2}') GB, $(lscpu | grep 'Model name' | sed 's/.*: *//')";
  echo "started: $(date -u)"; clang++ --version | head -1; echo "bits: loss $BITS_LOSS, draw $BITS_DRAW (per process)"; } > $O/machine.txt
# smoke test with known answers (six pawns, loss rule): 27 from the start, 26 after c4
$B 6 loss --colorsym --dtw --bits=26 2>/dev/null | grep -v dtwline >> $O/machine.txt
$B 6 loss --colorsym --dtw --bits=26 "--fen=8/pppppp2/8/8/2P5/8/PP1PPP2/8 b - c3" 2>/dev/null | grep -v dtwline >> $O/machine.txt
push
( while true; do sleep 600; push; done ) &

FEN_b4="8/pppppppp/8/8/1P6/8/P1PPPPPP/8 b - b3"
FEN_c4="8/pppppppp/8/8/2P5/8/PP1PPPPP/8 b - c3"

run(){ # rule move
  local fen bits; [ "$2" = b4 ] && fen="$FEN_b4" || fen="$FEN_c4"
  [ "$1" = loss ] && bits=$BITS_LOSS || bits=$BITS_DRAW
  $B 8 $1 --colorsym --dtw --dtw-mind=4 --bits=$bits "--fen=$fen" 2> $O/$1_$2.log > $O/$1_$2.txt &
  echo $! > /root/$1_$2.pid
  note "START rule=$1 after=$2 pid=$(cat /root/$1_$2.pid)"
}
depth(){ grep -o 'wins in [0-9]* plies' $O/$1_$2.txt 2>/dev/null | awk '{print $3}'; }
alive(){ kill -0 $(cat /root/$1_$2.pid) 2>/dev/null; }

for r in loss draw; do run $r b4; run $r c4; done

pending="loss draw"
while [ -n "$pending" ]; do
  sleep 60
  next=""
  for r in $pending; do
    db=$(depth $r b4); dc=$(depth $r c4)
    if [ -n "$db" ] && [ -n "$dc" ]; then
      m=$db; [ "$dc" -lt "$m" ] && m=$dc
      note "RESULT rule=$r after_b4=$db after_c4=$dc depth_from_start=$((m + 1))"; continue
    fi
    stopped=0
    for pair in "b4 c4" "c4 b4"; do
      set -- $pair; d=$(depth $r $1)
      if [ -n "$d" ] && grep -q "undecided at d=$((d - 1)) " $O/${r}_$2.log; then
        kill $(cat /root/${r}_$2.pid) 2>/dev/null
        note "RESULT rule=$r after_$1=$d after_$2>=$d (stopped) depth_from_start=$((d + 1))"; stopped=1; break
      fi
    done
    [ $stopped = 1 ] && continue
    if ! alive $r b4 && ! alive $r c4; then note "FAILED rule=$r (both processes ended without a result)"; continue; fi
    next="$next $r"
  done
  pending=$(echo $next)
done

note "ALL DONE"
gcloud compute instances delete $NAME --zone $ZONE --quiet
