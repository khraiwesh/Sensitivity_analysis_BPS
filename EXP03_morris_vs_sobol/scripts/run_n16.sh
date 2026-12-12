#!/usr/bin/env bash
cd ~/exp03-package && . .venv/bin/activate
RUN=~/exp03-runs/stage2_bpic2012_n16; B=BPIC_2012_sobol_s100; L=~/exp03-runs/lrz_job_exp03_lf.sh
exec > >(tee -a $RUN/logs/13_console.txt) 2>&1
sha256sum $L | tee $RUN/logs/09_launcher_lf_copy.txt
export PACKAGE="$PWD" MANIFEST="$RUN/jobs/jobs.json" PHASE=simulate WORKERS=2 APPROVE_SIMULATION=YES
{ date -u; free -h; df -h $HOME; uptime; } > $RUN/logs/06_resources_before.txt
echo "epoch,system_used_mb,python_rss_mb" > $RUN/logs/10_memory_samples.csv
( while true; do echo "$(date +%s),$(free -m | awk '/Mem:/{print $3}'),$(ps -u $USER -o rss=,comm= | awk '$2 ~ /^python/ {s+=$1} END{print int(s/1024)}')"; sleep 5; done ) >> $RUN/logs/10_memory_samples.csv & SAMPLER=$!
echo "job,wall_seconds" > $RUN/logs/11_walltime_seconds.csv
for v in with without; do
  export JOB_ID="${B}_${v}_gateway"; s=$(date +%s)
  echo "== START $v $(date -u +%H:%M:%S) UTC"
  bash $L > $RUN/logs/07_simulate_$v.txt 2>&1; rc=$?
  w=$(( $(date +%s)-s )); echo "$v,$w" >> $RUN/logs/11_walltime_seconds.csv
  echo "== END $v exit=$rc wall=${w}s"
  [ -e $RUN/outputs/$JOB_ID/execution.json ] && python -c "import json;e=json.load(open('$RUN/outputs/$JOB_ID/execution.json'));print({k:e.get(k) for k in ['status','scheduled','newly_executed','reused','failed','invalidated','pending']})"
  [ $rc -ne 0 ] && { echo "== STOPPED"; tail -15 $RUN/logs/07_simulate_$v.txt; break; }
done
kill $SAMPLER
{ date -u; free -h; df -h $HOME; uptime; } > $RUN/logs/08_resources_after.txt
echo "== DISK"; du -sh $RUN/outputs/* | tee $RUN/logs/12_disk.txt
echo "== PEAK MEMORY (MB)"; awk -F, 'NR>1{if($2>a)a=$2; if($3>b)b=$3} END{print "system_used_peak="a, "python_rss_peak="b}' $RUN/logs/10_memory_samples.csv | tee -a $RUN/logs/12_disk.txt
echo "== ALL DONE $(date -u +%H:%M:%S) UTC"
