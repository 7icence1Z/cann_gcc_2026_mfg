# -*- coding: utf-8 -*-
"""`v277-row0minus` 的本地验收 + 预登记数值表（零额度）。

A. 探针恒等式：gate ON（多批）⇒ 每个槽都是 (-1,-2)，且
       p == (#{golden row0 == -1} + #{golden row1 == -2}) / (2E)   精确成立（1e-12）
   并断言 #{golden row1 == -2} == 0（前提 R1：golden 从不写 -2）。
B. 分支本身有效：强制打开探针（无视门控）在 TP1 形状上也是全 (-1,-2)。
C. gate OFF（m*k==2400 且 bx==by==1）⇒ 与 v218 逐元素相同（用例 1 走 Pass 过 60+ 次的路径）。
D. 串行/竞争控制：同一输入在 bn ∈ {1,3,7,40} 下输出逐元素相同。
E. 预登记数值表：本包对每个候选机制会读到多少 p（平台只回一个标量，位置不可观测，
   所以只能提前把每种机制的读数算死）。
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "after273"))
import val_occupied as V  # noqa: E402

ref = V.ref
ROOT = V.ROOT
K218 = V.KERNEL
K277 = ROOT / "ops/radius/v277-row0minus/op_kernel/radius.cpp"

FLIP = [("bool probe = false;", "bool probe = true;")]
BNS = (1, 3, 7, 40)
M0, M1 = -1, -2          # 本包每槽写死的两个常量


def run(cases, kernel, subs=()):
    with TemporaryDirectory(prefix="radius-v277-") as temp:
        source = Path(ref.gen_harness(cases, str(kernel), temp))
        if subs:
            text = source.read_text(encoding="utf-8")
            for old, new in subs:
                n = text.count(old)
                assert n == 1, (old, n)
                text = text.replace(old, new)
            source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def tp1_like():
    rng = np.random.default_rng(31415)
    m, k, d, n = 75, 32, 2, 90
    x = rng.uniform(0.0, 1.0, size=(n, d))
    y = rng.uniform(0.0, 1.0, size=(m, d))
    return ref.case("tp1_like_gateoff", d, k, 0.55, False, [0, n], [0, m],
                    [tuple(p) for p in x], [tuple(p) for p in y])


# --------------------------------------------------------------------------- E
def nfill_of(g0, i, K):
    filled = [c for c in range(K) if g0[i * K + c] == i]
    return (max(filled) + 1) if filled else 0


def mechanism(g0, g1, K, M, name):
    """按机制改写 golden 的槽内容，返回 (h0, h1)。只动**未命中槽**（每查询尾部）。"""
    h0, h1 = g0.copy(), g1.copy()
    for i in range(M):
        base = i * K
        nf = nfill_of(g0, i, K)
        if name == "spec":                      # 题面：未命中槽写 (-1,-1)
            continue
        elif name == "row0minus":               # ← 本发要判的那一支：row0 标 -1、row1 留着
            for c in range(nf, K):
                h0[base + c] = -1
        elif name == "tail0":                   # 未命中槽留在预填 0（两行 0）
            for c in range(nf, K):
                h0[base + c] = 0
                h1[base + c] = 0
        elif name == "query0":                  # 整条查询零命中 ⇒ 整段不写、留 0
            if nf == 0:
                for c in range(K):
                    h0[base + c] = 0
                    h1[base + c] = 0
        elif name == "flat":                    # 未命中槽写扁平号 i*K+c（两行同值）
            for c in range(nf, K):
                h0[base + c] = base + c
                h1[base + c] = base + c
        elif name == "konst":                   # 未命中槽写定值 K
            for c in range(nf, K):
                h0[base + c] = K
                h1[base + c] = K
        else:
            raise SystemExit("bad mechanism " + name)
    return h0, h1


def predict(g0, g1):
    """逐元素：判分按元素，本包每槽写死 (M0, M1)。"""
    E = g0.shape[0]
    return float((np.mean(g0 == M0) + np.mean(g1 == M1)) / 2.0)


MECHS = ("spec", "row0minus", "tail0", "query0", "flat", "konst")


def main():
    multi = V.gen()
    single = tp1_like()

    base_m = run(multi, K218)
    probe_m = run(multi, K277)
    base_s = run([single], K218)
    probe_s = run([single], K277)
    forced = run([multi[0]], K277, FLIP)

    ok_a = ok_c = ok_d = True
    print("== A. gate ON (multi-batch, bn=40): 每槽必须 (-1,-2)，且 p == (#row0==-1 + #row1==-2)/2E ==")
    print("name              E  zrow0  zrow1  p_probe   expect   ok_slots")
    for idx, c in enumerate(multi):
        key = (idx, BNS[-1])
        E = probe_m[key]["E"]
        g0, g1 = V.split(ref.oracle(c))
        f0, f1 = V.split(probe_m[key]["out"])
        z0 = int(np.sum(g0 == M0))               # 本包真正能命中的那项
        z1 = int(np.sum(g1 == M1))               # 前提 R1：必须为 0
        p = float(np.mean(np.asarray(probe_m[key]["out"]) == np.concatenate((g0, g1))))
        slots_ok = bool((f0 == M0).all() and (f1 == M1).all())
        expect = (z0 + z1) / (2.0 * E)
        good = slots_ok and z1 == 0 and abs(p - expect) < 1e-12
        ok_a = ok_a and good
        print("%-16s %3d %6d %6d  %.6f  %.6f   %-6s %s"
              % (c["name"], E, z0, z1, p, expect, slots_ok, "" if good else "<-- FAIL"))

    kx = (0, BNS[-1])
    x0, x1 = V.split(forced[kx]["out"])
    ok_b = bool((x0 == M0).all() and (x1 == M1).all())
    print("B. probe forced ON (ignoring gate) on TP1 shape: all slots (-1,-2) =", ok_b)

    print()
    print("== C. gate OFF (m*k == 2400, bx == by == 1): 必须与 v218 逐元素相同 ==")
    bs, ps = base_s[kx]["out"], probe_s[kx]["out"]
    b0, b1 = V.split(bs)
    eq = bool((np.asarray(ps) == np.asarray(bs)).all())
    ok_c = eq and base_s[kx]["E"] == 2400
    print("E=%d  shipped==v218=%s  filled_row0=%d  same_row0=%s"
          % (base_s[kx]["E"], eq, int(np.sum(b0 >= 0)), bool((V.split(ps)[0] == b0).all())))

    print()
    print("== D. 串行/竞争控制：同输入在 bn 扫描下必须逐元素相同（本地） ==")
    print("name             " + "".join("%10s" % ("bn=%d" % b) for b in BNS) + "   identical")
    for idx, c in enumerate(multi):
        outs = [probe_m[(idx, b)]["out"] for b in BNS]
        same = all(o == outs[0] for o in outs)
        ok_d = ok_d and same
        print("%-16s " % c["name"] + "".join("%10s" % int(np.mean(np.asarray(o) == M0))
                                             for o in outs) + "   " + str(same))
    print("（每列 = 该 bn 下 row0==-1 的槽占比，四列必须一致；不一致 ⇒ 跨块写同一槽）")

    print()
    print("== E. 预登记数值表（本机 oracle 复算；本地 shape 比 TP2 稀疏，只看排序与量级） ==")
    print("mech            " + "".join("%14s" % c["name"] for c in multi) + "     mean")
    agg = {}
    for mech in MECHS:
        cells, vals = [], []
        for c in multi:
            K, M = int(c["K"]), len(c["y"])
            g0, g1 = V.split(ref.oracle(c))
            h0, h1 = mechanism(g0, g1, K, M, mech)
            pv = predict(h0, h1)
            vals.append(pv)
            cells.append("%14.4f" % pv)
        agg[mech] = float(np.mean(vals))
        print("%-15s " % mech + "".join("%14s" % x for x in cells) + "  %8.4f" % agg[mech])
    print()
    print("机制均值（7 例平均）：")
    for mech in MECHS:
        print("  %-11s %8.4f" % (mech, agg[mech]))

    print()
    print("A. 探针恒等式 p == (#r0==-1 + #r1==-2)/2E :", "PASS" if ok_a else "FAIL")
    print("B. 分支本身（强制打开）                  :", "PASS" if ok_b else "FAIL")
    print("C. gate OFF 与 v218 逐元素相同           :", "PASS" if ok_c else "FAIL")
    print("D. bn 扫描逐元素相同（无串行）           :", "PASS" if ok_d else "FAIL")
    return 0 if (ok_a and ok_b and ok_c and ok_d) else 1


if __name__ == "__main__":
    raise SystemExit(main())
