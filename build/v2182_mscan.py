# -*- coding: utf-8 -*-
"""`v2182` 附注：扫 `m`，给出 kW 档 `shHist` 的**精确窗口**（用 `v2182_verify.layout_v2173` 同一个模型）。

模型已被 `build/v2182_verify.py` 的探针 14/15 在 6 个 kW 形上逐形验证（G/C/hInO1 全中）。
本脚本只做代数普查，不编译、不跑内核 ⇒ 结论仍是 `[LOCAL]`，但它把 §4.2 的窗口从"约"变成"精确区间"。

用法：python -X utf8 -B build/v2182_mscan.py
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
M_LO, M_HI = 1024, 131072


def _layout():
    spec = importlib.util.spec_from_file_location('_vv', os.path.join(ROOT, 'build', 'v2182_verify.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # v2182_verify 有 __main__ 保护，import 不跑主流程
    return mod.layout_v2173


LAY = _layout()


def merge(ms, period):
    """把 m 列表按时钟周期 period 合并成"每 period 一段"的紧凑写法：返回 [(a,b)] 连续块。"""
    out = []
    for m in ms:
        if out and m == out[-1][1] + 1:
            out[-1][1] = m
        else:
            out.append([m, m])
    return out


def rle(seq):
    """按 period 求出 `[lo, hi]` 上的 RLE（周期 8 的位图）⇒ 返回 (mask8 从 lo 起, 段数)。"""
    return None


def show(n, k):
    print('\n### n=%d  k=%d  (kW=%s)' % (n, k, (k & 7) != 0))
    keys = {}          # key -> [count, mmin, mmax, set(m%8)]
    nfail = 0
    fail_max = 0
    falses = {}        # (C,hO1) -> list of m
    for m in range(M_LO, M_HI + 1):
        L = LAY(n, m, k, 2, False)
        if L is None:
            nfail += 1
            fail_max = max(fail_max, m)
            continue
        key = (L[1], int(L[2]), int(L[5]))
        e = keys.setdefault(key, [0, m, m, set()])
        e[0] += 1
        e[2] = m
        e[3].add(m % 8)
        if key[2] == 0:
            falses.setdefault((key[0], key[1]), []).append(m)
    tot = M_HI - M_LO + 1
    print('   布局搜索失败（return false，不进阶段 3）：%d 个 m（max m = %d）' % (nfail, fail_max))
    print('   %-6s %-6s %-8s %-8s %-8s %-8s %s' % ('C', 'hO1', 'shHist', '个数', '占比', 'min m', 'max m  / 出现在 m%8 ∈'))
    for key in sorted(keys):
        C, hO1, sh = key
        c, a, b, res = keys[key]
        print('   %-6d %-6d %-8d %-8d %-8s %-8d %d  /  %s'
              % (C, hO1, sh, c, '%.1f%%' % (100.0 * c / tot), a, b, sorted(res)))
    print('   **shHist=false 合计 %d 个 m（%.1f%%）**' % (sum(len(v) for v in falses.values()),
                                                      100.0 * sum(len(v) for v in falses.values()) / tot))
    for (C, hO1), ms in sorted(falses.items()):
        segs = merge(ms, 8)
        # 只打印前 12 段 + 段数（碎片由 m%8 抖动造成，周期 ≤ 8）
        print('     C=%d hO1=%d : %d 个 m，%d 段；前几段 %s'
              % (C, hO1, len(ms), len(segs),
                 ', '.join('[%d,%d]' % (a, b) for a, b in segs[:10])))
    return


if __name__ == '__main__':
    for (n, k) in ((8192, 9), (8192, 12), (8192, 31), (8192, 13), (4096, 9), (4096, 12)):
        show(n, k)
