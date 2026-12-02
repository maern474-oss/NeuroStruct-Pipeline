# 0.1.0-alpha.3

- Documentation-only cleanup: remove three HTML manual sources from the current branch; retain PDFs, figures, and dictionary. No code or package version changes.

- Integrate three teaching manuals and reference dictionary with simple names.
- Reject ambiguous CSVs and pre-linked database inputs; check QC manifest identity; strengthen required reconstruction outputs and thread setup; flag missing or abnormal final Euler.
- Retain underlying morphometry and curvature parsers, render geometry, and research decisions.
- Private teaching repository only; image permissions and software license approval remain pending.

# Changelog
## 0.1.0-alpha.2 (2026-12-02)
- Renamed source directory `src/` to `code/`; updated package discovery, README and manual commands.
- Expanded operations handbook by 10 workflow stages, file-level outputs and troubleshooting.
- Replaced schematic teaching illustrations with supplied screenshot figure crops and source/status notes; restricted reuse until permission review.
- No changes to algorithms, data, server jobs, or research inclusion criteria.

## 0.1.0-alpha.1 (2026-12-02)
- Adapted the existing stats exporter and visual QC renderer to explicit product manifests; removed embedded historical QC and private defaults.
- Added safe archive extraction, raw header inventory, explicit reconstruction plans, Slurm E-Shell submission, engineering validation, descriptive QC and strict phenotype linkage.
- Output coverage schema is now long by dataset. Existing legacy output is not overwritten; extraction core preserves original fields and raw bytes.
- Added explicit curvature-block parser and fixed DKT62/Destrieux schemas, optional labels and GWC ROI subset. Curvature parser recognized 4,378 archived source files. Experimental: real compute-node regression, mask overlay cross-check, controlled resume, source/version checks and final scientific QC still require validation. See docs.
