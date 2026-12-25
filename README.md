# Imaris Video

Generate three orthogonal slice-sweep videos and an independent 360-degree whole-volume rotating projection directly from single-channel Imaris IMS volumes, including large light-sheet microscopy datasets. No Imaris license is required. The input is opened read-only.

## Features

- Batch export one IMS file per sample (or explicit IMS files).
- Multi-resolution IMS pyramid: choose a level, plane spacing, output size and frame rate. Default: level 1, every second plane, 4K (3840 x 2160), 30 fps.
- Green fluorescence on black, with a fixed histogram-based intensity mapping per sample. Select the black point from the nonzero-bin mode, white point from the upper edge of the 99.99th percentile histogram bin, and apply a 0.60 gamma exponent. This is a display transform, not intensity normalization or a quantitative measurement. No time-varying brightness adjustment.
- Read only valid, unpadded voxels, maintain physical aspect ratio, show a 1 mm scale bar and original file-relative slice position; the three sweep videos are individual optical sections, not maximum projections or reconstructed/interpolated slices.
- Stage plane-major caches on a fast scratch disk; automatic Intel Quick Sync H.264 acceleration when available, CPU fallback. FFmpeg independently decodes and counts exported frames.
- Independent 3-D rotating orthographic maximum-intensity projection (MIP), fixed AP/file-Y vertical axis and identical per-sample LUT.
- Per-sample manifests, resumable batch export, input/config guards and a dedicated output lock.

## Install

Python 3.12 is recommended. From the project directory:

    python -m venv .venv

Activate the environment as appropriate, then:

    python -m pip install -r requirements.txt

## Usage

Example with a root containing one subdirectory per specimen:

    python imaris_video.py ./input --glob "*/*.ims" --output ./videos --scratch ./scratch

Explicit files and optional orientation configuration:

    python imaris_video.py ./input/brain_example.ims --output ./videos --scratch ./scratch --orientation configs/orientation.example.json

Inspect metadata without generating videos:

    python imaris_video.py ./input --output ./videos --scratch ./scratch --inspect-only

For Windows, see run_windows.ps1 (requires the project-local .venv). For Linux HPC, see cluster/README.md. Use --help for all arguments. Choose --encoder libx264 --threads 8 to force CPU mode. For all available planes at the selected level, use --step 1. Using level 0 and a larger output may preserve more native detail but requires substantially more I/O, encoding time and scratch storage.

## Orientation and calibration

Storage axes are not necessarily anatomical axes. Without an orientation configuration, outputs are explicitly labeled X/Y/Z with increasing index. The example configuration is fictional and only supports datasets where Y=AP, Z=DV, X=LR and specimens differ by a 180-degree in-plane rotation. Do not reuse the assumed sign for unrelated specimens. Independently verify actual anterior/posterior, dorsoventral and left/right direction from acquisition orientation. Frame positions are IMS-relative, not atlas or Bregma coordinates. No atlas registration is performed.

The scale bar uses the IMS physical extents and pyramid sampling. Check valid calibration before quantitative use. These videos are qualitative visual exports; compare numerical fluorescence measurements using the unmodified source data and an appropriate analysis.

## Storage and resume

Use separate output/scratch directories. Cache size is approximately the sum, over sweep axes, of the selected number of planes multiplied by their full in-plane voxel count in bytes. It may reach tens of GB per specimen at the default level and substantially more at level 0. Use a fast disk with sufficient capacity. Input files are not moved or deleted.

Resume with identical files, metadata, code and parameters in the same output directory. Completed samples are rechecked and skipped; incompatible settings require a new output. Clear a leftover RUNNING.lock only after verifying that the original process is no longer running. Temporary caches belonging to a successfully verified sample are cleaned up; failed samples retain their cache for resume.

## Tests

    python tests/test_smoke.py

The test synthesizes a small IMS with padded data, verifies plane caches against NumPy, independently decodes baseline, corrected and aligned videos, checks configured reversal and rotation metadata, checks that the source SHA-256 did not change, and verifies resume. No real microscopy files, sample identifiers, local logs, generated videos, or private credentials are included in this repository.

## Project layout

- imaris_video.py: CLI, batch provenance and resume.
- ims_core.py: histogram, HDF5 read, cache, render and encoding.
- rotation3d.py: GPU orthographic raycast from 3-D IMS volume.
- run_windows.ps1: convenience wrapper.
- configs/orientation.example.json and configs/display_rotation.example.json: fictional examples; adapt only after checking acquisition orientation.
- cluster/: reusable Slurm scripts, no site-specific account information.
- tests/: synthetic integration test.

## Optional display-only shadow suppression

