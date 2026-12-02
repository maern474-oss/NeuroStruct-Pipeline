# Changelog
## 0.1.0-alpha.1 (2026-12-02)
- Adapted the existing stats exporter and visual QC renderer to explicit product manifests; removed embedded historical QC and private defaults.
- Added safe archive extraction, raw header inventory, explicit reconstruction plans, Slurm E-Shell submission, engineering validation, descriptive QC and strict phenotype linkage.
- Output coverage schema is now long by dataset. Existing legacy output is not overwritten; extraction core preserves original fields and raw bytes.
- Added explicit curvature-block parser and fixed DKT62/Destrieux schemas, optional labels and GWC ROI subset. Curvature parser recognized 4,378 archived source files. Experimental: real compute-node regression, mask overlay cross-check, controlled resume, source/version checks and final scientific QC still require validation. See docs.
