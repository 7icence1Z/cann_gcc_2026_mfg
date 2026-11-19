# -*- coding: utf-8 -*-
"""v311 `xbatch` 的本地验收：与**独立写出的 Python 参考**逐元素对拍。

参考语义：
  对每个查询 i：
    b = 满足 px[b] <= i < px[b+1] 的批号（**用 ptr_x**，不是 ptr_y；i >= px[bx] 时钳到 bx-1）
    seg 有效（bx > 1）⇒ 扫描序 = [px[b], n) + [0, px[b])（环绕）
    否则            ⇒ 扫描序 = [0, n)（与 v273 的 seg=false 路径相同）
    按扫描序取前 k 个满足 d2 <= r*r 且 not(ign and j == i) 的 j
  输出（探针版）：已填槽 (i, j)；空槽 (i, -2)，row0 恒 = i。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v311-xbatch"


def batch_of_px(i, px, bx):
    """最大 b 使 px[b] <= i（b 上限 bx-1）。"""
    b = 0
    while (b + 1) < bx and px[b + 1] <= i:
        b += 1
    return b


def ref_xbatch(c):
    n, m, k = len(c["x"]), len(c["y"]), int(c["K"])
    r2 = c["r"] * c["r"]
    bx = len(c["px"]) - 1
    seg = 1 if bx > 1 else 0
    row0, row1 = [0] * (m * k), [0] * (m * k)
    nz = 0
    for i in range(m):
        b = batch_of_px(i, c["px"], bx) if bx > 0 else 0
        if seg:
            xb, xe = c["px"][b], n
        else:
            xb, xe = 0, n
        order = list(range(xb, xe)) + list(range(0, xb))
        got = []
        if not (c["r"] > 0.0 or r2 > 0.0):   # C3: r == 0 ⇒ 该查询整段无命中
            order = []
        for j in order:
            if c["ign"] and j == i:
                continue
            d2 = sum((c["x"][j][t] - c["y"][i][t]) ** 2 for t in range(c["D"]))
            if d2 <= r2:
                got.append(j)
                if len(got) == k:
                    break
        if seg and b > 0:
            nz += 1
        for s in range(k):
            row0[i * k + s] = i
            row1[i * k + s] = got[s] if s < len(got) else -2
    # golden 的起点 → 局部框（只用于统计）
    frames = []
    for i in range(m):
        b = batch_of_px(i, c["px"], bx) if bx > 0 else 0
        frames.append(c["px"][b] if seg else 0)
    return row0, row1, frames


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3110)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    cases = list(fixtures())
    got, _, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected

    filled = 0
    total = 0
    nonzero_frames = 0
    for key in got:
        c = cases[key[0]]
        rec = got[key]
        assert rec["UNW"] == 0 and rec["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        r0, r1, fr = ref_xbatch(c)
        assert rec["out"][: len(r0)] == r0, (c["name"], "row0 与参考不符（bn=%d）" % key[1])
        assert rec["out"][len(r0):] == r1, (c["name"], "row1 与参考不符（bn=%d）" % key[1])
        filled += sum(1 for v in r1 if v != -2)
        total += len(r1)
        nonzero_frames += sum(1 for v in fr if v != 0)
    print("与独立参考逐元素全等：%d 个 (用例, 核数) 组合，填充 %d/%d = %.4f"
          % (len(got), filled, total, filled / float(total)))
    print("起点非 0 的查询数（全部组合求和）= %d" % nonzero_frames)
    assert nonzero_frames > 0, "所有查询的起点都是 0 ⇒ 与 v273 无差别，验收无效"

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1)：与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v311 x-batch")


if __name__ == "__main__":
    main()
