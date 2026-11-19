# -*- coding: utf-8 -*-
"""v310 `batchlocal` 的本地验收：与**独立写出的 Python 参考**逐元素对拍。

参考语义（本文件自己实现，不复用 tools/radius_ref.py）：
  对每个查询 i：
    b = 满足 py[b] <= i < py[b+1] 的批号
    seg 有效（bx > 1）且 b < bx ⇒ 扫描序 = [px[b], n) + [0, px[b])（环绕），
                                  且 **第一段命中的 row1 写批内局部号 j − px[b]**
    否则                        ⇒ 扫描序 = [0, n)，row1 写全局号 j
    按扫描序取前 k 个满足 d2 <= r*r 且 not(ign and j == i) 的 j（剔除基准仍是全局号）
  输出（探针版）：已填槽 (i, 写值)；空槽 (i, -2)，row0 恒 = i。
"""
from search_tp2_host_chain import entry, fixtures, ref, run

BASE = entry.ROOT / "ops/radius/v273-v202-lineowner"
TARGET = entry.ROOT / "ops/radius/v310-batchlocal"


def ref_batchlocal(c):
    n, m, k = len(c["x"]), len(c["y"]), int(c["K"])
    r2 = c["r"] * c["r"]
    bx, by = len(c["px"]) - 1, len(c["py"]) - 1
    seg = 1 if bx > 1 else 0
    row0, row1 = [0] * (m * k), [0] * (m * k)
    local_report = []
    for i in range(m):
        b = 0
        for t in range(by):
            if c["py"][t] <= i < c["py"][t + 1]:
                b = t
                break
        if seg and b < bx:
            xb, xe = c["px"][b], n      # 第一段 = 后缀 [px[b], n)
            xbe = c["px"][b + 1]        # 批内段右端（只有 [xb, xbe) 写局部号）
        elif seg:
            xb, xe = 0, 0               # 批号越界 ⇒ 整段空
            xbe = 0
        else:
            xb, xe = 0, n               # seg 关 ⇒ 全量
            xbe = 0
        off = xb if (seg and xe > 0) else 0
        order = list(range(xb, xe)) + list(range(0, xb))
        got = []
        if not (c["r"] > 0.0 or r2 > 0.0):   # C3: r == 0 ⇒ 该查询整段无命中
            order = []
        for j in order:
            if c["ign"] and j == i:
                continue
            d2 = sum((c["x"][j][t] - c["y"][i][t]) ** 2 for t in range(c["D"]))
            if d2 <= r2:
                # 只有批内段 [xb, xbe) 减基址；回绕段（j < xb）与批外段（j >= xbe）写全局号
                got.append(j - off if (off and xb <= j < xbe) else j)
                if len(got) == k:
                    break
        if off:
            local_report.append((i, off, len(got)))
        for s in range(k):
            row0[i * k + s] = i
            row1[i * k + s] = got[s] if s < len(got) else -2
    return row0, row1, local_report


def tp1_case():
    import numpy as np
    rng = np.random.default_rng(3100)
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
    nloc = 0
    for key in got:
        c = cases[key[0]]
        rec = got[key]
        assert rec["UNW"] == 0 and rec["CAN"] == 0, (c["name"], "UNW/CAN 非 0")
        r0, r1, lr = ref_batchlocal(c)
        assert rec["out"][: len(r0)] == r0, (c["name"], "row0 与参考不符（bn=%d）" % key[1])
        assert rec["out"][len(r0):] == r1, (c["name"], "row1 与参考不符（bn=%d）" % key[1])
        filled += sum(1 for v in r1 if v != -2)
        total += len(r1)
        nloc += len(lr)
    print("与独立参考逐元素全等：%d 个 (用例, 核数) 组合，填充 %d/%d = %.4f"
          % (len(got), filled, total, filled / float(total)))
    print("走了「局部号」分支的查询数（全部组合求和）= %d" % nloc)
    assert nloc > 0, "没有任何组合触发局部号分支 ⇒ 验收无效"

    one = [tp1_case()]
    a, _, rej_a = run(one, 1, package=TARGET)
    b, _, rej_b = run(one, 1, package=BASE)
    assert not rej_a and not rej_b and a.keys() == b.keys()
    for key in a:
        assert a[key]["out"] == b[key]["out"], "用例 1 形态与 v273 不一致（bn=%d）" % key[1]
    print("用例 1 形态 (M=75,K=32,bx=by=1)：与 v273 在 %d 个核数下逐元素全等" % len(a))
    print("PASS: v310 batch-local")


if __name__ == "__main__":
    main()
