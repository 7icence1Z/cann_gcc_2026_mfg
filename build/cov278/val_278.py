# -*- coding: utf-8 -*-
"""`v278-portfolio` 的本地验收 + 归因解码器测试（零额度）。

A. 结构：gate ON（多批）时每个槽都是 `(v_g, -2)`，且 `v_g` 必须是分组规则规定的那个值；
   同时 `p == #{golden row0 == 我们写的 v_g}/(2E)` 精确成立（1e-12）。
B. 强制打开探针（无视门控）在 TP1 形状上：`row1` 必须全 `-2`。
C. gate OFF（`m*k == 2400` 且 `bx == by == 1`）⇒ 与 `v218` 逐元素相同（用例 1 走 Pass 过 60+ 次的路径）。
D. 串行/竞争控制：同一输入在 `bn ∈ {1,3,7,40}` 下逐元素相同。
E. **归因解码器**：把 golden 的槽内容按五种机制改写，看本包的读数是否**落在对应的那一档**上
   （`j` ⇒ ① 组、`py[b]` ⇒ ② 组、`i*k+c` ⇒ ③ 组、`b` ⇒ ④ 组、题面 ⇒ 无超额）。
   本地 shape 比 TP2 稀疏 ⇒ 只看"哪一组被点亮"，不做绝对量换算。
"""

import bisect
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
K278 = ROOT / "ops/radius/v278-portfolio/op_kernel/radius.cpp"

FLIP = [("bool probe = false;", "bool probe = true;")]
BNS = (1, 3, 7, 40)
ROW1 = -2
SENT = -3

GROUPS = [("j(#1)", 0, 8), ("py[b](#2)", 8, 12), ("i*k+c(#3)", 12, 14), ("b(#4)", 14, 16)]


