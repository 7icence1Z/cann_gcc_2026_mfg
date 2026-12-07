# radius 算子验收交付说明

**任务**：2026年8月CANN社区任务 · radius 算子开发（Ascend 950PR）
**算子**：`torch_cluster.radius` / `radius_graph` 兼容 NPU 实现
**仓库**：https://gitcode.com/KuaaMU/ops-gnn （分支 master，邀请 Ascend-CANN 为开发者）

---

## 一、交付内容

```
radius_acceptance/
├── 01_测试用例/                 # 可复现的测试代码
│   ├── test_radius.py           # 官方 self_test_case 25 用例（torch.equal 精确顺序）
│   ├── test_radius_custom.py    # 自研补充 15 用例
│   ├── conftest.py              # pytest fixture（自动清 NPU 缓存）
│   ├── benchmark/run_benchmark.py  # 官方性能基准脚本
│   └── scripts/                 # GT/矩阵/位精确/性能 测试脚本
├── 02_自测报告/
│   ├── selftest_report.md       # 自测报告（精度/性能/截图索引）
│   └── radius自验证报告.xlsx     # 自验证表格（TC 组织 + 截图）
├── 03_测试步骤指导/
│   └── test_readme.md           # 详细测试步骤（可复现）
└── 04_截图附件/
    └── *.png                    # 全部测试运行截图
```

## 二、测试结果摘要

| 测试 | 结果 |
|---|---|
| 官方 test_radius.py（25 用例） | 25/25 PASS |
| 自研 test_radius_custom.py（15 用例） | 15/15 PASS |
| GT 管道（集合等价） | 30/30 PASS |
| 完整矩阵（位精确/集合） | 33/33 PASS |
| 位精确（bit-wise） | 14/14 PASS |
| AscendOpTest | 3/3 bit-wise PASS |
| 官方 benchmark | 10/10 行通过预算 |

## 三、性能数据（官方 mean 口径 warmup20/iters100）

| 场景 | A100(us) | 预算(us) | NPU(us) | 预算占用 | 判定 |
|---|---|---|---|---|---|
| N=8K r=0.8 fp32 | 2118 | 3530 | 2644 | 74.9% | PASS |
| N=16K r=0.5 fp32 | 3916 | 6527 | 3228 | 49.5% | PASS |
| N=32K r=0.3 fp32 | 8446 | 14077 | 5125 | 36.4% | PASS |
| N=64K r=0.2 fp32 | 20830 | 34717 | 7959 | 22.9% | PASS |
| N=64K r=0.3 fp32 | 20902 | 34837 | 9481 | 27.2% | PASS |
| N=8K r=0.8 fp16 | 2269 | 3782 | 2941 | 77.8% | PASS |
| N=16K r=0.5 fp16 | 4424 | 7373 | 3427 | 46.5% | PASS |
| N=32K r=0.3 fp16 | 10082 | 16803 | 5251 | 31.3% | PASS |
| N=64K r=0.2 fp16 | 28418 | 47363 | 8636 | 18.2% | PASS |
| N=64K r=0.3 fp16 | 28470 | 47450 | 10424 | 22.0% | PASS |

全部通过预算（NPU 耗时 <= A100/0.6）。

## 四、复现步骤

见 `03_测试步骤指导/test_readme.md`，含：
1. 构建（bash scripts/build.sh python --npu-arch dav-3510）
2. 官方/自研 pytest
3. GT 管道、矩阵、位精确
4. 性能基准（benchmark/run_benchmark.py）
5. AscendOpTest

## 五、代码位置

- Host：`csrc/npu/host/radius/radius.cpp`
- Kernel：`csrc/npu/kernel/radius/radius_kernel.cpp`
- Python：`python/ops_gnn/radius.py`
- README：`python/ops_gnn/radius_README.md`（5-Section）
