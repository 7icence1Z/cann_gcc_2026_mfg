# -*- coding: utf-8 -*-
"""v2260 的 o0/o1 64 B 对齐门"能不能静默拒绝"的本地实证。

机理：`o1 = o0 + 8*(m*k)` 字节 ⇒ `o1 & 63 == 0` ⟺ `8 | (m*k)`。
      臂要求 64 B，而仓内自己的"唯一真正的对齐条件"只有 `4 | ze`（32 B，见 radius.cpp L6382-6385）。
      本地 34 用例 + 我的 smoke/cover 全部 `m*k % 8 == 0`（m ∈ {4320, 8192, 4320}）⇒ 这条门一次没被碰过。

四档（全部 d=2 / f32 / !seg / n=5000 / bn=40）：
  al-ze8-ok   m=8192 k=12  ze=98304  %8=0 ⇒ o1 64 B 对齐（对照，臂该进）
  al-ze4-32b  m=8195 k=12  ze=98340  %8=4 ⇒ o1 只有 32 B 对齐（64 B 门该拒）
  al-ze4-k7   m=8195 k=7   ze=57365  %8=5 ⇒ o1 连 32 B 都不对齐（32 B 门也该拒）
  al-ze2-k7   m=8194 k=7   ze=57358  %8=6 ⇒ 同上，另一种残差

用法：python -B build\v2260_merge\probe_align.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

CASES = [
    ('al-ze8-ok',  5000, 8192, 2, 12, 6.0, 'f32', 0, 400, 0),
    ('al-ze4-32b', 5000, 8195, 2, 12, 6.0, 'f32', 0, 400, 0),
    ('al-ze4-k7',  5000, 8195, 2,  7, 6.0, 'f32', 0, 400, 0),
    ('al-ze2-k7',  5000, 8194, 2,  7, 6.0, 'f32', 0, 400, 0),
]


def main():
    for cs in CASES:
        ze = cs[2] * cs[4]
        print('%-12s m=%-6d k=%-2d ze=%-7d ze%%8=%d  o1@%dB' % (cs[0], cs[2], cs[4], ze, ze % 8, (8 * ze) % 64))
    rc = run.run('v2260-c5c6-combo', '_v60al', CASES, 'pass', force_c6=True, bns=(40,))
    print('rc=%d' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