When inspection of original IMS planes confirms stripe shadows along X in the source XY plane, enable `--destripe-xy`. It estimates locally coherent dark-band attenuation using 64-pixel X bands and 15/45-pixel vertical median backgrounds, requiring support across at least three adjacent bands. The multiplicative gain is bounded at 2.5. This correction is applied to source intensities before the fixed display LUT; the three sweep directions share the same corrected voxels. True zero signal stays zero. The method may attenuate genuine aligned features if the stripe model is wrong; inspect before/after and retain the original. It is for visual presentation only, not fluorescence quantification, and cannot guarantee removal of all source shadows.

With verified/configured orientation, `--clean-direction-labels` shortens on-screen direction labels while retaining the full qualification in the metadata; unknown storage axes remain labeled as axes. Use a new output directory for changed parameters.

    python imaris_video.py ./input/brain_example.ims --output ./videos_corrected --scratch ./scratch --orientation configs/orientation.example.json --destripe-xy --clean-direction-labels

Run all synthetic tests: `python -m unittest discover -s tests -v`.

Windows PowerShell wrapper: add opt-in switches `-DestripeXY -CleanDirectionLabels`. For Slurm, append `--destripe-xy --clean-direction-labels` after the required five arguments. Shadow suppression remains opt-in and applies only to the slice sweeps.

## Optional fixed in-plane display alignment

Inspect representative source slices at several positions in each sweep. If a consistent in-plane tilt is present, specify a single fixed correction angle per sample and view in a JSON file, for example `configs/display_rotation.example.json` (fictional). Positive degrees rotate counterclockwise in the displayed image. The accepted range is ±45 degrees; omitted views use zero. When using an anatomical orientation file, use the names Coronal, Horizontal and Sagittal. Otherwise use AxisX, AxisY and AxisZ (storage axes only). The sample key matches the input file stem after removing an optional `brain_` prefix.

The exporter applies rotation after physical aspect-ratio correction and fits the complete rotated plane in the canvas. Labels and scale bars stay upright. Rotation is constant across all frames in a view; it never changes the underlying volume, slice indices or sweep spacing. It is a display transformation, not a 3D anatomical reslicing or atlas registration. It cannot correct true tissue deformation or establish an unverified physical left/right assignment. A source-image histogram and optional stripe correction are independent of rotation. Without `--display-rotation`, rendering uses the original zero-angle geometry. Use a separate output directory for different settings.

    python imaris_video.py ./input/brain_example.ims --output ./videos_aligned --scratch ./scratch --orientation configs/orientation.example.json --display-rotation configs/display_rotation.example.json --clean-direction-labels

For the Windows PowerShell wrapper add `-DisplayRotation configs/display_rotation.example.json`. For the Slurm wrapper add `--display-rotation configs/display_rotation.example.json` after its required five arguments.

## 3-D whole-brain turntable (new default fourth video)

The default CLI and Windows wrapper now make the three individual optical-slice sweeps **and** one independent 360-degree orthographic rotating maximum-intensity projection (MIP) directly from the IMS Channel 0 volume. The configured AP axis (file Y) is vertical; anterior is up when the supplied AP sign is correct. No frame-wise brightness normalization, stripe correction, surface reconstruction or fabricated detail. The rotation shares the slice-level stored histogram, exact black and white points, green channel and gamma 0.60; bright structures from multiple depths may appear denser in the projection. Individual fixed 2-D slice rotations are not a 3-D registration and are not applied to the volume. The rotation defaults to level 3 (voxel spacing depends on acquisition metadata), a native-scale raycast raster, uniform 20 seconds per revolution at the chosen FPS, full 4K canvas and fixed physical framing with scale bar. Its manifest records both the voxel and output resolutions. The existing slice video remains level 1 by default. GPU OpenGL 3.3 and a 3-D texture large enough are required; on a validated headless Linux GPU try --rotation-backend egl. CPU Slurm script explicitly retains slice-only mode. Install requirements.txt. If the graphics driver is unavailable use --views slices rather than producing a misleading imitation.

    python imaris_video.py /path/to/samples --output /new/output --scratch /scratch --orientation orientation.json --views all --rotation-level 3 --rotation-seconds 20

To add just the new rotation videos without redoing or altering existing sweeps use --views rotation and a NEW output folder. Windows PowerShell: -Views rotation -RotationLevel 3 -RotationSeconds 20. --views slices preserves the legacy three-video workflow. --rotation-level changes 3-D sampling only, not the LUT level or slice images. Source Y remains vertical even without supplied anatomical orientation, but is labelled file Y. All output files are independently decoded before being accepted; the batch manifest contains errors and completion records. For new inputs validate orientation and metadata before interpreting views. Existing output directories from previous versions are not overwritten.
