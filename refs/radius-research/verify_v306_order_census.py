# -*- coding: utf-8 -*-
"""v306 `ordercensus` 的本地验收（真实 host + kernel + tiling，只把 CANN API 换成桩）。

三条：
  ① host 与两个 tiling 头必须与 v273 逐字节相同（只改了 kernel）；
  ② 探针生效时：row0 每个槽 = i（v305 已实测 golden 侧全槽为 i），
     row1 = v273 的 row1 把 `-1` 换成 `-2`（其余原样）⇒ 与 v273 唯一的差别就是空槽的两个值；
     且 `UNW = 0` / `CAN = 0`；
  ③ 用例 1 形态（bx=by=1 且 m*k==2400）⇒ 探针恒关 ⇒ 输出与 v273 **逐元素全等**。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v306-ordercensus"


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3060)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    cases = list(fixtures())
    assert all(int(c["py"][-1]) * int(c["K"]) != 2400 for c in cases), "fixtures 里混进了用例 1 形态"
    got, _, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected
    ref273, _, rej = run(cases, len(cases), package=BASE)
    assert not rej
    assert got.keys() == ref273.keys(), "两组核数不一致"

    padded = 0
    for key in got:
        c = cases[key[0]]
        m, k = int(c["py"][-1]), int(c["K"])
        rec, base = got[key], ref273[key]
        assert rec["UNW"] == 0, (c["name"], "未写槽 %d" % rec["UNW"])
        assert rec["CAN"] == 0, (c["name"], "越界写 %d" % rec["CAN"])
        want0 = [i for i in range(m) for _ in range(k)]
        want1 = [-2 if v == -1 else v for v in base["out"][len(want0):]]
        assert rec["out"][: len(want0)] == want0, (c["name"], "row0 不是全槽 i")
        assert rec["out"][len(want0):] == want1, (c["name"], "row1 与 v273 的 -1→-2 映射不符")
        padded += sum(1 for v in want1 if v == -2)
    print("探针输出逐元素全等：%d 个 (用例, 核数) 组合，其中空槽 %d 个（row1 = -2）" % (len(got), padded))

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
        assert a[key]["UNW"] == b[key]["UNW"] and a[key]["CAN"] == b[key]["CAN"] == 0
    print("用例 1 形态 (M=75,K=32,m*k=2400)：v306 与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v306 order-census")


if __name__ == "__main__":
    main()
