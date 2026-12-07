# -*- coding: utf-8 -*-
"""[v1783] c6 臂活性 / 每核归属 / **平均候选点数降幅** 插桩读数（本地 hostsim）。

沿用 `build/v1782_arm_probe.py` 的风格与判据（`bn=40` = 判题拓扑），只加两项读数：
  ① `cand` = 内层候选循环（`for (int32_t p = ...; p < e; ++p)`）的**实际迭代次数**，
     ⇒ 每查询候选点数 = `Σcand / Σnq`；
  ② 同一套插桩同时打在 **`v1782-ub-finegrid`（16×16 = 256 格）** 与
     **`v1783-ub-finegrid32`（32×32 = 1024 格）** 上 ⇒ 直接量出"候选数 ÷4"这个卖点，
     而不是靠几何推演。

判据（分两层，**分别报**，不许混着说）：
  * **A 结构性（必须过）**：每用例 `calls == 40`（40/40 核进臂）且 `Σ(qs1-qs0) == m`（没有漏核/重复计），
    且 `v1783` 输出与 `v940-c2vec` 逐字节相同；
  * **B 方向性（必须过）**：`v1783` 的每查询候选点数确实下降（合计 < 0.90x）；
  * **C "候选数 ÷4" 前提（本包实测不成立，只登记不自欺）**：合计 ratio <= 0.25。
    几何上候选数 ≈ `(2r + c)² · 点密度`（`c` = 细格边长）——**跟格面积不成反比**：
    半径覆盖的是**固定的物理面积** `≈ (2r)²`，格加密只削掉"边界多扫的那一圈"。
    本用例 `2r = 3.0`、`c` 从 `3.125 → 1.5625` ⇒ 理论 `(3+1.5625)²/(3+3.125)² = 0.555`。
    要真拿到 ÷4，`c` 必须 ≲ `2r/2`（即 G ≳ 64），那是另一炮。

用法：
    python -X utf8 -B build\\v1783_arm_probe.py              # 直接写路径
    python -X utf8 -B build\\v1783_arm_probe.py --force-guard # 强制逐槽 RadiusPut 写守卫
"""
import io
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, "build")
import v1720_sparse_gate as sg

ab = sg.ab
PKG_NEW = "v1783-ub-finegrid32"
PKG_OLD = "v1782-ub-finegrid"

# 臂末尾（两包逐字相同）：每核每进一次打一行
TRACE_ANCHOR = """                    } else {
                        RadiusPut(a.o0, a.o1, sbase + s, -1, -1, a0, b0, a1, b1);
                    }
                }
            }
        }
    }
    return true;
}"""
TRACE_PATCHED = TRACE_ANCHOR.replace(
    "    return true;\n}",
    '    fprintf(stderr, "C6FG qs0=%lld qs1=%lld n=%lld k=%lld m=%lld full=%d cand=%lld\\n",\n'
    "            (long long)qs0, (long long)qs1, (long long)n, (long long)kk, (long long)a.m,\n"
    "            (int)full, c6cand);\n"
    "    return true;\n}",
)
FULL_ANCHOR = ("    const bool full = (a0 <= qs0 * kk) && (b0 >= qs1 * kk) && "
               "(a1 <= qs0 * kk) && (b1 >= qs1 * kk);")
# 内层候选循环：v1782 = 栈数组，v1783 = UB LocalTensor；正则同时吃两种形态
INNER_PAT = "%s"

INNER_OLD = {"v1782-ub-finegrid": "for (int32_t p = cellOff[c]; p < e; ++p) {",
             "v1783-ub-finegrid32": "for (int32_t p = cellOff.GetValue((uint32_t)c); p < e; ++p) {"}


def make_c6_case(n, m, k, r, side, ign=0, seed=1740):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0.0, side, size=(n, 2)).astype(np.float32)
    y = rng.uniform(0.0, side, size=(m, 2)).astype(np.float32)
    if ign:
        y[:min(m, n):4] = x[:min(m, n):4]
    return ab.REF._mk_case(x, y, float(r), int(k), [0, n], [0, m],
                           ignore_same=bool(ign), dtype="f32")


CASES = [
    ("c6-n5120-m43264-k16-sparse", make_c6_case(5120, 43264, 16, 1.5, 50.0, 0, 17401)),
    ("c6-n5120-m43264-k16-dense",  make_c6_case(5120, 43264, 16, 3.5, 50.0, 0, 17402)),
    ("c6-n6000-m43264-k16-ign",    make_c6_case(6000, 43264, 16, 2.5, 50.0, 1, 17403)),
]


def build_probe(pkg, workdir, force_guard):
    real = os.path.join(sg.ROOT, "ops", "radius", pkg, "op_kernel", "radius.cpp")
    src = io.open(real, encoding="utf-8", newline="").read()
    assert src.count(TRACE_ANCHOR) == 1, "%s: 活性插桩锚点变了" % pkg
    src = src.replace(TRACE_ANCHOR, TRACE_PATCHED, 1)
    assert src.count(FULL_ANCHOR) == 1, "%s: full 锚点变了" % pkg
    src = src.replace(FULL_ANCHOR, "    long long c6cand = 0;   // [PROBE] 候选迭代计数\n" + FULL_ANCHOR, 1)
    inner = INNER_OLD[pkg]
    assert src.count(inner) == 1, "%s: 内层候选循环锚点变了" % pkg
    src = src.replace(inner, inner + " ++c6cand;", 1)
    if force_guard:
        anchor2 = "    const bool full = (a0 <= qs0 * kk) && (b0 >= qs1 * kk) && " \
                  "(a1 <= qs0 * kk) && (b1 >= qs1 * kk);"
        assert src.count(anchor2) == 1, "%s: force-guard 锚点变了" % pkg
        src = src.replace(anchor2, "    const bool full = false;   // [PROBE] 强制守卫写路径", 1)
    d = os.path.join(workdir, pkg)
    os.makedirs(os.path.join(d, "op_kernel"), exist_ok=True)
    io.open(os.path.join(d, "op_kernel", "radius.cpp"), "w",
            encoding="utf-8", newline="\n").write(src)
    return d


