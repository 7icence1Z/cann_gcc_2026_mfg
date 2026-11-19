# -*- coding: utf-8 -*-
"""v305 `row0-census` 的本地验收（走真实 host + 真实 kernel + 真实 tiling，只换 CANN API 为桩）。

三件事，缺一不算：
  ① 只改了 op_kernel/radius.cpp —— host 与两个 tiling 头必须与 v273 逐字节相同；
  ② 探针生效时（m*k != 2400 或 bx/by > 1）每个查询的 K 个槽必须**全部**被写成 (i, -2)，
     且驱动报的 UNW（未写槽数）= 0 / CAN（越界写）= 0 ⇒ 行归属过滤没漏槽、没重复越界；
  ③ 用例 1 形态（bx=by=1 且 m*k == 2400）探针恒关 ⇒ 输出必须与 v273 **逐元素全等**（Pass 的构造性保证）。
"""
import numpy as np

from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v305-row0-census"


def census(c):
    """探针的期望输出：row0 每个槽写查询号 i，row1 每个槽写 -2（永不命中）。"""
    m, k = int(c["py"][-1]), int(c["K"])
    want = [-2] * (2 * m * k)
    for i in range(m):
        for c0 in range(k):
            want[i * k + c0] = i
    return want


def tp1_case():
    """用例 1 形态：单批 + m*k == 2400 ⇒ probe 门控必须关掉。"""
    rng = np.random.default_rng(3050)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    cases = list(fixtures())
    assert all(int(c["py"][-1]) * int(c["K"]) != 2400 for c in cases)
    got, meta, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected
    probe_slots = 0
    for idx, rec in sorted(got.items()):
        c = cases[idx[0]]
        assert rec["UNW"] == 0, (c["name"], "未写槽 %d" % rec["UNW"])
        assert rec["CAN"] == 0, (c["name"], "越界写 %d" % rec["CAN"])
        want = census(c)
        assert rec["out"] == want, (c["name"], "探针输出不符：首个差异 slot=%d" % next(
            j for j in range(len(want)) if rec["out"][j] != want[j]))
        probe_slots += len(want)
    print("fixtures 探针输出逐元素全等：%d 个 (用例, 核数) 组合、%d 个元素" % (len(got), probe_slots))

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b
    assert a.keys() == b.keys(), (sorted(a), sorted(b))
    for key in a:
        va, vb = a[key], b[key]
        assert va["out"] == vb["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
        assert va["UNW"] == vb["UNW"] and va["CAN"] == vb["CAN"] == 0
    first = a[min(a)]
    print("用例 1 形态 (M=75,K=32,m*k=2400,E=%d)：v305 与 v273 在 %d 个核数下逐元素全等，UNW=%d"
          % (first["E"], len(a), first["UNW"]))
    print("PASS: v305 row0-census")


if __name__ == "__main__":
    main()
