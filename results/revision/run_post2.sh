#!/bin/zsh
# Pass-variant play-test; starts when run_post.sh has finished.
cd "$(dirname "$0")/../.."
O=results/revision
export PYTHONPATH=$PWD/src PAWN_SRV=$PWD/src/cpp/pawnsolver_par
while ! grep -q "POST DONE" $O/progress.log; do sleep 30; done
bits(){ case $1 in 7) echo 30;; 6) echo 27;; *) echo 24;; esac; }
for r in loss draw; do for n in 1 2 3 4 5 6 7; do
  [ "$r$n" = "draw7" ] && continue
  echo "### SFPASS n=$n rule=$r" >> $O/progress.log
  python3 -m pawn.exact.play_pass_cpp $n $r --games 100 --depth 12 --side auto \
     --extra "--pass --colorsym --minsub=16 --bits=$(bits $n) --threads=18" 2>>$O/stderr.log >> $O/stockfish_pass.txt
done; done
echo "### POST2 DONE" >> $O/progress.log
