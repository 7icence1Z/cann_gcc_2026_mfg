# -*- coding: utf-8 -*-
"""Generate v2065-T9 adaptations of the frozen local gates.

Frozen originals are only READ; each adapted copy lives in build/v2065_t9_gate/.
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = "v2065-t9-combo"


def patch(src, dst, pairs):
    text = io.open(src, encoding="utf-8", newline="").read()
    for old, new in pairs:
        if old not in text:
            raise SystemExit("anchor missing in %s: %r" % (src, old[:100]))
        text = text.replace(old, new, 1)
    assert "\r\n" not in text
    with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("[OK] %s -> %s" % (src, dst))


# ---------------------------------------------------------------- v2062 CSR
anchor_list = "               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES)"
anchor_def = "# ---------------------------------------------------------------------------\n# [0] RadiusCsrPrefixVec"
extra_def = (
    '# ---- [v2065 T9] 2D Halo 显式关闭：探针 id5 必须全 0（内核对 haloG=false 无条件）----\n'
    'T9_HALO_PATCHES = [\n'
    '    ("        if H1 <= 0 or H4 <= 0:\\n"\n'
    '     "            bad += 1\\n"\n'
    '     "            print(\'  FAIL：光环分支在 c4 用例上零命中（`useHalo2D` 没真跑 ⇒ 本包等于没写）\')",\n'
    '     "        if H1 != 0 or H2 != 0 or H3 != 0 or H4 != 0 or H5 != 0:\\n"\n'
    '     "            bad += 1\\n"\n'
    '     "            print(\'  FAIL：[T9] haloG=false 但探针 id5 非 0（%r）\' % ((H1, H2, H3, H4, H5),))"),\n'
    '    ("        if H5 <= 0:\\n"\n'
    '     "            bad += 1\\n"\n'
    '     "            print(\'  FAIL：gp=1360（gxa=40, 32x32 网格）档没进光环 ⇒ spB 别名雷区零覆盖\')", ""),\n'
    '    ("        if H3 <= 0:\\n"\n'
    '     "            bad += 1\\n"\n'
    '     "            print(\'  FAIL：超密格（al64 > pcap）一次都没进过光环标量扫\')", ""),\n'
    ']\n\n\n'
    + anchor_def
)

src = os.path.join(ROOT, "build", "v2062_gate", "gate_v2062.py")
dst = os.path.join(HERE, "_gate_v2062_t9.py")
patch(src, dst, [
    ('PKG = "v2062-csr-prefix"', 'PKG = "%s"' % PKG),
    ('OUT = ROOT / "build/v2062_gate"', 'OUT = ROOT / "build/v2065_t9_gate"'),
    ('OUTD = "os.path.join(ROOT, \'build\', \'v2062_gate\', \'_out\')"',
     'OUTD = "os.path.join(ROOT, \'build\', \'v2065_t9_gate\', \'_out\')"'),
    ('"--parent=ops/radius/v2060-csr-fast-s124"',
     '"--parent=ops/radius/v2058-t8-halo2d-ycast"'),
    (anchor_list,
     "               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES + T9_HALO_PATCHES)"),
    (anchor_def, extra_def),
])

# ---------------------------------------------------------------- v2061 c6
src = os.path.join(ROOT, "build", "v2061_c6_gate", "gate_v2061.py")
dst = os.path.join(HERE, "_gate_v2061_t9.py")
patch(src, dst, [
    ("PKG = 'v2061-c6-sort32'", "PKG = '%s'" % PKG),
])

# ---------------------------------------------------------------- v2064 us4
src = os.path.join(ROOT, "build", "v2064_gate", "gate_v2064.py")
dst = os.path.join(HERE, "_gate_v2064_t9.py")
patch(src, dst, [
    ("NEW = 'v2064-us4-bd8-cap2k'", "NEW = '%s'" % PKG),
    ("print('[v2064-us4-bd8-cap2k] µs 四格", "print('[v2065-T9 / us4] µs 四格"),
])
print("done")
