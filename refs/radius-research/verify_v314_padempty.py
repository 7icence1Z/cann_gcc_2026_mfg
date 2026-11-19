# -*- coding: utf-8 -*-
"""v314 `padempty` 的本地验收：空槽两行都写 -1，其余语义与 v313 逐字相同。

参考语义 = v313 的三区规则（头 = 全量升序前 min(c,K) 个、尾 = 从 px[b+1] 回绕），
**唯一区别**：不足 K 的槽写 (-1,-1)（v313 的探针口写 (i,-2)）。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v314-padempty"


def batch_of(i, p, npb):
    b = 0
    while (b + 1) < npb and p[b + 1] <= i:
        b += 1
    return b


def lists(c):
    """每条查询的 K 元列表（不足 K 就是短的）。"""
    n, m, k = len(c["x"]), len(c["y"]), int(c["K"])
    r2 = c["r"] * c["r"]
    bx, by = len(c["px"]) - 1, len(c["py"]) - 1
    seg = 1 if bx > 1 else 0
    on = bool(c["r"] > 0.0 or r2 > 0.0)
    hit = [[on and sum((c["x"][j][t] - c["y"][i][t]) ** 2 for t in range(c["D"])) <= r2
            for j in range(n)] for i in range(m)]
    out = []
    for i in range(m):
        b = batch_of(i, c["py"], by) if by > 0 else 0
        if seg and b < bx:
            xb, xbe = c["px"][b], c["px"][b + 1]
        else:
            xb = xbe = 0
        ok = [j for j in range(n) if hit[i][j] and not (c["ign"] and j == i)]
        if not seg:
            out.append(ok[:k])
            continue
        if not (b < bx):
            out.append([])          # 查询号超出最后一个 x 批 ⇒ 整段留空（写 -1,-1）
            continue
        if not (xbe > xb) or n <= 0:
            # 空批（px[b] == px[b+1]）⇒ v313 分支不生效 ⇒ 退回 v307 的回绕序（从 xb 起环绕）
            out.append([j for j in (list(range(xb, n)) + list(range(0, xb)))
                        if hit[i][j] and not (c["ign"] and j == i)][:k])
            continue
        cc = sum(1 for j in range(xb, xbe) if hit[i][j] and not (c["ign"] and j == i))
        ch = min(cc, k)
        head = ok[:ch]
        tail = [j for j in (list(range(xbe, n)) + list(range(0, xb)))
                if hit[i][j] and not (c["ign"] and j == i)]
        out.append((head + tail)[:k])
    return out


def expected(c):
    k = int(c["K"])
    row0, row1 = [], []
    for i, got in enumerate(lists(c)):
        for s in range(k):
            if s < len(got):
                row0.append(i)
                row1.append(got[s])
            else:
                row0.append(-1)
                row1.append(-1)
    return row0, row1


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3130)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for p in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / p).read_bytes() == (TARGET / p).read_bytes(), p

    cases = list(fixtures())
    got, _, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected

    filled = total = pads = 0
    for key in got:
        c = cases[key[0]]
        rec = got[key]
        assert rec["UNW"] == 0 and rec["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        r0, r1 = expected(c)
        assert rec["out"][: len(r0)] == r0, (c["name"], "row0 与参考不符（bn=%d）" % key[1])
        assert rec["out"][len(r0):] == r1, (c["name"], "row1 与参考不符（bn=%d）" % key[1])
        filled += sum(1 for v in r1 if v != -1)
        pads += sum(1 for v in r1 if v == -1)
        total += len(r1)
    print("与独立参考逐元素全等：%d 个 (用例, 核数) 组合；已填 %d、空槽 %d（共 %d）"
          % (len(got), filled, pads, total))
    assert pads > 0, "空槽一支没被触发，本验收无效"

    one = [tp1_case()]
    a, _, ra = run(one, 1, package=TARGET)
    b, _, rb = run(one, 1, package=BASE)
    assert not ra and not rb and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1)：与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v314 pad (-1,-1)")


if __name__ == "__main__":
    main()
