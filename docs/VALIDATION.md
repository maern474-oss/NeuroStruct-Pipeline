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
