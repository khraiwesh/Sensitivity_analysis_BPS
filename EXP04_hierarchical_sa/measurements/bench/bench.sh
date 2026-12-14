#!/usr/bin/env bash
# EXP04 resource measurement at 3,000 cases (local, engineering only): T1, groups AD AC GW, 3 datasets
PKG=/home/claude/wt7305/EXP04_Standalone; PY=/home/claude/venv04c/bin/python
OUT=/home/claude/e04bench; STORE=$OUT/store; rm -rf "$STORE"; mkdir -p "$STORE" "$OUT/logs"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 TMPDIR=$OUT/tmp; mkdir -p $TMPDIR
cd "$PKG"
echo "dataset,group,wall_s,store_bytes_after,peak_sum_rss_mb,peak_proc_rss_mb,peak_tmp_bytes" > $OUT/summary.csv
for ds in BPIC_2012 BPIC_2017 ACR; do for g in AD AC GW; do
  : > $OUT/logs/mem_${ds}_${g}.csv
  ( while true; do ps -eo rss=,comm= | awk '$2 ~ /python/ {s+=$1; if($1>m)m=$1} END{printf "%d,%d,", s/1024, m/1024}' >> $OUT/logs/mem_${ds}_${g}.csv; du -sb $TMPDIR | cut -f1 >> $OUT/logs/mem_${ds}_${g}.csv; sleep 0.5; done ) & MON=$!
  s=$(date +%s.%N)
  $PY -B experiments/EXP04_individual_parameters/run_exp04.py morris --dataset $ds --group $g --trajectories 1 --engineering-smoke \
     --sampling-seed 100 --calendar-seed 100 --cases 3000 --replications 1 --simulation-seed 100 --workers 2 --batch-size 2 \
     --store "$STORE" > $OUT/logs/${ds}_${g}.log 2>&1; rc=$?
  e=$(date +%s.%N); kill $MON; wait $MON 2>/dev/null
  read a b c < <(awk -F, '{if($1>a)a=$1; if($2>b)b=$2; if($3>c)c=$3} END{print a,b,c}' $OUT/logs/mem_${ds}_${g}.csv)
  echo "$ds,$g,$(echo "$e-$s"|bc),$(du -sb $STORE|cut -f1),$a,$b,$c" | tee -a $OUT/summary.csv
  [ $rc -eq 0 ] || echo "FAILED $ds $g rc=$rc"
done; done
echo BENCH_DONE
