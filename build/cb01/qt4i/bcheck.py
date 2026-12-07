# -*- coding: utf-8 -*-
"""v1371-us4qtb · `B` 重标定的**语义**验证（跨 `bn` 恒等 + 机制直方图 + `Σnq == m`）。

为什么必须单独跑这一支：`AGENTS.md` §9 第 ②〇 条 —— 六道本地门禁**全部**用 `bn=1` 驱动，
而本发改的是 host 的 `blockDim`：`bn` 变了，每核查询数就变了。
⇒ 六门全绿只等于"旧路自比旧路"。这里显式把 `bn ∈ {1, 19, 20, 40}` 都跑一遍，读三件事：

  ① **跨 `bn` 恒等**：`B@19 == B@20 == B@1 == B@40`（同一份输入逐字节相同）
     ⇒ 证明 `blockDim` 只影响"谁算哪几条查询"，不改语义；
  ② **A==B**：父包 `v940-c2vec` vs 本包，在同一 `bn` 下逐字节相同（QT 本身不改变结果）；
  ③ **插桩**：`T′` 直方图在 `bn=19` 与 `bn=20` 相同、`Σnq == m`（单块族）仍然成立。

用法: python -X utf8 -B build/cb01/qt4i/bcheck.py
产出: build/cb01/qt4i/_out/bcheck.txt
"""
import importlib.util
import io
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PKG = "v1371-us4qtb"
PARENT = "v940-c2vec"

_argv = sys.argv[:]
sys.argv = ["bcheck"]                     # 让 cov.py 走默认、不解析本脚本的参数
spec = importlib.util.spec_from_file_location("covq", os.path.join(HERE, "cov.py"))
cov = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cov)
sys.argv = _argv
ab = cov.ab

KP = os.path.join(ROOT, "ops", "radius", PARENT, "op_kernel", "radius.cpp")
KB = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")
OUTD = cov.OUTD

# 族 → 要跑的 bn 集合
#   · 单批且 B 真会变的（c1/c7/c1b/c8b/d2k64）：1 / 19 / 20 / 40 四档
#   · 其余：19 / 20 两档（B 不动，只做恒等复核）
PLAN = [
    ("c1",    (1, 19, 20, 40)),
    ("c7",    (1, 19, 20, 40)),
    ("c1b",   (1, 19, 20)),
    ("c8b",   (19, 20)),
    ("d2k64", (1, 19, 20, 40)),
    ("c6b",   (19, 20)),
    ("c2",    (19, 20)),
    ("c8",    (19, 20)),
    ("z3",    (19, 20)),
    ("z5",    (19, 20)),
]
FAMMAP = {f[0]: f for f in cov.FAM}
PROBE_FAMS = ("c1", "c7")


