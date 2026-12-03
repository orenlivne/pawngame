#!/bin/bash
# GCP VM startup script: depth to win of the eight-pawn game, both rules, with
# checkpoints.  Same searches as startup_dtw8.sh (after 1.b4 and after 1.c4,
# loss and draw rule), each writing its table to the local SSD at most once an
# hour (--ckpt-every); every new checkpoint is copied to
# gs://$BUCKET/revision/dtw8ck/ckpt/.  With metadata resume=1 the checkpoints in
# the bucket are downloaded and the searches continue from them.  The VM deletes
# itself when all four are settled; --max-run-duration is the spending cap.
set -x
exec > /var/log/pawn-dtw8ck.log 2>&1
meta(){ curl -s -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
BUCKET=$(meta attributes/bucket); NAME=$(meta name); ZONE=$(meta zone | awk -F/ '{print $NF}')
RESUME=$(meta attributes/resume)
DST=gs://$BUCKET/revision/dtw8ck
O=/root/out; mkdir -p $O
push(){ cp /var/log/pawn-dtw8ck.log $O/vm.log; gsutil -q -m rsync $O $DST/logs/ ; }
note(){ echo "### $* $(date -u '+%F %T')" >> $O/progress.log; push; }

# local NVMe SSD for checkpoints
DEV=/dev/disk/by-id/google-local-nvme-ssd-0   # the first of the local SSDs; one (375 GB) holds all checkpoints
mkfs.ext4 -F -q $DEV && mkdir -p /ckpt && mount $DEV /ckpt
df -h /ckpt > $O/disk.txt

export DEBIAN_FRONTEND=noninteractive
apt-get update -y && apt-get install -y clang
cd /root
gsutil cp $DST/pawnsolver_par.cpp .
B=/root/pawnsolver_par
if ! clang++ -O3 -std=c++17 -pthread -mcx16 -latomic -o $B pawnsolver_par.cpp 2>$O/build.err; then
  echo BUILD_FAIL > $O/machine.txt; push; gcloud compute instances delete $NAME --zone $ZONE --quiet; exit 1
fi
{ echo BUILD_OK; echo "machine: $(nproc) vCPU, $(free -g | awk '/Mem/{print $2}') GB"; echo "started: $(date -u)"; echo "resume: ${RESUME:-0}"; } > $O/machine.txt
# smoke tests with known answers: 27 from the six-pawn start, 26 after c4; checkpoint/resume round trip
$B 6 loss --colorsym --dtw --bits=26 2>/dev/null | grep -v dtwline >> $O/machine.txt
F6="8/pppppp2/8/8/2P5/8/PP1PPP2/8 b - c3"
$B 6 loss --colorsym --dtw --bits=26 "--fen=$F6" --ckpt=/ckpt/smoke.bin --ckpt-every=0 2>/dev/null | grep -v dtwline >> $O/machine.txt
$B 6 loss --colorsym --dtw --bits=26 "--fen=$F6" --resume=/ckpt/smoke.bin 2>/dev/null | grep -v dtwline | sed 's/^/resumed: /' >> $O/machine.txt
rm -f /ckpt/smoke.bin
push
( while true; do sleep 600; push; done ) &

FEN_b4="8/pppppppp/8/8/1P6/8/P1PPPPPP/8 b - b3"
FEN_c4="8/pppppppp/8/8/2P5/8/PP1PPPPP/8 b - c3"

if [ "$RESUME" = 1 ]; then
  gsutil -m cp "$DST/ckpt/*.bin" /ckpt/ && note "DOWNLOADED checkpoints: $(ls /ckpt | tr '\n' ' ')"
fi

run(){ # rule move
  local fen bits r=""; [ "$2" = b4 ] && fen="$FEN_b4" || fen="$FEN_c4"
  [ "$1" = loss ] && bits=32 || bits=31
  [ -f /ckpt/$1_$2.bin ] && r="--resume=/ckpt/$1_$2.bin"
  $B 8 $1 --colorsym --dtw --dtw-mind=4 --bits=$bits "--fen=$fen" --ckpt=/ckpt/$1_$2.bin --ckpt-every=3600 $r 2>> $O/$1_$2.log >> $O/$1_$2.txt &
  echo $! > /root/$1_$2.pid
  note "START rule=$1 after=$2 pid=$(cat /root/$1_$2.pid) $r"
}
# copy each new checkpoint to the bucket (a rename replaces the file, so the copy reads a complete snapshot)
( while true; do
    for f in /ckpt/*.bin; do
      [ -f "$f" ] || continue
      m=$(stat -c %Y "$f"); u=/root/uploaded_$(basename $f).mtime
      if [ "$(cat $u 2>/dev/null)" != "$m" ]; then
        gcloud storage cp "$f" $DST/ckpt/ -q && echo $m > $u && note "UPLOADED $(basename $f) $(du -h $f | cut -f1)"
      fi
    done; sleep 300; done ) &

depth(){ grep -o 'wins in [0-9]* plies' $O/$1_$2.txt 2>/dev/null | awk '{print $3}'; }
alive(){ kill -0 $(cat /root/$1_$2.pid) 2>/dev/null; }
for r in loss draw; do run $r b4; run $r c4; done

pending="loss draw"
while [ -n "$pending" ]; do
  sleep 60; next=""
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
