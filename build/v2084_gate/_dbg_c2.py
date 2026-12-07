# -*- coding: utf-8 -*-
"""变更 2 的二级二分：c2 已经确定是 A!=B 的成因，这里再拆"到底踩了哪块 UB"。

  usable: u.spA / u.spB（阶段 5-6 才用，阶段 2 空闲，且都不与 `ppz` 别名）

  k_c2_spA.cpp —— 浮点中转从 `u.ppj` 换到 `u.spA`（int32 落点仍 `u.ppz`）
  k_c2_spB.cpp —— 浮点中转 `u.spA` + int32 落点 `u.spB`（**完全**不碰 ppj/ppz）
  k_c2_gx0.cpp —— 只把 `Cast` 的落点从 `u.ppz` 换成 `u.spB`（浮点中转仍 `u.ppj`）

  ⇒ 若 spA 绿 ⇒ `u.ppj` 在阶段 2 不是死区；若 spB 绿 ⇒ `u.ppz` 被踩；若都红 ⇒ 算术错。
"""
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DBG = ROOT / "build" / "v2084_gate" / "_dbg"

P_PJ2SA = [
    ("Muls(u.ppj, cidPZ", "Muls(u.spA, cidPZ"),
    ("Add(u.ppj, u.ppj, u.ppz", "Add(u.spA, u.spA, u.ppz"),
    ("Muls(u.ppj, cidPY", "Muls(u.spA, cidPY"),
    ("Add(u.ppj, u.ppj, cidPX", "Add(u.spA, u.spA, cidPX"),
    ("Cast(cidI, u.ppj", "Cast(cidI, u.spA"),
]
P_CI2SB = [("LocalTensor<int32_t> cidI = u.ppz.template ReinterpretCast<int32_t>();",
            "LocalTensor<int32_t> cidI = u.spB.template ReinterpretCast<int32_t>();")]


def main():
    t = io.open(str(DBG / "k_c2.cpp"), encoding="utf-8", newline="").read()
    outs = {}
    # spA：只换浮点中转
    a = t
    for x, y in P_PJ2SA:
        assert x in a, x
        a = a.replace(x, y, 1)
    outs["k_c2_spA.cpp"] = a
    # spB：浮点中转 spA + int32 落点 spB
    b = a
    for x, y in P_CI2SB:
        assert x in b, x
        b = b.replace(x, y, 1)
    outs["k_c2_spB.cpp"] = b
    # gx0：只换 int32 落点
    c = t
    for x, y in P_CI2SB:
        assert x in c, x
        c = c.replace(x, y, 1)
    outs["k_c2_gx0.cpp"] = c
    for name, body in outs.items():
        with io.open(str(DBG / name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        print("%-14s %7d B" % (name, len(body)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