def run_pkg(pkg, workdir, cases, force_guard, want_ref):
    """跑一个包，返回 {case_name: dict(calls, nq, full, cand, m)}。"""
    pkgdir = build_probe(pkg, workdir, force_guard)
    ex, _ = sg.compose(pkgdir, True, "B", workdir, probe=False)
    exr = None
    if want_ref:
        exr, _ = sg.compose("v940-c2vec", True, "Ref", workdir, probe=False)
    out = {}
    for name, c in cases:
        o = os.path.join(workdir, "%s_%s.bin" % (pkg, name))
        rc, err = ab.run(ex, c, o, 40)
        err = err or ""
        calls = [ln.strip() for ln in err.splitlines() if "C6FG" in ln]
        stat = [ln.strip() for ln in err.splitlines() if ln.startswith("STAT")]
        nq = fulls = cand = m = 0
        for ln in calls:
            kv = dict(tok.split("=", 1) for tok in ln.split()[1:])
            nq += int(kv["qs1"]) - int(kv["qs0"])
            fulls += int(kv["full"])
            cand += int(kv["cand"])
            m = int(kv["m"])
        same = None
        if exr is not None:
            o2 = os.path.join(workdir, "%s_%s_ref.bin" % (pkg, name))
            ab.run(exr, c, o2, 40)
            same = io.open(o, "rb").read() == io.open(o2, "rb").read()
        out[name] = dict(calls=len(calls), nq=nq, m=m, full=fulls, cand=cand, same=same,
                         stat=(stat[-1] if stat else ""))
    return out


def main():
    force = "--force-guard" in sys.argv
    tag = "guard" if force else "direct"
    bad = 0
    print("== v1783_arm_probe · bn=40（判题拓扑）· 写路径=%s ==" % tag)
    with tempfile.TemporaryDirectory(prefix="v1783probe_") as td:
        ab.CASE = os.path.join(td, "_case.txt")
        old = run_pkg(PKG_OLD, os.path.join(td, "old"), CASES, force, False)
        new = run_pkg(PKG_NEW, os.path.join(td, "new"), CASES, force, True)
        print("%-30s %-22s %-22s %s" % ("case", PKG_OLD, PKG_NEW, "候选数降幅"))
        for name, _c in CASES:
            a, b = old[name], new[name]
            ok_a = (a["calls"] == 40) and (a["nq"] == a["m"]) and (a["m"] > 0)
            ok_b = (b["calls"] == 40) and (b["nq"] == b["m"]) and (b["m"] > 0)
            same = b["same"]
            cq_a = a["cand"] / float(a["nq"]) if a["nq"] else 0.0
            cq_b = b["cand"] / float(b["nq"]) if b["nq"] else 0.0
            ratio = (cq_b / cq_a) if cq_a else 0.0
            ok = ok_a and ok_b and same
            if not ok:
                bad += 1
            print("%-30s %-22s %-22s %.3fx  %s" % (
                name,
                "calls=%d/40 Σnq=%d/%d cand/q=%.2f" % (a["calls"], a["nq"], a["m"], cq_a),
                "calls=%d/40 Σnq=%d/%d cand/q=%.2f" % (b["calls"], b["nq"], b["m"], cq_b),
                ratio,
                "OK" if ok else "MISMATCH"))
        print("\n每用例 STAT（shim 标量计数器；get/set = UB 标量读/写次数）：")
        for name, _c in CASES:
            print("  %-30s old: %s" % (name, old[name]["stat"]))
            print("  %-30s new: %s" % ("", new[name]["stat"]))
        # 汇总
        ta = sum(old[n]["cand"] for n, _ in CASES) / float(sum(old[n]["nq"] for n, _ in CASES))
        tb = sum(new[n]["cand"] for n, _ in CASES) / float(sum(new[n]["nq"] for n, _ in CASES))
        ratio_all = tb / ta
        print("\n合计：%s 平均候选 %.2f 点/查询 → %s 平均候选 %.2f 点/查询（实测 %.3fx）"
              % (PKG_OLD, ta, PKG_NEW, tb, ratio_all))
        print("写路径 full 计数（40 核合计）：old=%s new=%s"
              % ([old[n]["full"] for n, _ in CASES], [new[n]["full"] for n, _ in CASES]))
        print("new vs v940-c2vec 逐字节：%s" % ([new[n]["same"] for n, _ in CASES],))
        crit_a = (bad == 0)
        crit_b = (ratio_all < 0.90)
        crit_c = (ratio_all <= 0.25)
        print("\nA 结构性（40/40 核 × Σnq==m × 与 v940 逐字节）：%s" % ("PASS" if crit_a else "FAIL"))
        print("B 方向性（候选数合计 < 0.90x）：%s  (%.3fx)" % ("PASS" if crit_b else "FAIL", ratio_all))
        print("C \"候选数 ÷4\" 前提（<= 0.25x）：%s  (%.3fx)  ⇒ 几何上限 ≈ 0.555，见脚本头注释/ NOTES §7"
              % ("MET" if crit_c else "**NOT MET**", ratio_all))
        okall = crit_a and crit_b
        print("\nRESULT: %s%s" % ("PASS" if okall else "FAIL",
                                  "" if crit_c else "（A+B 过；C 的 ÷4 前提不成立，已如实登记）"))
        return 0 if okall else 1


if __name__ == "__main__":
    raise SystemExit(main())
