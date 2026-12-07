# -*- coding: utf-8 -*-
"""合成一条 `segGate == true` 的用例，让 lchain 的分支甲（以及 idrow/hoist 的读点）第一次真的跑起来。

为什么本机 37 条覆盖率是 0：`segGate = (qs1-qs0)*a.k > 4096`，而 µs 四格每核只有 1~3.75 条查询、
k ≤ 64 ⇒ 最多 240 ⇒ 恒假；cells 用例又根本不进 `RadiusGridScan`。
要让它真：`每核查询数 · k > 4096` 且**不进 cells 臂**（`armWorth < 0`）。
取 n=4097, m=3000, k=64, D=3, f32, bn=40 ⇒ 每核 75 条 × 64 = 4800 > 4096；
`armWorth = 4097·(0.156-0.0469) - 1400 - 4097·128/3000 < 0` ⇒ 走 GridScan。

本脚本不重新编译：直接用两次插桩扫描已经建好的 `lay/_all_base.exe` / `lay/_all_s2.exe`，
① 读插桩计数（甲、rowOK、hoist 门到底跑没跑）；② 两份输出逐字节比对（segGate 档的正确性第一次被本地验证）。
"""
import io, importlib.util, os, sys, zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
spec = importlib.util.spec_from_file_location("ab2dt", AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(HERE, "lay", "_case_probe.txt")

_NM, CASE = ab.case_of("syn-seg-d3-k64", 4097, 3000, 3, 64, 6.0)
EXES = [("v940", "lay/_all_base.exe"), ("v1482", "lay/_all_s2.exe"),
        ("v1481probe", "lay/_all_p1481.exe")]
res = {}
for tag, rel in EXES:
    exe = os.path.join(HERE, rel)
    assert os.path.isfile(exe), exe
    out = os.path.join(HERE, "lay", "probe_%s.txt" % tag)
    raw, err = ab.run(exe, CASE, out, 40)
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    blob = io.open(out, "rb").read()
    res[tag] = blob
    if isinstance(err, (bytes, bytearray)):
        err = err.decode("utf-8", "replace")
    key = [l for l in (err or "").split("\n") if ("LAY_" in l or "ubBase" in l or "ROWOK" in l)]
    print("== %s  %d B  crc32=%08X" % (tag, len(blob), zlib.crc32(blob) & 0xFFFFFFFF))
    for l in key[-3:]:
        print("   ", l.strip()[:240])
a, b = res["v940"], res["v1482"]
print("RESULT: %s  (%d vs %d B)" % ("逐字节相同" if a == b else "不一致", len(a), len(b)))
