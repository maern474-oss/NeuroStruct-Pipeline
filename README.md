# NeuroStruct-Pipeline

[中文 README](README.zh-CN.md) · [Operations manual (Chinese PDF)](docs/操作手册.pdf) · [Metrics and principles (Chinese PDF)](docs/指标与原理手册.pdf) · [Visual QC (Chinese PDF)](docs/目视QC手册.pdf)

**An experimental, manifest-driven structural MRI workflow for a research lab.** Reuses the extraction and rendering logic from a real ABIDE I/II FreeSurfer 7.4.1 project, while separating dataset identities, environment settings, and study-specific decisions. The portable alpha is not a scientifically validated pipeline. Do not replace an ongoing production job with this version without a compute-node pilot.

## Workflow

| Stage | Entry point | Evidence |
|---|---|---|
| Archive ingestion | `neurostruct ingest` | SHA-256, expanded size limit, no-overwrite extraction |
| Raw scan inventory | `neurostruct scans` | Candidate names, NIfTI dimensions/spacing, optional file hash; manual modality and identity confirmation |
| Environment and reconstruction | `neurostruct doctor`; `neurostruct recon plan/run/validate` | Frozen manifest and hashes, explicit T1 count, per-product logs, exit status, DK68 checks |
| Existing products | `neurostruct inventory` | Candidate product manifest; manual identity review |
| All stats extraction | `neurostruct stats` | Wide/long CSVs, dictionary, raw stats, issues, coverage, validation |
| Numerical QC | `neurostruct screen` | Historical topology indicators and optional raw within-dataset SD screen |
| Visual QC | `neurostruct qc` | Three montages, evidence, rating templates and chunked ZIPs |
| Phenotype linkage | `neurostruct database` | Explicit dataset/site/subject/visit join, unmatched rows retained |

## Install and run

Python 3.9+ (3.12 preferred), FreeSurfer 7.4.1 separately installed and licensed, and NumPy/Matplotlib for rendering. The extractor is standard-library only. Use a virtual environment or the lab's existing environment. If offline, install from an approved wheel cache or run with `PYTHONPATH=$PWD/code` and `python -m neurostruct.cli`.

```bash
python -m pip install -e '.[qc]'
mkdir -p manifests runs outputs
cp configs/gridview.example.json configs/site.local.json
# Edit paths, resources and reviewed task manifest; do not commit local files.
neurostruct doctor --config configs/site.local.json
neurostruct recon plan --config configs/site.local.json --manifest tasks.local.csv --output runs/recon01
bash scripts/submit_recon.sh runs/recon01
```

For existing outputs, inventory one root at a time; inspect and complete site, subject and visit identity before use. Combine confirmed rows with one header (distinct product keys). All output paths must be new and outside source products.

```bash
neurostruct inventory --root /path/to/subjects --dataset DEMO --adapter manual --output products.local.csv
# Review identity and paths before running below; examples show required columns.
mkdir -p runs
neurostruct stats --manifest products.local.csv --output runs/stats01 --workers 8
neurostruct screen --qc runs/stats01/DEMO/QC_Report.csv --thickness runs/stats01/DEMO/DK68_Thickness.csv --output runs/screen01.csv
neurostruct qc --manifest products.local.csv --mode pilot --list
# Run on a compute node, not the login node; see E-Shell commands in manual.
neurostruct database --metrics runs/stats01/DEMO/DK68_Thickness.csv --phenotype phenotype.local.csv --output runs/database01.csv
```

See [validation](docs/VALIDATION.md), [known limits](docs/LIMITATIONS.md), [data formats](docs/SCHEMA.md), [troubleshooting](docs/TROUBLESHOOTING.md), and [references](docs/REFERENCES.md). Actual scanner images, identities, raw stats, and lab paths stay in approved storage. No release license has been granted yet. Use a private repository until the group approves governance and licensing.

## Source directory / 代码目录

`code/neurostruct/` contains the Python package. The package name and CLI are unchanged. See the expanded step-by-step manuals in `docs/`. Teaching images are for restricted internal use; consult [figure sources](docs/FIGURE_SOURCES.md) before sharing. The [reference dictionary](docs/数据字典.csv) is distinct from the runtime Data_Dictionary.csv.
