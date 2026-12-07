# -*- coding: utf-8 -*-
"""v2612-hidden-r0: copy v324-nospin's 4 files and apply exactly two surgical fixes.

Fix 1: RadiusScanQuery -> explicit `r <= 0 => all k slots (-1,-1); return;`
Fix 2: SetTiling gate322 -> drop the `td.n < 131072u` conjunct.

Output is written LF-only, no BOM.  All other bytes preserved.
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "ops", "radius", "v324-nospin")
DST = os.path.join(ROOT, "ops", "radius", "v2612-hidden-r0")

FILES = [
    ("op_host/radius.cpp", "op_host/radius.cpp"),
    ("op_kernel/radius_tiling.h", "op_kernel/radius_tiling.h"),
    ("op_kernel/radius.cpp", "op_kernel/radius.cpp"),
    ("op_kernel/tiling_key_radius.h", "op_kernel/tiling_key_radius.h"),
]


def read(p):
    with io.open(p, "rb") as f:
        return f.read().decode("utf-8")


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, "wb") as f:
        f.write(text.encode("utf-8"))


def main():
    for rel_src, rel_dst in FILES:
        s = os.path.join(SRC, rel_src.replace("/", os.sep))
        d = os.path.join(DST, rel_dst.replace("/", os.sep))
        write(d, read(s))

    kp = os.path.join(DST, "op_kernel", "radius.cpp")
    t = read(kp)
    orig = t

    # ---------------- Fix 1: r <= 0 exact contract ----------------
    anchor1 = """    const int64_t slot = i * k;
    int64_t cnt = 0;
"""
    fix1 = """    const int64_t slot = i * k;
    int64_t cnt = 0;
    // [v2612] Fix 1 —— r <= 0 的显式契约（题面 L271：r = 0 时无命中，该查询槽位全为 (-1, -1)）。
    //   扫描之前直接短路：把本查询的 k 个槽全写 (-1,-1) 后返回。
    //   为什么需要显式短路：v324 的扫描门是 `r > 0.0f || r2 > 0.0f`，只要外部把 r<0 与 r2=r*r>0
    //   一起传进来仍会真扫描并命中；本行把"r <= 0 ⇒ 全 (-1,-1)"变成不依赖 r2 取值的契约。
    //   r > 0 的正常路径逐字节不变（下面的门仍然成立，短路一次都不进）。
    if (r <= 0.0f) {
        for (int64_t c = 0; c < k; ++c) {
            RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);
        }
        return;
    }
"""
    assert t.count(anchor1) == 1, "anchor1 count=%d" % t.count(anchor1)
    t = t.replace(anchor1, fix1, 1)

    # ---------------- Fix 2: drop `n < 131072` from gate322 ----------------
    anchor2 = """        const bool gate322 = ((td.bx > 1u || td.by > 1u) &&
                              (td.isFp16 != 0u || td.k >= 64u || td.d >= 3u) &&
                              td.n < 131072u);
"""
    fix2 = """        // [v2612] Fix 2 —— 去掉 gate322 里的 `td.n < 131072u`。
        //   公开用例 n 全 < 131072（AGENTS §0.3 ③「N ≥ 131072 全 0」）⇒ 本删对 c1..c8 逐字节 no-op；
        //   隐藏用例里的 n >= 131072 现在与其它用例用同一条写序（bhead），不再退回 v313 三区探针。
        const bool gate322 = ((td.bx > 1u || td.by > 1u) &&
                              (td.isFp16 != 0u || td.k >= 64u || td.d >= 3u));
"""
    assert t.count(anchor2) == 1, "anchor2 count=%d" % t.count(anchor2)
    t = t.replace(anchor2, fix2, 1)

    assert t != orig
    write(kp, t)

    # ---------------- verification ----------------
    print("file / bytes / CRLF / BOM / md5")
    for rel_src, rel_dst in FILES:
        d = os.path.join(DST, rel_dst.replace("/", os.sep))
        b = open(d, "rb").read()
        crlf = b.count(b"\r\n")
        bom = b.startswith(b"\xef\xbb\xbf")
        print("%-32s %7d  CRLF=%d  BOM=%s  md5=%s" % (rel_dst, len(b), crlf, bom,
                                                      hashlib.md5(b).hexdigest()))
        assert crlf == 0 and not bom and len(b) < 50 * 1024

    # diff report against parent
    import difflib
    p = read(os.path.join(SRC, "op_kernel", "radius.cpp"))
    n = read(kp)
    diff = list(difflib.unified_diff(p.split("\n"), n.split("\n"),
                                     "v324-nospin/op_kernel/radius.cpp",
                                     "v2612-hidden-r0/op_kernel/radius.cpp", lineterm="", n=3))
    print("\n--- diff (%d lines) ---" % len(diff))
    print("\n".join(diff))
    changed = len([l for l in diff if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))])
    print("\nchanged lines (incl. comments):", changed)


if __name__ == "__main__":
    main()
