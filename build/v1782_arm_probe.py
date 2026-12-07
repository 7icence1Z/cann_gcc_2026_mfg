# -*- coding: utf-8 -*-
"""[v1782] c6 臂活性 / 每核归属 插桩读数（本地 hostsim，只证语义与"跑没跑"，不是性能证据）。

用法（自包含：脚本自己生成临时副本并打两处补丁，不改本包真身）：
    python -X utf8 -B build\\v1782_edge_gate.py            # 边界形状逐字节对拍
    python -X utf8 -B build\\v1782_arm_probe.py            # 活性 + 每核归属
    python -X utf8 -B build\\v1782_arm_probe.py --force-guard   # 再跑一遍守卫写路径

插桩副本 = `ops/radius/v1782-ub-finegrid/op_kernel/radius.cpp` + 两处补丁：
  ① 臂末尾插一条 `fprintf(stderr, "C6FG ...")`（每核每进一次打一行）；
  ② `--force-guard` 时把 `full` 硬置 false（强制逐槽 `RadiusPut` 写守卫）。
输出：每用例的进臂核数、Σ(qs1-qs0) 与 m 的比对、`full` 计数、STAT/ST2 计数器
（`vec=0` 就是"一次向量发射都没有"的直接证据）。
"""
import io
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, "build")
import v1720_sparse_gate as sg

ab = sg.ab
PKG = "v1782-ub-finegrid"
REAL = os.path.join(sg.ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")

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
    '    fprintf(stderr, "C6FG qs0=%lld qs1=%lld n=%lld k=%lld m=%lld full=%d\\n",\n'
    "            (long long)qs0, (long long)qs1, (long long)n, (long long)kk, (long long)a.m, (int)full);\n"
    "    return true;\n}",
)
FULL_ANCHOR = ("    const bool full = (a0 <= qs0 * kk) && (b0 >= qs1 * kk) && "
               "(a1 <= qs0 * kk) && (b1 >= qs1 * kk);")


def make_c6_case(n, m, k, r, side, ign=0, seed=1740):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0.0, side, size=(n, 2)).astype(np.float32)
    y = rng.uniform(0.0, side, size=(m, 2)).astype(np.float32)
    if ign:
        y[:min(m, n):4] = x[:min(m, n):4]
    return ab.REF._mk_case(x, y, float(r), int(k), [0, n], [0, m], ignore_same=bool(ign), dtype="f32")


CASES = [
    ("c6-n5120-m43264-k16-sparse", make_c6_case(5120, 43264, 16, 1.5, 50.0, 0, 17401)),
    ("c6-n5120-m43264-k16-dense",  make_c6_case(5120, 43264, 16, 3.5, 50.0, 0, 17402)),
    ("c6-n6000-m43264-k16-ign",    make_c6_case(6000, 43264, 16, 2.5, 50.0, 1, 17403)),
]


def build_probe(workdir, force_guard):
    src = io.open(REAL, encoding="utf-8").read()
    assert src.count(TRACE_ANCHOR) == 1, "活性插桩锚点变了"
    src = src.replace(TRACE_ANCHOR, TRACE_PATCHED, 1)
    if force_guard:
        assert src.count(FULL_ANCHOR) == 1, "full 锚点变了"
        src = src.replace(FULL_ANCHOR, "    const bool full = false;   // [PROBE] 强制守卫写路径", 1)
    d = os.path.join(workdir, "pkg")
    os.makedirs(os.path.join(d, "op_kernel"), exist_ok=True)
    io.open(os.path.join(d, "op_kernel", "radius.cpp"), "w", encoding="utf-8", newline="\n").write(src)
    return d


def main():
    force = "--force-guard" in sys.argv
    bn = 40
    tag = "guard" if force else "direct"
    with tempfile.TemporaryDirectory(prefix="v1782probe_") as td:
        ab.CASE = os.path.join(td, "_case.txt")
        pkgdir = build_probe(td, force)
        ex, _ = sg.compose(pkgdir, True, "pkgB", td, probe=False)
        bad = 0
        print("[%s] bn=%d  包=%s" % (tag, bn, PKG))
        for name, c in CASES:
            out = os.path.join(td, name + ".bin")
            rc, err = ab.run(ex, c, out, bn)
            err = err or ""
            calls = [ln.strip() for ln in err.splitlines() if "C6FG" in ln]
            stat = [ln.strip() for ln in err.splitlines() if ln.startswith("STAT") or ln.startswith("ST2")]
            nq = 0
            fulls = 0
            m = 0
            for ln in calls:
                kv = dict(tok.split("=", 1) for tok in ln.split()[1:])
                nq += int(kv["qs1"]) - int(kv["qs0"])
                fulls += int(kv["full"])
                m = int(kv["m"])
            ok = (len(calls) == bn) and (nq == m) and (m > 0)
            if not ok:
                bad += 1
            print("%-30s calls=%d/%d  sum_nq=%d (m=%d)  full=%d  %s"
                  % (name, len(calls), bn, nq, m, fulls, "OK" if ok else "MISMATCH"))
            for ln in stat:
                print("    " + ln)
            # 顺带做一次"本包 vs v940 参考"的逐字节对拍（同一套 drv/守卫）
            exr, _ = sg.compose("v940-c2vec", True, "refB", td, probe=False)
            o2 = os.path.join(td, name + "_ref.bin")
            ab.run(exr, c, o2, bn)
            same = open(out, "rb").read() == open(o2, "rb").read()
            print("    vs v940-c2vec 逐字节: %s" % ("SAME" if same else "DIFF"))
            if not same:
                bad += 1
        print("\nRESULT: %s" % ("PASS" if bad == 0 else "FAIL"))
        return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
