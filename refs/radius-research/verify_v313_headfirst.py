# -*- coding: utf-8 -*-
"""v313 `headfirst` 的本地验收：与**独立写出的 Python 参考**逐元素对拍。

参考语义（probe 口，非 probe 路径 = v307/v273 原路径）：
  对每个查询 i：
    b = 满足 py[b] <= i 的最大 b（上限 by-1；by == 0 时 b = 0）——与 v307 一致，**用 ptr_y 查批**
    seg 有效（bx > 1）且 b < bx ⇒ xb = px[b]、xbe = px[b+1]、n = len(x)
      v313 生效（xbe > xb）：c = `[xb, xbe)` 里的命中数（含剔除）
        头 = 全数组 `[0, n)` 升序的前 min(c, K) 个命中
        尾 = `[xbe, n)` ++ `[0, xb)` 升序的命中
        列表 = (头 + 尾)[:K]
      否则（b >= bx / 空批）⇒ 列表 = 空
    否则 seg 关 ⇒ 列表 = 全数组 `[0, n)` 升序的前 K 个命中
  输出（探针版）：已填槽 (i, j)；空槽 (i, -2)，row0 恒 = i。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v313-headfirst"


def batch_of(i, p, npb):
    b = 0
    while (b + 1) < npb and p[b + 1] <= i:
        b += 1
    return b


def _lists(c):
    """每条查询的 (v313 列表, v307 L 列表, 是否进了 v313 分支, 头槽数)。"""
    n, m, k = len(c["x"]), len(c["y"]), int(c["K"])
    r2 = c["r"] * c["r"]
    bx, by = len(c["px"]) - 1, len(c["py"]) - 1
    seg = 1 if bx > 1 else 0
    hit = [[sum((c["x"][j][t] - c["y"][i][t]) ** 2 for t in range(c["D"])) <= r2
            for j in range(n)] for i in range(m)]
    if not (c["r"] > 0.0 or r2 > 0.0):      # C3: r == 0 ⇒ 该查询整段无命中
        hit = [[False] * n for _ in range(m)]
    out = []
    for i in range(m):
        b = batch_of(i, c["py"], by) if by > 0 else 0
        if seg:
            if b < bx:
                xb, xe, xbe = c["px"][b], n, c["px"][b + 1]
            else:
                xb, xe, xbe = 0, 0, 0
        else:
            xb, xe, xbe = 0, n, 0
        ok = [j for j in range(n) if hit[i][j] and not (c["ign"] and j == i)]
        gotL = [j for j in (list(range(xb, xe)) + list(range(0, xb))) if j in set(ok)][:k]
        if seg and b < bx and xbe > xb and n > 0:
            cc = sum(1 for j in range(xb, xbe) if hit[i][j] and not (c["ign"] and j == i))
            ch = min(cc, k)
            head = [j for j in ok if j < n][:ch]
            tail = [j for j in (list(range(xbe, n)) + list(range(0, xb))) if hit[i][j]
                    and not (c["ign"] and j == i)]
            got313 = (head + tail)[:k]
            out.append((got313, gotL, True, len(head)))
        else:
            out.append((gotL, gotL, False, 0))
    return out


def ref_v313(c):
    k = int(c["K"])
    row0, row1 = [], []
    stats = dict(branch=0, head=0, diff=0, short=0)
    for got313, gotL, on, nhead in _lists(c):
        if on:
            stats["branch"] += 1
            stats["head"] += nhead
            stats["diff"] += sum(1 for s in range(min(len(got313), len(gotL)))
                                 if got313[s] != gotL[s])
        if len(got313) < k:
            stats["short"] += 1
        for s in range(k):
            row0.append(0)   # 占位，下面统一改成 i
            row1.append(got313[s] if s < len(got313) else -2)
    m = len(c["y"])
    for i in range(m):
        for s in range(k):
            row0[i * k + s] = i
    return row0, row1, stats


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3130)
    pts = (rng.integers(-4, 5, (75, 2)) / 4).tolist()
    return ref.case("tp1_shape_75x32", 2, 32, 1.0, False, [0, 75], [0, 75], pts, pts)


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path

    cases = list(fixtures())
    got, _, rejected = run(cases, len(cases), package=TARGET)
    assert not rejected, rejected

    filled = total = 0
    branch = head = diff = 0
    for key in got:
        c = cases[key[0]]
        rec = got[key]
        assert rec["UNW"] == 0 and rec["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        r0, r1, st = ref_v313(c)
        assert rec["out"][: len(r0)] == r0, (c["name"], "row0 与参考不符（bn=%d）" % key[1])
        assert rec["out"][len(r0):] == r1, (c["name"], "row1 与参考不符（bn=%d）" % key[1])
        filled += sum(1 for v in r1 if v != -2)
        total += len(r1)
        branch += st["branch"]
        head += st["head"]
        diff += st["diff"]
    print("与独立参考逐元素全等：%d 个 (用例, 核数) 组合，填充 %d/%d = %.4f"
          % (len(got), filled, total, filled / float(total)))
    print("进入 v313 分支的查询数 = %d，其中头部槽数 = %d，头与 v307 回绕序不同的槽数 = %d"
          % (branch, head, diff))
    assert branch > 0 and head > 0 and diff > 0, "探针没有真正改到输出，验收无效"

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1)：与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v313 head-first")


if __name__ == "__main__":
    main()
