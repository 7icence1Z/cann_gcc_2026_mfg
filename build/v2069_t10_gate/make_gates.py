# -*- coding: utf-8 -*-
"""Generate the three v2069-t10-combo 40-thread gates from the *frozen* source gates.

Nothing under `build/v2063_c3fast/`, `build/v2067_gate/`, `build/v2068_gate/`,
`build/v2047_c3/`, `build/v2056_gate/`, `build/v2059_us4_gate/` is touched: each source
gate is read as **text**, a handful of anchors are retargeted, and the patched copy is
written under `build/v2069_t10_gate/` only.

  in  build/v2067_gate/gate_v2067.py    -> out build/v2069_t10_gate/gate_v2069_csr.py
  in  build/v2063_c3fast/gate_v2063.py  -> out build/v2069_t10_gate/gate_v2069_c3.py
  in  build/v2068_gate/gate_v2068.py    -> out build/v2069_t10_gate/gate_v2069_us4.py

Every replacement asserts its anchor is present exactly once, so a frozen source that
drifts is a hard error rather than a silent no-op.
"""
import io
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PKG = "v2069-t10-combo"
PARENT = "v2058-t8-halo2d-ycast"


def patch(src, dst, pairs):
    text = io.open(str(src), encoding="utf-8", newline="").read()
    assert "\r\n" not in text
    for old, new in pairs:
        n = text.count(old)
        assert n == 1, "%s: anchor hit %d times: %r" % (src.name, n, old[:100])
        text = text.replace(old, new, 1)
    assert "\r\n" not in text
    io.open(str(dst), "w", encoding="utf-8", newline="\n").write(text)
    print("[OK] %-24s -> %-26s %6d B" % (src.name, dst.name, len(text.encode("utf-8"))))


def main():
    # ------------------------------------------------------------------ CSR gate
    patch(ROOT / "build/v2067_gate/gate_v2067.py",
          HERE / "gate_v2069_csr.py",
          [
              ('"""[v2067-c4c5-2x] 40-thread full gate（阶段 5：段式装池 + 批宽 8 + 命中分段），\n'
               '由 build/v2067_gate/make_gate.py 从 v2065-T9 适配版只读生成。',
               '"""[v2069-t10-combo] 40-thread full gate（c4/c5 CSR 区段 = v2067 逐字并入干净 T8 机身），\n'
               '由 build/v2069_t10_gate/make_gates.py 从 build/v2067_gate/gate_v2067.py 只读生成。\n'
               '原注：v2067 阶段 5（段式装池 + 批宽 8 + 命中分段）。'),
              ('OUT = ROOT / "build/v2067_gate"', 'OUT = ROOT / "build/v2069_t10_gate"'),
              ('PKG = "v2067-c4c5-2x"', 'PKG = "%s"' % PKG),
              ('OUTD = "os.path.join(ROOT, \'build\', \'v2067_gate\', \'_out\')"',
               'OUTD = "os.path.join(ROOT, \'build\', \'v2069_t10_gate\', \'_out\')"'),
              ('"--parent=ops/radius/v2065-t9-combo"', '"--parent=ops/radius/%s"' % PARENT),
          ])

    # ------------------------------------------------------------------- c3 gate
    patch(ROOT / "build/v2063_c3fast/gate_v2063.py",
          HERE / "gate_v2069_c3.py",
          [
              ('"""v2063-c3-fast 的 40 线程 c3_fp16 门禁（新建脚本，不改任何冻结文件）。',
               '"""[v2069-t10-combo] 的 40 线程 c3_fp16 门禁（由 make_gates.py 从 '
               'build/v2063_c3fast/gate_v2063.py 只读生成；不改变任何冻结文件）。\n'
               '原注：v2063-c3-fast 的 40 线程 c3_fp16 门禁。'),
              ('HERE = ROOT / "build" / "v2063_c3fast"', 'HERE = ROOT / "build" / "v2069_t10_gate"'),
              ('PKG_NEW = "v2063-c3-fast"', 'PKG_NEW = "%s"' % PKG),
              ("\"OUTD = os.path.join(ROOT, 'build', 'v2063_c3fast', '_out_%s')\" % tag",
               "\"OUTD = os.path.join(ROOT, 'build', 'v2069_t10_gate', '_out_%s')\" % tag"),
              ('a = HERE / "_out_v2063"', 'a = HERE / "_out_v2069"'),
              ('rc1 = run_pkg(PKG_NEW, "v2063")', 'rc1 = run_pkg(PKG_NEW, "v2069")'),
              ('（v2063 自身门禁未通过 rc=%d）', '（v2069 自身门禁未通过 rc=%d）'),
              ('RESULT: PASS  （v2063 A列==B列 逐字节', 'RESULT: PASS  （v2069 A列==B列 逐字节'),
          ])

    # ----------------------------------------------------------------- us4 gate
    patch(ROOT / "build/v2068_gate/gate_v2068.py",
          HERE / "gate_v2069_us4.py",
          [
              ("NEW = 'v2068-us4-fast'", "NEW = '%s'" % PKG),
          ])
    return 0


if __name__ == "__main__":
    sys.exit(main())
