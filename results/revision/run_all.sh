#!/bin/zsh
# Revision reruns on the local machine (Apple M5 Pro, 18 cores, 48 GB).
# Sequential; every solver line is appended to the output files as it finishes.
cd "$(dirname "$0")/../.."
B=./src/cpp/pawnsolver_par; O=results/revision; T=18
bits(){ case $1 in 7) echo 30;; 6) echo 27;; *) echo 24;; esac; }
hdr(){ echo "### $*" | tee -a $O/progress.log; }

# ---- A. all values n<=7: base game, no en passant, pass variant ----
for extra in "" "--noep" "--pass"; do
  for r in loss draw; do for n in 1 2 3 4 5 6 7; do
    hdr "SOLVE n=$n rule=$r $extra"
    echo "### SOLVE n=$n rule=$r minsub=16 $extra" >> $O/solves_n1-7.txt
    $B $n $r --colorsym --threads=$T --minsub=16 --bits=$(bits $n) ${=extra} --pv 2>>$O/stderr.log | grep -v '^pvfirst' >> $O/solves_n1-7.txt
  done; done
done

# ---- B. ablation (n=5,6,7) ----
abl(){ # n rule label flags...
  local n=$1 r=$2 label=$3; shift 3
  hdr "ABL n=$n rule=$r [$label]"
  out=$($B $n $r --bits=31 "$@" 2>>$O/stderr.log); rc=$?
  if [ $rc -ne 0 ]; then echo "n=$n rule=$r [$label] FAILED rc=$rc (table of 2^31 entries, 34 GB, overflowed)" >> $O/ablation.txt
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

# ---- C. depth to win, n<=6 (serial) ----
for r in loss draw; do for n in 1 2 3 4 5 6; do
  hdr "DTW n=$n rule=$r"
  $B $n $r --colorsym --dtw --bits=29 2>>$O/stderr.log >> $O/dtw.txt
done; done

# ---- D. n=8 ----
big(){ # rule extra minsub...
  local r=$1 extra=$2; shift 2
  for ms in "$@"; do
    hdr "SOLVE n=8 rule=$r minsub=$ms $extra"
    echo "### SOLVE n=8 rule=$r minsub=$ms $extra" >> $O/solves_n8.txt
    $B 8 $r --colorsym --threads=$T --minsub=$ms --bits=31 ${=extra} --pv 2>>$O/stderr.log | grep -v '^pvfirst' >> $O/solves_n8.txt
    rc=${pipestatus[1]}
    [ $rc -eq 0 ] && return
    echo "### (rc=$rc: table overflow at minsub=$ms; retrying with a larger threshold)" >> $O/solves_n8.txt
  done
}
big loss ""       16 64
big draw ""       512 2048 8192
big loss "--noep" 32 128
big draw "--noep" 512 2048 8192
big loss "--pass" 128 512 2048
hdr "ALL DONE"
