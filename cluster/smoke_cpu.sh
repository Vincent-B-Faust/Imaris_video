#!/usr/bin/env bash
#SBATCH --job-name=ims_video_test
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --time=00:15:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
if [[ $# != 1 ]]; then echo "usage: python" >&2; exit 2; fi
cd "${SLURM_SUBMIT_DIR:?submit from the project directory}"
exec "$1" -u tests/test_smoke.py
