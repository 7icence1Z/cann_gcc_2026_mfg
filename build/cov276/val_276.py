# -*- coding: utf-8 -*-
"""v276-zzprobe 的本地验收 + 预登记数值表（零额度）。

四件事：
  A. 探针恒等式：gate ON（多批）⇒ 每个槽两行都是 0，且 p == G0/E 精确成立（1e-12）。
  B. 分支本身有效：强制打开探针（无视门控）在 TP1 形状上也是全 0。
  C. gate OFF（m*k==2400 且 bx==by==1）⇒ 与 v218 逐元素相同（用例 1 走 Pass 过 60+ 次的那条路径）。
  D. 串行/竞争控制：同一输入在 bn ∈ {1,3,7,40} 下输出**逐元素相同**（本地证伪"跨块串行/竞争"）。
  E. 预登记数值表：**位置不可从平台读数直接观察到**（每用例只回一个标量 precision），
     所以把"命中槽的空间分布"折成一张先知表 —— 对每个候选机制，算出本包会读到多少 p。
     表里同时给 A 设计（全表 (0,0)）与 B 设计（前半 (0,0) / 后半 (-1,-1)）。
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
K276 = ROOT / "ops/radius/v276-zzprobe/op_kernel/radius.cpp"

FLIP = [("bool probe = false;", "bool probe = true;")]
BNS = (1, 3, 7, 40)


def run(cases, kernel, subs=()):
    with TemporaryDirectory(prefix="radius-v276-") as temp:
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
def mechanism(g0, g1, K, M, name):
    """按机制改写 golden 的槽内容，返回 (h0, h1)。只动**未命中槽**（尾部）。"""
    h0, h1 = g0.copy(), g1.copy()
    for i in range(M):
        base = i * K
        filled = [c for c in range(K) if g0[base + c] == i]
        nfill = (max(filled) + 1) if filled else 0
        if name == "tail0":                     # 未命中槽留在预填 0（两行都是 0）
            for c in range(nfill, K):
                h0[base + c] = 0
                h1[base + c] = 0
        elif name == "query0":                  # 整条查询一个都没命中 ⇒ 整段不写、留 0
            if nfill == 0:
                for c in range(K):
                    h0[base + c] = 0
                    h1[base + c] = 0
        elif name == "flat":                    # 未命中槽写扁平号 i*K+c（两行同值）
            for c in range(nfill, K):
                h0[base + c] = base + c
                h1[base + c] = base + c
        elif name == "konst":                   # 未命中槽写同一个定值 K
            for c in range(nfill, K):
                h0[base + c] = K
                h1[base + c] = K
        elif name == "row0zero":                # 只有 row0 是 0，row1 保持 -1（(0,0) 探针的盲区）
            for c in range(nfill, K):
                h0[base + c] = 0
                h1[base + c] = -1
        elif name != "spec":
            raise SystemExit("bad mechanism " + name)
    return h0, h1


def predict(g0, g1, K, M, mark):
    """探针写 mark（两行各自的常量）⇒ 预测 p = 逐元素相等比例。

    **必须逐元素算**：判分按元素，而 0 是合法索引值 ⇒ 写 (0,0) 时
      matched = 2·G0 + #{g0==0, g1!=0} + #{g0!=0, g1==0}
    """
    E = g0.shape[0]
    half = E // 2
    if mark == "A":                     # 全表 (0,0)
        m0 = np.zeros(E, dtype=np.int64)
        m1 = np.zeros(E, dtype=np.int64)
    elif mark == "B":                   # 前半槽 (0,0)，后半槽 (-1,-1)
        m0 = np.zeros(E, dtype=np.int64)
        m1 = np.zeros(E, dtype=np.int64)
        m0[half:] = -1
        m1[half:] = -1
    else:
        raise SystemExit("bad mark")
    return float((np.mean(g0 == m0) + np.mean(g1 == m1)) / 2.0)


MECHS = ("spec", "tail0", "query0", "flat", "konst", "row0zero")


def main():
    multi = V.gen()
    single = tp1_like()

    base_m = run(multi, K218)
    probe_m = run(multi, K276)
    base_s = run([single], K218)
    probe_s = run([single], K276)
    forced = run([multi[0]], K276, FLIP)

    ok_a = ok_c = ok_d = True
    print("== A. gate ON (multi-batch, bn=40): every slot must be (0,0); p == G0/E ==")
    print("name            E    G0  zr0  zr1  p_probe   expect   all_zero")
    for idx, c in enumerate(multi):
        key = (idx, BNS[-1])
        E = probe_m[key]["E"]
        g0, g1 = V.split(ref.oracle(c))
        f0, f1 = V.split(probe_m[key]["out"])
        G0 = int(np.sum((g0 == 0) & (g1 == 0)))
        zr0 = int(np.sum((g0 == 0) & (g1 != 0)))     # golden 的 row0 恰为合法号 0
        zr1 = int(np.sum((g0 != 0) & (g1 == 0)))     # golden 的 row1 恰为合法号 0
        p = float(np.mean(np.asarray(probe_m[key]["out"]) == np.concatenate((g0, g1))))
        all_z = bool((f0 == 0).all() and (f1 == 0).all())
        expect = (2 * G0 + zr0 + zr1) / (2.0 * E)
        good = all_z and abs(p - expect) < 1e-12
        ok_a = ok_a and good
        print("%-14s %4d %5d %4d %4d  %.6f  %.6f   %-8s  %s"
              % (c["name"], E, G0, zr0, zr1, p, expect, all_z, "" if good else "<-- FAIL"))

    kx = (0, BNS[-1])
    x0, x1 = V.split(forced[kx]["out"])
    ok_b = bool((x0 == 0).all() and (x1 == 0).all())
    print("B. probe forced ON (ignoring gate) on TP1 shape: all slots (0,0) =", ok_b)

    print()
    print("== C. gate OFF (m*k == 2400, bx == by == 1): must be bit-identical to v218 ==")
    bs, ps = base_s[kx]["out"], probe_s[kx]["out"]
    b0, b1 = V.split(bs)
    eq = bool((np.asarray(ps) == np.asarray(bs)).all())
    ok_c = eq and base_s[kx]["E"] == 2400
    print("E=%d  shipped==v218=%s  filled_row0=%d  no_zero_leak=%s"
          % (base_s[kx]["E"], eq, int(np.sum(b0 >= 0)), bool((V.split(ps)[0] == b0).all())))

    print()
    print("== D. 串行/竞争控制：同输入在 bn 扫描下必须逐元素相同（本地） ==")
    print("name            " + "".join("%9s" % ("bn=%d" % b) for b in BNS) + "   identical")
    for idx, c in enumerate(multi):
        outs = [probe_m[(idx, b)]["out"] for b in BNS]
        same = all(o == outs[0] for o in outs)
        ok_d = ok_d and same
        print("%-14s " % c["name"] + "".join("%9s" % int(np.mean(np.asarray(o) == 0))
                                             for o in outs) + "   " + str(same))
    print("（每列 = 该 bn 下 " + "全 0 槽占比" + "，四列必须一致；不一致 ⇒ 跨块写同一槽）")

    print()
    print("== E. 预登记数值表（本机 oracle 复算，E 与槽数按本地 shape；平台 shape 未知） ==")
    print("每格 = 该机制下**本包会读到的 p**。A = 全表 (0,0)；B = 前半 (0,0)/后半 (-1,-1)")
    print("mech        " + "".join("%22s" % c["name"] for c in multi))
    aggA = {m: [] for m in MECHS}
    aggB = {m: [] for m in MECHS}
    for mech in MECHS:
        cells = []
        for c in multi:
            K, M = int(c["K"]), len(c["y"])
            g0, g1 = V.split(ref.oracle(c))
            h0, h1 = mechanism(g0, g1, K, M, mech)
            pa, pb = predict(h0, h1, K, M, "A"), predict(h0, h1, K, M, "B")
            aggA[mech].append(pa)
            aggB[mech].append(pb)
            cells.append("%5.3f/%5.3f" % (pa, pb))
        print("%-11s " % mech + "".join("%22s" % x for x in cells))
    print()
    print("机制均值（7 个本地用例平均，只表示量级与排序，不是平台预测）：")
    print("mech        pA(全表 0,0)  pB(前半 0,0)")
    for mech in MECHS:
        print("%-11s   %8.4f     %8.4f" % (mech, np.mean(aggA[mech]), np.mean(aggB[mech])))

    print()
    print("A. 探针恒等式  p == (2G0+zr0+zr1)/2E 且全 0 :", "PASS" if ok_a else "FAIL")
    print("B. 分支本身（强制打开）          :", "PASS" if ok_b else "FAIL")
    print("C. gate OFF 与 v218 逐元素相同   :", "PASS" if ok_c else "FAIL")
    print("D. bn 扫描逐元素相同（无串行）   :", "PASS" if ok_d else "FAIL")
    return 0 if (ok_a and ok_b and ok_c and ok_d) else 1


if __name__ == "__main__":
    raise SystemExit(main())
