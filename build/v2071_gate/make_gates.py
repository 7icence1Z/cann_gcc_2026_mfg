# -*- coding: utf-8 -*-
"""Generate the two 40-thread gates for `ops/radius/v2071-c6-c3-base/`.

Nothing frozen is modified: each frozen gate is read as **text**, retargeted by
asserted single-hit replacements, and written into this directory.

  build/v2066_c6csr_gate/gate_v2066.py  ->  build/v2071_gate/gate_v2071_csr.py
      30 cases: CSR (c4/c5/d3/k2048) + 8 kW hit cases + 4 kW fail-closed cases
      + 2 cid fail-open cases.  Retargeted to PKG=v2071-c6-c3-base and
      `--parent=v2058-t8-halo2d-ycast`.
      **plus `T9_HALO_PATCHES`** (copied verbatim from `build/v2067_gate/gate_v2067.py`):
      this package forces `bool haloG = false;` inside `RadiusGlobalCSR`, so the
      frozen `test_v2056.py` assertion "halo really ran on c4 (H1..H5 > 0)" must be
      flipped into "probe id5 == 0 everywhere" -- otherwise the gate false-fails.

  build/v2063_c3fast/gate_v2063.py      ->  build/v2071_gate/gate_v2071_c3.py
      26 cases of c3 fp16 (40 threads), A/B byte-exact + 52 dumps vs v2058.

Usage: python -X utf8 -B build/v2071_gate/make_gates.py
"""
import io
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

CSR_SRC = ROOT / "build" / "v2066_c6csr_gate" / "gate_v2066.py"
C3_SRC = ROOT / "build" / "v2063_c3fast" / "gate_v2063.py"

PKG = "v2071-c6-c3-base"
OLD_CSR_PKG = "v2066-c6-2dgrid"
OLD_C3_PKG = "v2063-c3-fast"
OLD_DIR = "v2066_c6csr_gate"
C3_DIR = "v2063_c3fast"
NEW_DIR = "v2071_gate"
PARENT = "v2058-t8-halo2d-ycast"

# ---- T9 halo flip (verbatim from v2067_gate/gate_v2067.py L122-136) ------------
T9_HALO_PATCHES_SRC = '''
# ---- [v2065 T9] 2D Halo 显式关闭：探针 id5 必须全 0（内核对 haloG=false 无条件）----
T9_HALO_PATCHES = [
    ("        if H1 <= 0 or H4 <= 0:\\n"
     "            bad += 1\\n"
     "            print('  FAIL：光环分支在 c4 用例上零命中（`useHalo2D` 没真跑 ⇒ 本包等于没写）')",
     "        if H1 != 0 or H2 != 0 or H3 != 0 or H4 != 0 or H5 != 0:\\n"
     "            bad += 1\\n"
     "            print('  FAIL：[T9] haloG=false 但探针 id5 非 0（%r）' % ((H1, H2, H3, H4, H5),))"),
    ("        if H5 <= 0:\\n"
     "            bad += 1\\n"
     "            print('  FAIL：gp=1360（gxa=40, 32x32 网格）档没进光环 ⇒ spB 别名雷区零覆盖')", ""),
    ("        if H3 <= 0:\\n"
     "            bad += 1\\n"
     "            print('  FAIL：超密格（al64 > pcap）一次都没进过光环标量扫')", ""),
]

'''


def rd(p):
    return io.open(str(p), encoding="utf-8", newline="").read()


