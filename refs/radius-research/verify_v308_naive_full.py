# -*- coding: utf-8 -*-
"""v308 `naivefull` 的本地验收：与**独立写出的 Python 参考**逐元素对拍。

参考语义（朴素 numpy）：`seg` 恒关 ⇒ 每个查询都按 j = 0..N-1 升序扫全数组，
取前 k 个满足 `d2 <= r*r` 且 not(ign and j == i) 的 j；r <= 0 ⇒ 整段无命中。
输出（探针版）：已填槽 (i, j)、空槽 (i, -2)，row0 恒 = i。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v308-naivefull"


def ref_full(c):
    n, m, k = len(c["x"]), len(c["y"]), int(c["K"])
    r2 = c["r"] * c["r"]
    scan = c["r"] > 0.0 or r2 > 0.0
    row0, row1 = [0] * (m * k), [0] * (m * k)
    for i in range(m):
        got = []
        if scan:
            for j in range(n):
                if c["ign"] and j == i:
                    continue
                d2 = sum((c["x"][j][t] - c["y"][i][t]) ** 2 for t in range(c["D"]))
                if d2 <= r2:
                    got.append(j)
                    if len(got) == k:
                        break
        for s in range(k):
            row0[i * k + s] = i
            row1[i * k + s] = got[s] if s < len(got) else -2
    return row0, row1


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3080)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    cases = list(fixtures())
    got, _, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected

    filled = total = 0
    for key in got:
        c = cases[key[0]]
        rec = got[key]
        assert rec["UNW"] == 0 and rec["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        r0, r1 = ref_full(c)
        assert rec["out"][: len(r0)] == r0, (c["name"], "row0 与参考不符（bn=%d）" % key[1])
        assert rec["out"][len(r0):] == r1, (c["name"], "row1 与参考不符（bn=%d）" % key[1])
        filled += sum(1 for v in r1 if v != -2)
        total += len(r1)
    print("与独立参考逐元素全等：%d 个 (用例, 核数) 组合，填充 %d/%d = %.4f"
          % (len(got), filled, total, filled / float(total)))

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1)：与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v308 naive-full")


if __name__ == "__main__":
    main()
