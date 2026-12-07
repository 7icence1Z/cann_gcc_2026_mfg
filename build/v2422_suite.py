# -*- coding: utf-8 -*-
"""[v2422-c6rowbatch] 门禁 = run_suite 的 34 例 + **截断夹具**（35 例）。

为什么必须单建一个脚本：`build/v2202_suite/run_suite.py` 在冻结区（`AGENTS §0：build/ 既有脚本一律冻结`），
而本包的语义风险**不在**它覆盖的那 34 例里 —— Step A 已证明原夹具**从不截断**
（`q_full = 0`、`nh <= 17 = k`），而本包改的正是写回路径 ⇒ `(-1,-1)` 补齐与 first-K 截断在本地是零覆盖。

截断夹具怎么来的（`build/v2422_probe.py` 实测，不是猜的）：
  判题 c6 形状 `n=5184 m=15232 k=17 r=6.0 half=400` 命中 ≈ 3.5 个/查询；
  把 `r` 抬到 **32** ⇒ 命中 ≈ 26 个/查询 ⇒ 插桩读到 `cnt >= kk`（满行钳位）**86 次**、
  `jj >= rw[kk-1]`（尾比较 continue）**63 次**，而 `csr_ok` 仍 **40/40**、`Σnq = 15232 = m`。
  ⇒ 这是**唯一**在本地能同时满足「`kW=true`（k=17 ⇒ k%8≠0）＋ 走 CSR 臂 ＋ 真截断」的档位：
  `r` 再抬（48）整池排序臂 `spOK` 会 100 % 接管、标量插入臂一次不进；`k=9,r=32` 则 CSR 臂整体回退。

用法：python -X utf8 -B build/v2422_suite.py [包名]
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

# name                    n     m     d  k   r      dtype ign same half bx by  bns
TRUNC = [
    ('trunc-c6-k17-r32', 5184, 15232, 2, 17, 32.0, 'f32', 0, False, 400, 1, 1, (40,)),
]


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2422-c6rowbatch'
    n0 = len(RS.CASES)
    RS.CASES = RS.CASES + TRUNC
    print('=' * 128)
    print('[v2422_suite] %s ：%d 例（基线 %d + 截断夹具 %d）' % (pkg, len(RS.CASES), n0, len(TRUNC)))
    print('=' * 128)
    return RS.main(['run_suite'] + sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