def wr(p, text):
    with open(str(p), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def sub(text, old, new, what):
    n = text.count(old)
    assert n == 1, "%s: anchor hit %d times: %r" % (what, n, old[:100])
    return text.replace(old, new, 1)


def make_csr():
    t = rd(CSR_SRC)

    # retarget paths / package
    t = sub(t, 'OUT = ROOT / "build/%s"' % OLD_DIR,
            'OUT = ROOT / "build/%s"' % NEW_DIR, "OUT")
    t = sub(t, 'PKG = "%s"' % OLD_CSR_PKG, 'PKG = "%s"' % PKG, "PKG")
    t = sub(t, "OUTD = \"os.path.join(ROOT, 'build', '%s', '_out')\"" % OLD_DIR,
            "OUTD = \"os.path.join(ROOT, 'build', '%s', '_out')\"" % NEW_DIR, "OUTD")
    t = sub(t, '"--parent=ops/radius/v2062-csr-prefix"',
            '"--parent=ops/radius/%s"' % PARENT, "prefire parent")

    # docstring / usage strings
    t = sub(t, '"""40-thread full gate for v2066-c6-2dgrid (c6 走 2D 格 CSR；k%8!=0 的 kW 写回).',
            '"""40-thread full gate for ' + PKG +
            ' (c6 走 2D 格 CSR；k%8!=0 的 kW 写回).'
            '\n\n本文件由 build/v2071_gate/make_gates.py 从 '
            'build/v2066_c6csr_gate/gate_v2066.py 改锚点生成（冻结源一字未改），'
            '\n并追加 T9 的 halo 断言翻转：本包 `bool haloG = false;` ⇒ 探针 id5 必须全 0.',
            "docstring")
    t = sub(t, "用法：python -X utf8 -B build/%s/gate_v2066.py" % OLD_DIR,
            "用法：python -X utf8 -B build/%s/gate_v2071_csr.py" % NEW_DIR, "usage")
    t = sub(t, "  [1] `build/_prefire_check.py --parent=v2062-csr-prefix`（体积 / CRLF / 新增行约束）",
            "  [1] `build/_prefire_check.py --parent=%s`（体积 / CRLF / 新增行约束）" % PARENT, "doc prefire")

    # the final print must not claim the halo really ran
    t = sub(t, "' + 光环真跑 + cid 缓存双向 + 向量前缀和 40/40)' % len(CASES))\\n",
            "' + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)' % len(CASES))\\n",
            "result print")

    # inject T9_HALO_PATCHES before the unit-test section, and wire it into `patches`
    anchor = ("# ---------------------------------------------------------------------------\n"
              "# [0] RadiusCsrPrefixVec 单元测试\n"
              "# ---------------------------------------------------------------------------\n")
    t = sub(t, anchor, T9_HALO_PATCHES_SRC + anchor, "T9 insert")
    t = sub(t, "               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES)",
            "               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES + T9_HALO_PATCHES)",
            "patches wiring")

    wr(HERE / "gate_v2071_csr.py", t)
    print("[OK] gate_v2071_csr.py  %d B" % len(t.encode("utf-8")))


def make_c3():
    t = rd(C3_SRC)

    t = sub(t, 'HERE = ROOT / "build" / "%s"' % C3_DIR,
            'HERE = ROOT / "build" / "%s"' % NEW_DIR, "HERE")
    t = sub(t, 'PKG_NEW = "%s"' % OLD_C3_PKG, 'PKG_NEW = "%s"' % PKG, "PKG_NEW")
    t = sub(t, "\"OUTD = os.path.join(ROOT, 'build', '%s', '_out_%%s')\" %% tag" % C3_DIR,
            "\"OUTD = os.path.join(ROOT, 'build', '%s', '_out_%%s')\" %% tag" % NEW_DIR, "OUTD tmpl")
    t = sub(t, 'a = HERE / "_out_v2063"', 'a = HERE / "_out_v2071"', "dump dir")
    t = sub(t, 'rc1 = run_pkg(PKG_NEW, "v2063")', 'rc1 = run_pkg(PKG_NEW, "v2071")', "rc1 tag")
    t = sub(t, 'print("\\nRESULT: FAIL  （v2063 自身门禁未通过 rc=%d）" % rc1)',
            'print("\\nRESULT: FAIL  （v2071 自身门禁未通过 rc=%d）" % rc1)', "fail msg")
    t = sub(t, 'print("\\nRESULT: PASS  （v2063 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）")',
            'print("\\nRESULT: PASS  （v2071 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）")',
            "pass msg")
    t = sub(t, '"""%s 的 40 线程 c3_fp16 门禁（新建脚本，不改任何冻结文件）。' % OLD_C3_PKG,
            '"""%s 的 40 线程 c3_fp16 门禁（新建脚本，不改任何冻结文件）。' % PKG, "docstring")

    wr(HERE / "gate_v2071_c3.py", t)
    print("[OK] gate_v2071_c3.py   %d B" % len(t.encode("utf-8")))


def main():
    make_csr()
    make_c3()
    return 0


if __name__ == "__main__":
    sys.exit(main())
