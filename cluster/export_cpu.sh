#!/usr/bin/env bash
#SBATCH --job-name=ims_video
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --time=08:00:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
if [[ $# -lt 5 ]]; then echo "usage: python input output scratch orientation.json [--destripe-xy] [--clean-direction-labels]" >&2; exit 2; fi
PY="$1"; IN="$2"; OUT="$3"; SCR="$4"; ORIENT="$5"
shift 5
for flag in "$@"; do
  case "$flag" in --destripe-xy|--clean-direction-labels) ;; *) echo "Unsupported option: $flag" >&2; exit 2;; esac
done
test -x "$PY"; test -r "$IN"; test -r "$ORIENT"
cd "${SLURM_SUBMIT_DIR:?submit from the project directory}"
exec "$PY" -u imaris_video.py "$IN" --output "$OUT" --scratch "$SCR" --orientation "$ORIENT" --encoder libx264 --threads "${SLURM_CPUS_PER_TASK:-8}" "$@"
