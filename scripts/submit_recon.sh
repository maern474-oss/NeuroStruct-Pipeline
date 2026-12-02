#!/usr/bin/env bash
# E-Shell: bash scripts/submit_recon.sh /absolute/run_dir
set -euo pipefail
: "${NEUROSTRUCT_PYTHON:=python3}"
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export PYTHONPATH="$ROOT/code${PYTHONPATH:+:$PYTHONPATH}"
RUN=$(realpath "$1")
[ -s "$RUN/PLAN.json" ] || { echo 'Missing frozen plan'; exit 1; }
[ ! -e "$RUN/RUN_STARTED" ] || { echo 'Already started'; exit 1; }
# Persistent lock protects the same plan from duplicate sbatch calls.
mkdir "$RUN/SUBMISSION_LOCK" || { echo 'Submission lock exists; inspect Slurm and prior records'; exit 1; }
mapfile -t CFG < <("$NEUROSTRUCT_PYTHON" - "$RUN/PLAN.json" <<'PY'
import json,sys,re
c=json.load(open(sys.argv[1]))['config']
assert re.fullmatch(r'[A-Za-z0-9_.-]+',c['partition'])
assert re.fullmatch(r'\d+-\d{2}:\d{2}:\d{2}|\d{1,3}:\d{2}:\d{2}',c['time'])
assert all(type(c[k]) is int and c[k]>0 for k in ['cpus','memory_gib'])
for x in (c['partition'],c['cpus'],c['memory_gib'],c['time']):print(x)
PY
)
[ "${#CFG[@]}" -eq 4 ] || { echo 'Invalid Slurm profile'; exit 1; }
PYTHON=$(command -v "$NEUROSTRUCT_PYTHON")
# Shell-quote paths; use the configured Python on compute nodes.
printf -v CMD '%q -m neurostruct.cli recon run --plan %q' "$PYTHON" "$RUN"
sbatch --parsable --partition="${CFG[0]}" --nodes=1 --ntasks=1 --cpus-per-task="${CFG[1]}" --mem="${CFG[2]}G" --time="${CFG[3]}" --job-name=NS_RECON --output="$RUN/job_%j.out" --error="$RUN/job_%j.err" --wrap="$CMD" | tee "$RUN/SUBMITTED_JOB.txt"
