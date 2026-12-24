# Slurm deployment

Use a Python environment that contains the project requirements and a working FFmpeg encoder. Transfer code only by default. Put data on an authorized shared filesystem and configure a separate writable output and fast scratch directory. Follow your site's scheduler policies; never run rendering on login nodes. Select an appropriate partition, account, resource request and walltime for your system.

Submit from the project root (substitute authorized paths and scheduler values):

    bash -n cluster/export_cpu.sh
    sbatch --test-only --partition=<partition> --account=<account> cluster/export_cpu.sh /path/to/python /path/to/example.ims /path/to/output /path/to/scratch configs/orientation.example.json
    sbatch --partition=<partition> --account=<account> cluster/export_cpu.sh /path/to/python /path/to/example.ims /path/to/output /path/to/scratch configs/orientation.example.json

For a synthetic smoke test:

    sbatch --partition=<partition> --account=<account> cluster/smoke_cpu.sh /path/to/python

The provided scripts request CPU cores and time. If your scheduler requires explicit memory settings, add the correct site-specific options to the submission command. Concurrent sample jobs must use distinct output roots and appropriate scratch allocations. Verify job exit state and all three frame counts in the manifests. No real data is needed for the smoke test.

The optional trailing switches `--destripe-xy --clean-direction-labels` are passed to the CLI. Use a distinct output directory when changing options.

Optional fixed display rotation: append `--display-rotation /path/to/angles.json` after the required five arguments. The JSON must be readable from the submission directory or supplied as an absolute path. This controls only presentation, not the source sampling planes; use a new output directory.
