# -*- coding: utf-8 -*-
"""WR511 stage —— 把 `v532-probe-wr511` 这具孪生送到 DevLab 并按 diag 臂做 A/B。

复用 `wr_stage.py` 的全部传输/编译/运行逻辑（**不改那个文件，`build/` 既有脚本冻结**），
只把「要传的包」从 `_pkg`（v373 孪生）换成 `_pkg511`（v511 孪生）。

    python -B build/devlab/wr/wr511_stage.py up        # 传 7 个源文件 + driver
    python -B build/devlab/wr/wr511_stage.py build     # 真机编译 + install
    python -B build/devlab/wr/wr511_stage.py run 30 0,1,2,3   # A/B：基 / 命中去掉 / 空槽去掉 / 都去掉
    python -B build/devlab/wr/wr511_stage.py poll
    python -B build/devlab/wr/wr511_stage.py sh "<cmd>"

判据（三条，见 `ops/radius/v532-probe-wr511/NOTES.md`）：
  ① `0` 臂的 OUTBIN 必须与 `v511` 真机 OUTBIN 逐字节相同（否则孪生没资格当仪器）；
  ② median，≥10 轮 × 30 reps，四臂都要跑；
  ③ `1+2 ≠ 3` 说明有耦合，先解释再采信。

⚠️ 远端目录与 `wr_stage.py` 共用 `/workspace/dsh/wr`（临时诊断区）⇒ **wr511 的 up 会覆盖 v373 孪生**，
   需要时重新 `wr_stage.py up` 即可。两具孪生不同时在线，这是刻意的（避免读错包）。
"""
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import wr_stage  # noqa: E402

# [v540] 允许用环境变量换孪生目录：`WR_PKG=_pkg511p` ⇒ 送 v540-plane 那具做真机 A/B。
PKG = HERE / os.environ.get("WR_PKG", "_pkg511")
if not PKG.exists():
    print("缺 %s —— 先跑 python -B build/devlab/wr/wr511_mk.py" % PKG)
    sys.exit(2)

# 只换包路径，driver 与远端路径不动
wr_stage.PKG = PKG
wr_stage.FILES = [
    (rel, wr_stage.DRV if rel == "harness_driver.cpp" else PKG / rel)
    for rel, _ in wr_stage.FILES
]
for rel, path in wr_stage.FILES:
    if not path.exists():
        print("缺文件 %s -> %s" % (rel, path))
        sys.exit(2)

argv = sys.argv[1:]
if not argv:
    print(__doc__)
    print("[wr511] 只打印用法，未触网。")
    sys.exit(0)
if argv and argv[0] == "run" and len(argv) <= 2:
    argv = ["run", argv[1] if len(argv) > 1 else "30", "0,1,2,3"]
print("[wr511] PKG=%s" % PKG)
sys.exit(wr_stage.main(argv))
