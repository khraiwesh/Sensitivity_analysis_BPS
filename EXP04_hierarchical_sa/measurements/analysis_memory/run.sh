#!/usr/bin/env bash
# Analysis-memory scaling measurement (local, engineering only): pilot store copy (T1, BPIC_2012, 100 cases)
# (a) analyze T1-only; (b) add RC+GW T16 views (100 cases) and analyze again. Peak RSS of the analysis process tree.
PKG=/home/claude/wtfix04/EXP04_Standalone; PY=/home/claude/venv04c/bin/python; O=/home/claude/e04ana
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
rm -rf $O/store $O/rep_*; cp -a /home/claude/day2/exp04-results/bpic2012-server-pilot $O/store; rm -rf $O/store/logs
cd $PKG
mon() { # pid outfile: peak RSS (MB) of process tree
  local p=$1 m=0; while kill -0 $p 2>/dev/null; do
    s=$(ps -eo pid=,ppid=,rss= | awk -v r=$p '{pp[$1]=$2; rs[$1]=$3} END{for(i in rs){j=i; while(j>1){ if(j==r){t+=rs[i];break}; j=pp[j]}} print int(t/1024)}')
    [ "$s" -gt "$m" ] && m=$s; sleep 0.3; done; echo $m > $2; }
ana() { $PY -B experiments/EXP04_individual_parameters/analyze_exp04.py --store $O/store --output $O/rep_$1 > $O/ana_$1.log 2>&1 & p=$!; s=$(date +%s.%N); mon $p $O/peak_$1.txt; wait $p; echo "ana $1 exit=$? wall=$(echo "$(date +%s.%N)-$s"|bc) peakMB=$(cat $O/peak_$1.txt) report_bytes=$(du -sb $O/rep_$1|cut -f1)"; }
ana T1
for g in GW RC; do
  $PY -B experiments/EXP04_individual_parameters/run_exp04.py morris --dataset BPIC_2012 --group $g --trajectories 16 \
    --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 100 --workers 2 --batch-size 2 \
    --store $O/store > $O/run_$g.log 2>&1; echo "run $g T16 exit=$?"
done
ana T16
echo ANA_DONE
