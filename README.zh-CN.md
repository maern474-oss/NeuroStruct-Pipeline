# NeuroStruct-Pipeline｜结构脑影像科研工具库

[English README](README.md) · [操作手册 PDF](docs/操作手册.pdf) · [指标与原理手册 PDF](docs/指标与原理手册.pdf) · [目视 QC 手册 PDF](docs/目视QC手册.pdf)

目标：从原始结构 MRI 到可追溯的科研形态学数据库。第一版基于真实 ABIDE I/II 与 FreeSurfer 7.4.1 的实践，统一输入清单、参数、执行、验收与结果留痕。**当前是 0.1.0-alpha.3 实验版本，不是生产环境替代版。** 历史运行脚本与结果不改；新版本需要计算节点试运行和人工 QC。

## 模块

| 环节 | 命令 | 说明 |
|---|---|---|
| 安全解包 | `neurostruct ingest` | tar/zip；拒绝路径穿越与链接；保留源包 |
| RAW 清点 | `neurostruct scans` | NIfTI-1/2 头、体素间距、候选名、可选哈希 |
| 环境 | `neurostruct doctor` | FreeSurfer、许可证存在性、模板及线程配置 |
| 批量重建 | `neurostruct recon plan/run/validate` | 冻结多T1输入、动态补位、独立产物和日志 |
| 产物清单 | `neurostruct inventory` | 通用/ABIDE/BIDS命名候选；人工确认身份 |
| Stats 提取 | `neurostruct stats` | DK68、DKT62、Destrieux148、ASEG、白质、灰白对比、全局、曲率、长宽表 |
| 数值 QC | `neurostruct screen` | 历史拓扑警报、缺区、原始厚度SD筛查 |
| 目视 QC | `neurostruct qc` | 内部边界、输入/掩膜/标注、外部DK；分包回传 |
| 表型连接 | `neurostruct database` | 按数据集/站点/被试/访视精确关联，冲突不静默处理 |

## 快速开始（GridView E-Shell）

```bash
export PATH=/opt/gridview/slurm/bin:$PATH
export NEUROSTRUCT_PYTHON=/path/to/your/python
export PYTHONPATH="$PWD/code${PYTHONPATH:+:$PYTHONPATH}"
# 可不安装包；后续用该 Python 直接运行 CLI。
"$NEUROSTRUCT_PYTHON" -m neurostruct.cli --help
mkdir -p manifests runs outputs
cp configs/gridview.example.json configs/site.local.json
# 按实际情况编辑配置与任务清单。示例的路径并不真实存在。
"$NEUROSTRUCT_PYTHON" -m neurostruct.cli doctor --config configs/site.local.json
"$NEUROSTRUCT_PYTHON" -m neurostruct.cli recon plan --config configs/site.local.json --manifest tasks.local.csv --output runs/recon01
bash scripts/submit_recon.sh runs/recon01
```

提交前检查计划、资源及已有作业。耗时扫描/解包、重建、提取、绘图放到计算节点，不在登录节点直接跑。用户可直接用 `sbatch --wrap`，无需网页作业模板。详见 PDF 中的真实命令与参数表；对其他软件版本、不同集群或高分辨率特殊流程，先验证再调整。

## 使用约束

- 显式输入清单是唯一处理依据；不要靠文件名猜模态或身份。ID 按字符串处理，访视与重复扫描不能混合。
- 不覆盖原始数据或正式结果，不自动删除失败产物。不以 `done` 或最终 Euler=2 认定科研质量合格。
- 所有实际数据、真实 MRI/QC 图、个人路径、许可证和历史内部台账保留在受控共享盘，不随仓库发布。
- 研究设计、ComBat、TD参考、SuStaIn、样本纳入及重复身份判定由各课题另行冻结。

[字段规范](docs/SCHEMA.md) · [故障手册](docs/TROUBLESHOOTING.md) · [验证记录](docs/VALIDATION.md) · [限制](docs/LIMITATIONS.md) · [引用资料](docs/REFERENCES.md)

## Source directory / 代码目录

`code/neurostruct/` contains the Python package. The package name and CLI are unchanged. See the expanded step-by-step manuals in `docs/`. Teaching images are for restricted internal use; consult [figure sources](docs/FIGURE_SOURCES.md) before sharing. The [reference dictionary](docs/数据字典.csv) is distinct from the runtime Data_Dictionary.csv.
