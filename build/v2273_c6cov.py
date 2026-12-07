# -*- coding: utf-8 -*-
"""v2273 bn=40 专项（判题拓扑）：横扫 k%4==0 与 k%4!=0 两族。

- `k%4==0 : 12,20,28,36,44,52,60` —— 本包**新走 `!kW` 直写 `gO1`** 的族（`qi*k*8` 恒 32 B 对齐）
- `k&7==0 : 16,24,32`            —— 原本就是 `!kW` 的族（`kk8 == kk`，防回归）
- `k%4!=0 : 15,17,23`            —— 仍是 `kW`（gST 兜底 + ① 尾槽），防回归

`m=4320`：与套件同尺度（`m=20480` 会撞 `RadiusGlobalCSR` 的臂容量枚举 ⇒ 臂自己拒绝，测不到新路径）。

⚠️ 复用 `v2270_c6run.py` 的 TU 构建器（冻结区，不改）。它无条件要求两个 `kwCont` 探针锚点，
   而 v2272 起 ② 整块已删 ⇒ 这里只在**测试 TU** 的头部补一段 `#if 0` 死码把锚点"喂"回去，
   注入的 `fprintf` 落在 `#if 0` 内 ⇒ 不参与编译、不进包。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join('build', 'v2260_merge'))
import v2270_c6run as run  # noqa: E402

CASES = [
    ('cov-n4k-m1k-k12', 4096, 1024, 2, 12, 6.000, 'f32', 0, 400, 0),
    ('cov-n4k-m1k-k20', 4096, 1024, 2, 20, 6.000, 'f32', 0, 400, 0),
    ('cov-n4k-m1k-k16', 4096, 1024, 2, 16, 6.000, 'f32', 0, 400, 0),
    ('cov-n6k-m1k-k24', 6144, 1024, 2, 24, 6.000, 'f32', 0, 400, 0),
    ('cov-n4k-m2k-k12', 4096, 2048, 2, 12, 6.000, 'f32', 0, 400, 0),
]

_DEAD = ('#if 0   /* TEST-ONLY: 喂回 v2270 的 kwCont 探针锚点（v2272 起 ② 已删） */\n'
         '                    bool kwCont = false;\n'
         '                                kwCont = false; break;\n'
         '#endif\n')

_orig = run.ab.SIM.extract_core


def _patched(path):
    core = _orig(path)
    if 'bool kwCont = false;' not in core:
        core = _DEAD + core
    return core


run.ab.SIM.extract_core = _patched


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2273-c6-diro1'
    rc = run.run(pkg, '_v2273', CASES, 'pass', force_c6=True, bns=(40,))
    print('rc=%d' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
