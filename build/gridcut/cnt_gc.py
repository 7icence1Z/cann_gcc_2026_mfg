# -*- coding: utf-8 -*-
"""本地 shim 计数（不碰真机）：wA 形状下
   ① `RadiusPut2(...,-1,-1)`（空槽收尾）到底被调用多少次；
   ② `sk.burst` 是真是假；
   ③ 被这一刀删掉的**标量 UB store** 占全臂的几成。

用 `build/research/2dtile/shim2dt.h` + `drv.cpp`（真语义伪向量）拼 TU，
对 `ops/radius/v592-bdknob`（= bd592 真源）与 `build/_v549ab/probes/h1k.cpp` 各跑一遍。
夹具数据 = `gen_c3.py fx_wA 950 64 16384 2 1 1 0.04 fp16` 的同一条 `rng.random` 序列（seed 20261122）。

    python -B build/gridcut/cnt_gc.py
"""
import importlib.util
import io
import os
import pathlib
import subprocess
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
OUTD = HERE / "_cnt"
OUTD.mkdir(exist_ok=True)


def load(p, n):
    spec = importlib.util.spec_from_file_location(n, str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load(ROOT / "tools" / "radius_ref.py", "radius_ref")
SIM = load(ROOT / "tools" / "radius_hostsim.py", "radius_hostsim")
AB = load(ROOT / "build" / "research" / "2dtile" / "ab2dt.py", "ab2dt")

GXX = r"C:\mingw64\bin\g++.exe"
SHIM = ROOT / "build" / "research" / "2dtile" / "shim2dt.h"
DRV = ROOT / "build" / "research" / "2dtile" / "drv.cpp"
AB.CASE = str(OUTD / "_case_wA.txt")

BASE = ROOT / "ops" / "radius" / "v592-bdknob" / "op_kernel" / "radius.cpp"
KNIFE = ROOT / "build" / "_v549ab" / "probes" / "h1k.cpp"

M, K, N, D, R = 950, 64, 16384, 2, 0.04
SEED = 20261122


def compose(kernel, tag):
    shim = io.open(SHIM, encoding="utf-8").read()
    drv = io.open(DRV, encoding="utf-8").read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    core = SIM.extract_core(str(kernel))
    parts = [
        "// build/gridcut/cnt_gc.py  %s" % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim,
        "using namespace AscendC;",
        "#define RADIUS_HAVE_VEC 1",
        core, drv,
    ]
    tu = OUTD / ("_tu_%s.cpp" % tag)
    io.open(tu, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    exe = OUTD / ("_%s.exe" % tag)
    p = subprocess.run([GXX, "-O2", "-std=c++17", "-w", "-o", str(exe), str(tu)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print((p.stdout or "")[-3000:] + (p.stderr or "")[-3000:])
        raise SystemExit("编译失败: " + tag)
    return str(exe)


def wA_case():
    rng = np.random.default_rng(SEED)
    x = rng.random((N, D)).astype(np.float16)
    y = rng.random((M, D)).astype(np.float16)
    px = np.linspace(0, N, 2).round().astype(np.int64)
    py = np.linspace(0, M, 2).round().astype(np.int64)
    c = REF._mk_case(x, y, R, K, px, py, ignore_same=False, dtype="f16")
    return c


def count_empty(raw):
    t = raw.split()
    E = int(t[0])
    row0 = [int(v) for v in t[1:1 + E]]
    return E, sum(1 for v in row0 if v == -1)


def main():
    c = wA_case()
    # 参考侧空槽数（= 内核应当写 (-1,-1) 的槽数）
    g = np.asarray(REF.golden(c, "wrap-attrlocal-global-scan"), dtype=np.int64).reshape(-1)
    live = int(np.sum(g.reshape(-1, 2)[:, 0] >= 0))
    print("golden: E=%d live=%d empty=%d  (%.2f%% fill)" % (M * K, live, M * K - live, 100.0 * live / (M * K)))

    res = {}
    for tag, kp in (("base", BASE), ("h1k", KNIFE)):
        exe = compose(kp, tag)
        out = OUTD / ("_out_%s.txt" % tag)
        raw, err = AB.run(exe, c, str(out), 20, 0, 0, 0)
        if raw is None:
            print("RUN FAIL %s: %s" % (tag, err[:600]))
            return 1
        st = AB.parse_stat(err)
        E, empty = count_empty(raw)
        res[tag] = (raw, st, empty)
        print("%-5s empty_in_out=%5d  STAT  dc=%d get=%d set=%d vec=%d bar=%d gath=%d"
              % (tag, empty, st.get("dc", -1), st.get("get", -1), st.get("set", -1),
                 st.get("vec", -1), st.get("bar", -1), st.get("gath", -1)))

    same = res["base"][0] == res["h1k"][0]
    print("OUTBIN 逐字节相同(shim): %s" % same)
    sb, sk = res["base"][1], res["h1k"][1]
    print("Δ: set=%d vec=%+d dc=%+d" % (sk.get("set", 0) - sb.get("set", 0),
                                        sk.get("vec", 0) - sb.get("vec", 0),
                                        sk.get("dc", 0) - sb.get("dc", 0)))
    tot = sb.get("set", 0)
    print("空槽 store 占比: %d/%d = %.2f%%" % (2 * (M * K - live), tot,
                                              100.0 * 2 * (M * K - live) / max(tot, 1)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
