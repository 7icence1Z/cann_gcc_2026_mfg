# -*- coding: utf-8 -*-
"""v309 `selfprobe` 的本地验收。

探针门控 = `!(bx <= 1 && by <= 1 && m*k == 2400)` ⇒ 本地 519 条里**只有 m*k == 2400 的那几条**走原路径。
所以验收分两类：
  ① 门控**关**的用例（含用例 1 形态 M=75,K=32 ⇒ m*k = 2400）：输出必须与 v273 **逐元素全等**；
  ② 门控**开**的用例：输出必须是每槽 `(i, i)`（探针语义），且 `row0` 全槽 `= i`。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v309-selfprobe"


def gate_off(c):
    bx, by = len(c["px"]) - 1, len(c["py"]) - 1
    return bx <= 1 and by <= 1 and len(c["y"]) * int(c["K"]) == 2400


def probe_expected(c):
    m, k = len(c["y"]), int(c["K"])
    row0 = [i for i in range(m) for _ in range(k)]
    return row0, list(row0)


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3090)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    src = (TARGET / "op_kernel/radius.cpp").read_text(encoding="utf-8")
    assert "RadiusPut(o0, o1, slot + c, i, i, a0, b0, a1, b1);" in src
    assert "if (!probe && (r > 0.0f || r2 > 0.0f))" in src
    assert "slot + c, i, -2" not in src and "slot + c,  i, -2" not in src

    cases = list(fixtures())
    a, _, rej_a = run(cases, len(cases), package=TARGET)
    b, _, rej_b = run(cases, len(cases), package=BASE)
    assert not rej_a and not rej_b, (rej_a, rej_b)
    assert a.keys() == b.keys()

    n_off = n_on = 0
    for key in a:
        c = cases[key[0]]
        assert a[key]["UNW"] == 0 and a[key]["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        if gate_off(c):
            assert a[key]["out"] == b[key]["out"], \
                "%s (bn=%d)：门控关时必须与 v273 逐元素全等" % (c["name"], key[1])
            n_off += 1
        else:
            r0, r1 = probe_expected(c)
            assert a[key]["out"][: len(r0)] == r0, "%s：row0 不是全槽 i" % c["name"]
            assert a[key]["out"][len(r0):] == r1, "%s：row1 不是全槽 i" % c["name"]
            n_on += 1
    print("门控关 %d 组：与 v273 逐元素全等；门控开 %d 组：每槽 (i, i)" % (n_off, n_on))

    one = [tp1_case()]
    assert gate_off(one[0])
    a1, _, _ = run(one, 1, package=TARGET)
    b1, _, _ = run(one, 1, package=BASE)
    for key in a1:
        assert a1[key]["out"] == b1[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1, m*k=2400)：%d 个核数下与 v273 逐元素全等" % len(a1))

    print("预登记格点：c = m ⇒ p = 0.5 + 1/(2K) ⇒ K=4:0.625  K=8:0.5625  K=16:0.53125  K=32:0.515625")
    print("            c = 0 ⇒ p = 0.5（golden 列表不含查询自身）")
    print("PASS: v309 self-probe")


if __name__ == "__main__":
    main()
