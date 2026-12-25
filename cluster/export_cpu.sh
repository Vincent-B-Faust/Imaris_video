#!/usr/bin/env bash
#SBATCH --job-name=ims_video
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --time=08:00:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
if [[ $# -lt 5 ]]; then echo "usage: python input output scratch orientation.json [--destripe-xy] [--clean-direction-labels] [--display-rotation angles.json]" >&2; exit 2; fi
PY="$1"; IN="$2"; OUT="$3"; SCR="$4"; ORIENT="$5"
shift 5
extra=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --destripe-xy|--clean-direction-labels)
      extra+=("$1"); shift ;;
    --display-rotation)
      if [[ $# -lt 2 || "$2" == --* ]]; then echo "Missing display rotation JSON" >&2; exit 2; fi
      test -r "$2" || { echo "Display rotation JSON is not readable" >&2; exit 2; }
      extra+=("$1" "$2"); shift 2 ;;
    *) echo "Unsupported option: $1" >&2; exit 2 ;;
  esac
done
test -x "$PY"; test -r "$IN"; test -r "$ORIENT"
cd "${SLURM_SUBMIT_DIR:?submit from the project directory}"
exec "$PY" -u imaris_video.py "$IN" --output "$OUT" --scratch "$SCR" --orientation "$ORIENT" --views slices --encoder libx264 --threads "${SLURM_CPUS_PER_TASK:-8}" "${extra[@]}"
