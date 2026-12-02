# Troubleshooting / 历史排障

| Symptom | Diagnose | Safe response and verification |
|---|---|---|
| Archive missing or extraction interrupted | Check archive members, hash, `EXTRACTION_STATUS.json`; compare expected inventory. | Keep original and failed extraction. Extract into a new directory, verify counts and bytes; do not delete RAW to force a retry. |
| T1 file missing | Search exact site, UID, visit; inspect names such as `anat_rpi.nii.gz`. | Confirm original image and header, update reviewed manifest. Do not take first candidate. |
| KKI range ID confused with UID | Inspect archive name separately from participant ID. | Keep range metadata, verify official ID and session. |
| Multiple structural volumes | Compare protocol, contrast, visit, quality, bytes. | Same-visit valid repeat T1: multiple `-i`; exclude FLAIR/T2/coarse hires from ordinary T1 average. No cross-visit averaging. |
| Submillimeter / interpolated acquisition | Compare protocol vs stored header. | Do not automatically use `-hires`; design sensitivity study and use version-specific methods. |
| Official L/R correction | Compare version/source and hashes. | Reconstruct only if source is wrong; normal affine alone cannot prove anatomy. |
| fsaverage broken link | `readlink -f`, `ls`, `mri_info` on compute node. | Reuse verified template; never repair shared template in-place; check that every node can read it. |
| Unrecognized `-itkthreads` | Inspect `recon-all -version` and log. | For 7.4.1 use `-openmp` plus ITK thread env; do not add unsupported flag. |
| Python import error | `which python`, `python -VV`, `python -m pip check`. | Use intended interpreter and approved dependencies, not system 3.6.8. |
| Jobs wait / idle CPU | `squeue`, `scontrol show job`, per-subject timestamps. | Dynamic worker pool and CPU budget; tune from actual workload. |
| Out-of-memory/time limit/cancel | `sacct`, stderr, individual logs, plan vs summary. | Keep partial products; use new output and subset manifest for retry, adjust measured resources, no automatic delete. |
| Done marker with missing ROI | Check explicit label names and positive finite thickness. | 34 DK labels per side, not row count; preserve evidence. |
| Euler=2 but anatomy wrong | Inspect white/pial against T1 and annotation. | Topological repair is not proof of geometry; visual QC. |
| DKT extra label missing | Check fixed 62 region schema and optional columns. | Separate extra labels, no automatic failure. |
| `curv.stats` cannot parse | Inspect block structure and source version. | Dedicated 7.4.1 parser; archive unknown formats, do not guess units. |
| `unknown` SNR NaN | Check region, actual SNR and source header. | Not applicable for unknown; real-region nonfinite remains review. |
| eTIV ratio >1 | Inspect aseg source, T1 and Talairach transform. | Do not substitute a volume or correct numeric values without evidence. |
| QC mask contour suspicious | Compare actual brainmask voxel values, orientation and Freeview. | Reclassify rendering vs segmentation issue; do not use PNG alone to auto-fail. |
| New/old pipeline difference | Match subject/site/visit and original input hashes. | Compare same metrics and region definitions; retain both versions, no automatic adoption. |
| Across-phase duplicate IDs | Official phenotype and visit mapping, original source comparison. | Disjoint validation participants; do not count visits as independent people. |
| Wrong group coding | Check original dictionary and raw values; DSM subtype ≠ DX group. | Explicit derived coding and missing handling; do not overwrite source. |

On every change preserve source hash, code version, actual parameters, run ID, results and unresolved limitations. These historical lessons are not universal failure thresholds.
