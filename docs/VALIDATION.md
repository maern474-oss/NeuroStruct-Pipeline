# Validation record | 2026-12-02

## Executed for this alpha

- Python 3.13.5 local container; pytest synthetic suite passed (5 tests; 7 simulated products across 3 cohorts in export test, missing region, duplicate region, finite negative values, NA, conflicting units, raw bytes, phenotype join; path collisions; archive traversal; NIfTI header & exact hash dedup; mesh/plane intersection and axis flip). No real FreeSurfer binary in this container.
- `bash -n scripts/submit_recon.sh` passed. Real Slurm submission not executed.
- Existing legacy extractor's non-curvature parser compared with the new parser on a stratified sample of 425 archived stats files (17 file types; 128,525 parsed records), with identical records and return metadata. Not a full new wide-table regression.
- All 4,378 archived `lh/rh.curv.stats` files parsed directly by the new dedicated parser: each contained 206 nonblank lines and emitted 396 numeric fields; all 4,378 PARSED, zero unrecognized lines. 1,733,688 emitted numeric tokens total. Units retained when explicitly printed; unlabeled integral quantities not inferred. This checks format recognition, not the scientific validity of the numbers.

## Prior implementation evidence (not current alpha)

- FreeSurfer 7.4.1, ABIDE I/II real-world reconstruction. Legacy v1.0.0 extracted 2,189 conventional products, 41,591 archived stats files; independent review found no discrepancy for its originally parsed numbers. The 86 special products were outside that export.
- Visual-QC legacy v1.0.1 server pilot produced all 60 expected pictures for 20 visits. Some mask outlines need Freeview cross-check; this is not proof of valid anatomy or full renderer agreement. The pilot was deliberately risk-enriched, not an estimate of prevalence.
- Real server alpha smoke test, actual new full-table regression, Freeview geometry comparison, review calibration and release approval are pending. No production data or jobs changed during the migration.

## Alpha.2 documentation and source layout update

- All algorithm source modules byte-identical to alpha.1 except package version in __init__.py. Source directory moved to code/. Five synthetic tests and shell syntax check passed after relocation. Real HPC regression still pending.

## Integrated teaching edition (alpha.3)

- Python 3.13.5, NumPy 2.3.5, Matplotlib 3.10.8: `PYTHONPATH=code pytest -q` — 10 passed. The suite covers malformed CSVs, duplicate manifest keys, safe archives, NIfTI headers, T1 deduplication, extraction and linkage, missing reconstruction files, QC identity mismatch, mesh geometry and a complete synthetic QC pilot (3 PNGs, CRC-tested return ZIP). Synthetic fixtures are not anatomical validation.
- `bash -n scripts/submit_recon.sh` passed. Real Slurm submission and FreeSurfer reconstruction were not performed.
- Replayed all 4,378 previously archived curvature files: 396 numeric fields each, zero parser issue files (1,733,688 tokens). Core morphometry parser unchanged; previous stratified parity evidence still applies.
- Integrated 30-page operations, 19-page metrics/principles and 20-page visual QC manuals; corrected reference dictionary filename and checked the affected rendered page. Source images are teaching examples with rights restrictions (see FIGURE_SOURCES.md).
- No actual study data, private MRI, server account path, license file, or live run artifacts in this repository. No scientific QC or stable production release claimed.