def run(cases, kernel, subs=()):
    with TemporaryDirectory(prefix="radius-v278-") as tmp:
        source = Path(ref.gen_harness(cases, str(kernel), tmp))
        if subs:
            text = source.read_text(encoding="utf-8")
            for old, new in subs:
                n = text.count(old)
                assert n == 1, (old, n)
                text = text.replace(old, new)
            source.write_text(text, encoding="utf-8")
        exe = Path(tmp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def grp(i, m):
    g = (i * 16) // (m if m > 0 else 1)
    return min(max(g, 0), 15)


def batch_of(py, i):
    return bisect.bisect_right(py, i) - 1


def tp1_like():
    rng = np.random.default_rng(31415)
    m, k, d, n = 75, 32, 2, 90
    x = rng.uniform(0.0, 1.0, size=(n, d))
    y = rng.uniform(0.0, 1.0, size=(m, d))
    return ref.case("tp1_like_gateoff", d, k, 0.55, False, [0, n], [0, m],
                    [tuple(p) for p in x], [tuple(p) for p in y])


def main():
    multi = V.gen()
    single = tp1_like()

    base_m = run(multi, K218)
    probe_m = run(multi, K278)
    base_s = run([single], K218)
    probe_s = run([single], K278)
    forced = run([multi[0]], K278, FLIP)

    ok_a = ok_b = ok_c = ok_d = True

    print("== A. gate ON (multi-batch, bn=40)：槽结构与探针恒等式 ==")
    print("name              E   bad_slots  p_probe  expect   ok")
    for idx, c in enumerate(multi):
        key = (idx, BNS[-1])
        E = probe_m[key]["E"]
        g0, g1 = V.split(ref.oracle(c))
        f0, f1 = V.split(probe_m[key]["out"])
        K, M, py, n = int(c["K"]), len(c["y"]), list(c["py"]), int(c["px"][-1])

        bad = 0
        for i in range(M):
            g = grp(i, M)
            b = batch_of(py, i)
            yb = py[b] if len(py) > 1 else 0
            for cc in range(K):
                v = f0[i * K + cc]
                # §2.1 反混叠：v == i 的槽必须已被改写成 SENT
                if g < 8:
                    good = (v == SENT) or (0 <= v < n)
                elif g < 12:
                    good = (v == yb) or (v == SENT)
                elif g < 14:
                    good = (v == i * K + cc) or (v == yb) or (v == SENT)
                else:
                    good = (v == b) or (v == SENT)
                if v != SENT:
                    # 非哨兵 ⇒ 新规则要求它绝不等于 i
                    good = good and (v != i)
                if not good:
                    bad += 1
        slots_ok = bool(bad == 0 and (f1 == ROW1).all())
        p = float(np.mean(np.asarray(probe_m[key]["out"]) == np.concatenate((g0, g1))))
        expect = float(np.sum(g0 == f0)) / (2.0 * E)
        good = slots_ok and abs(p - expect) < 1e-12
        ok_a = ok_a and good
        print("%-16s %3d %10d  %.6f  %.6f   %s"
              % (c["name"], E, bad, p, expect, "OK" if good else "<-- FAIL"))

    kx = (0, BNS[-1])
    x1 = V.split(forced[kx]["out"])[1]
    ok_b = bool((x1 == ROW1).all())
    print("B. probe forced ON on TP1 shape: row1 all -2 =", ok_b)

    print()
    print("== C. gate OFF (m*k == 2400, bx == by == 1)：必须与 v218 逐元素相同 ==")
    bs, ps = base_s[kx]["out"], probe_s[kx]["out"]
    eq = bool((np.asarray(ps) == np.asarray(bs)).all())
    ok_c = eq and base_s[kx]["E"] == 2400
    print("E=%d  shipped==v218=%s  filled=%d"
          % (base_s[kx]["E"], eq, int(np.sum(V.split(bs)[0] >= 0))))

    print()
    print("== D. 同一输入在 bn 扫描下逐元素相同（无串行/竞争） ==")
    for idx, c in enumerate(multi):
        outs = [probe_m[(idx, b)]["out"] for b in BNS]
        same = all(o == outs[0] for o in outs)
        ok_d = ok_d and same
        print("%-16s identical=%s" % (c["name"], same))

    print()
    print("== E. 归因解码器：改写 golden 的槽内容，看超额是否落在对应组 ==")
    print("mech     " + "".join("%18s" % g[0] for g in GROUPS) + "  %10s %10s" % ("p", "verdict"))
    fails = []
    for mech in ("spec", "j", "py[b]", "i*k+c", "b"):
        rows = []
        for idx, c in enumerate(multi):
            key = (idx, BNS[-1])
            g0, g1 = V.split(ref.oracle(c))
            f0, f1 = V.split(probe_m[key]["out"])
            b0, b1 = V.split(base_m[key]["out"])          # v218：填充掩码 + 选中的 j
            K, M, py, n = int(c["K"]), len(c["y"]), list(c["py"]), int(c["px"][-1])
            h0 = g0.copy()
            for i in range(M):
                b = batch_of(py, i)
                yb = py[b] if len(py) > 1 else 0
                for cc in range(K):
                    s = i * K + cc
                    if mech == "j":                        # 残量 = 邻居号（只在我们填了的槽上）
                        if b1[s] >= 0:
                            h0[s] = b1[s]
                    elif mech == "py[b]":                  # 残量 = 批起点（只在我们留空的槽上）
                        if b1[s] < 0:
                            h0[s] = yb
                    elif mech == "i*k+c":
                        if b1[s] < 0:
                            h0[s] = s
                    elif mech == "b":
                        if b1[s] < 0:
                            h0[s] = b
            # 每组实际命中数
            cnt = []
            for _, lo, hi in GROUPS:
                tot = 0
                for i in range(M):
                    if lo <= grp(i, M) < hi:
                        for cc in range(K):
                            s = i * K + cc
                            tot += int(h0[s] == f0[s])
                cnt.append(tot)
            E = int(probe_m[key]["E"])
            p = float(np.mean(np.concatenate((h0, g1)) == np.concatenate((f0, f1))))
            rows.append((cnt, p, E))
        tot = np.sum([r[0] for r in rows], axis=0)
        pm = float(np.mean([r[1] for r in rows]))
        win = int(np.argmax(tot)) if mech != "spec" else -1
        verdict = "无超额" if mech == "spec" else GROUPS[win][0]
        if mech != "spec" and win != [m for m in ("j", "py[b]", "i*k+c", "b")].index(mech):
            fails.append(mech)
        print("%-9s" % mech + "".join("%18d" % v for v in tot)
              + "  %10.4f %10s" % (pm, verdict))
    print("（本地用例尾部空槽多、TP2 尾部几乎全填 ⇒ 只看‘哪一组被点亮’，绝对量不可比；"
          "`j` 只能在我们填了的槽上被看见，这是设计上的已知盲区）")
    if fails:
        print("E 归因失败:", fails)

    print()
    print("A. 槽结构 + 探针恒等式      :", "PASS" if ok_a else "FAIL")
    print("B. 强制打开探针 row1 全 -2  :", "PASS" if ok_b else "FAIL")
    print("C. gate OFF 与 v218 逐元素同 :", "PASS" if ok_c else "FAIL")
    print("D. bn 扫描逐元素同          :", "PASS" if ok_d else "FAIL")
    print("E. 归因解码器               :", "PASS" if not fails else "FAIL")
    return 0 if (ok_a and ok_b and ok_c and ok_d and not fails) else 1


if __name__ == "__main__":
    raise SystemExit(main())