def main():
    LOG = []

    def log(s=""):
        print(s)
        LOG.append(s)

    exA = cov.compose(KP, "bA")
    exB = cov.compose(KB, "bB")
    exP = cov.compose(KB, "bP", pre=cov.PROBE_PRE, post=cov.PROBE_POST)

    log("== v1371-us4qtb · host `B` 重标定的语义验证（A=%s / B=%s）==" % (PARENT, PKG))
    log("   B(host) 逐格：c1/c7 20→19；c2/c8 20 不动（seg）；ms 四格 40 不动。见 _out/bmodel.txt")
    log()

    all_ok = True
    for fam, bns in PLAN:
        _, n, m, D, k, dt, bx, by, _ = FAMMAP[fam]
        log("--- %-6s n=%d m=%d D=%d k=%d %s bx=%d by=%d  bn ∈ %s ---"
            % (fam, n, m, D, k, dt, bx, by, list(bns)))
        log("  %-5s %-4s %s | %s" % ("r", "ign", " ".join("A=B@%-2d" % b for b in bns),
                                    "跨 bn 恒等"))
        nbad = 0
        for ign in cov.IGNS:
            for r in cov.RS:
                if fam == "mb" and ign:
                    continue
                ht = (0.0 if r == 0.0 else (0.90 * n if r > 1.0 else 0.15 * n))
                L = cov.box_side(D, n, r, ht)
                name = "%s|r%s|i%d" % (fam, r, 1 if ign else 0)
                seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
                c = cov.make_case(name, n, m, D, k, dt, bx, by, r, ht, L, ign, seed)
                tag = zlib.crc32(name.encode("utf-8")) & 0xFFFFFF
                cells = []
                ref = None
                ident = True
                for bn in bns:
                    rA, _ = ab.run(exA, c, os.path.join(OUTD, "%d.%d.bA.txt" % (tag, bn)), bn)
                    rB, _ = ab.run(exB, c, os.path.join(OUTD, "%d.%d.bB.txt" % (tag, bn)), bn)
                    same_ab = ab.cmp_bytes(rA, rB)
                    if not same_ab:
                        nbad += 1
                    cells.append("OK  " if same_ab else "DIFF")
                    if ref is None:
                        ref = rB
                    elif not ab.cmp_bytes(ref, rB):
                        ident = False
                if not ident:
                    nbad += 1
                log("  %-5s %-4s %s | %s"
                    % (r, 1 if ign else 0, "  ".join(cells), "OK" if ident else "**DIFF**"))
        log("  ⇒ %s（%d 处不一致）" % ("PASS" if nbad == 0 else "FAIL", nbad))
        if nbad:
            all_ok = False
        log()

    log("== 插桩：T′ 直方图 / Σnq / 每核组数（bn=19 vs bn=20）==")
    log("   不变量（对 B 的两种取值都必须成立，且这才是「打包质量没变差」的判据）：")
    log("   ⓐ T′=1 组数 == 0（没有任何查询退回父包路径的单条形态）")
    log("   ⓑ grp == min(bn, m)（每个干活核恰好一组）")
    log("   ⓒ Σnq == m（每条查询恰好被覆盖一次）")
    log("   ⓓ 直方图满分（T′4 == grp）为「核数更少但每核更满」，是**同价**；"
        "直方图从 19 变到 20 正是 host 的 `B` 真的传到内核的证据。")
    for fam in PROBE_FAMS:
        _, n, m, D, k, dt, bx, by, _ = FAMMAP[fam]
        log("--- %s（m=%d）---" % (fam, m))
        for ign in cov.IGNS:
            for r in cov.RS:
                ht = (0.0 if r == 0.0 else (0.90 * n if r > 1.0 else 0.15 * n))
                L = cov.box_side(D, n, r, ht)
                name = "%s|r%s|i%d" % (fam, r, 1 if ign else 0)
                seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
                c = cov.make_case(name, n, m, D, k, dt, bx, by, r, ht, L, ign, seed)
                tag = zlib.crc32(name.encode("utf-8")) & 0xFFFFFF
                verdict = []
                for bn in (19, 20):
                    _, e = ab.run(exP, c, os.path.join(OUTD, "%d.%d.bP.txt" % (tag, bn)), bn)
                    d = cov.q4i_of(e)
                    if r == 0.0:
                        ok = (d.get("grp", 0) == 0)      # canScan=false ⇒ 一条都不扫
                        verdict.append("bn=%d: r=0 契约边，grp=0 %s" % (bn, "OK" if ok else "**FAIL**"))
                    else:
                        ok = (d["h1"] == 0) and (d["grp"] == min(bn, m)) and (d["nqsum"] == m) \
                             and (d["h2"] + d["h3"] + d["h4"] == d["grp"])
                        verdict.append("bn=%d: %s %s" % (bn, cov.qfmt(d), "OK" if ok else "**FAIL**"))
                    if not ok:
                        all_ok = False
                log("  r=%-5s ign=%d" % (r, 1 if ign else 0))
                for v in verdict:
                    log("      " + v)
    log()
    log("== 汇总：%s ==" % ("**全部通过**" if all_ok else "**有失败项**"))
    io.open(os.path.join(OUTD, "bcheck.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(LOG) + "\n")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
