# -*- coding: utf-8 -*-
"""Generate the v2067-c4c5-2x adaptation of the 40-thread true-sync gate.

Source (READ ONLY): build/v2065_t9_gate/_gate_v2062_t9.py  (itself a read-only adaptation
of build/v2056_gate/test_v2056.py).  Output: build/v2067_gate/gate_v2067.py

Round 2 of patching does exactly three things:
  1. retarget PKG / OUT / OUTD / --parent to v2067 (parent = v2065-t9-combo);
  2. widen the probe array 11 -> 15 slots (ids 11..14 = S5-A / S5-B mechanism counters)
     and print them on the PROBE line (appended AFTER `pfx=` so the frozen parse regex
     `halo=.. cache=.. fon=.. pfx=..` still matches unchanged);
  3. nothing else — every frozen assertion is left byte-identical.  The new counters are
     verified post-hoc from the run log (see v2067 NOTES.md §gate).
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "build", "v2065_t9_gate", "_gate_v2062_t9.py")
DST = os.path.join(HERE, "gate_v2067.py")

PKG = "v2067-c4c5-2x"

PAIRS = [
    # ---------------------------------------------------------------- ① 重定向
    ('"""40-thread full gate for v2062-csr-prefix',
     '"""[v2067-c4c5-2x] 40-thread full gate（阶段 5：段式装池 + 批宽 8 + 命中分段），\n'
     '由 build/v2067_gate/make_gate.py 从 v2065-T9 适配版只读生成。\n\n原注：40-thread full gate for v2062-csr-prefix'),
    ('OUT = ROOT / "build/v2065_t9_gate"', 'OUT = ROOT / "build/v2067_gate"'),
    ('PKG = "v2065-t9-combo"', 'PKG = "%s"' % PKG),
    ('OUTD = "os.path.join(ROOT, \'build\', \'v2065_t9_gate\', \'_out\')"',
     'OUTD = "os.path.join(ROOT, \'build\', \'v2067_gate\', \'_out\')"'),
    ('"--parent=ops/radius/v2058-t8-halo2d-ycast"',
     '"--parent=ops/radius/v2065-t9-combo"'),
    # ---------------------------------------------------------------- ② 探针 11 -> 15 槽
    ('std::vector<long long> pbv(40 * 11, 0)',
     'std::vector<long long> pbv(40 * 15, 0)'),
    ('for (int i = 0; i < 11; ++i) { pbv[t * 11 + i] = g_pb[i]; }',
     'for (int i = 0; i < 15; ++i) { pbv[t * 15 + i] = g_pb[i]; }'),
    ('long long pb[11] = {0}, pbu[24] = {0}',
     'long long pb[15] = {0}, pbu[24] = {0}'),
    ('for (int i = 0; i < 11; ++i) { pb[i] += pbv[t * 11 + i]; }',
     'for (int i = 0; i < 15; ++i) { pb[i] += pbv[t * 15 + i]; }'),
    ('pfx=%lld used_spOK:",',
     'pfx=%lld sgrun=%lld sgcells=%lld wide=%lld nbats=%lld used_spOK:",'),
    ('pb[5], pb[8], pb[9], pb[10]);',
     'pb[5], pb[8], pb[9], pb[10], pb[11], pb[12], pb[13], pb[14]);'),
    ('static thread_local long long g_pb[11] = {0};',
     'static thread_local long long g_pb[15] = {0};'),
    ('if (id < 0 || id >= 11) { return; }',
     'if (id < 0 || id >= 15) { return; }'),
]


def main():
    text = io.open(SRC, encoding="utf-8", newline="").read()
    for old, new in PAIRS:
        if old not in text:
            raise SystemExit("anchor missing: %r" % (old[:110],))
        text = text.replace(old, new, 1)
    assert "\r\n" not in text
    with io.open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("[OK] %s -> %s  (%d B)" % (SRC, DST, len(text.encode("utf-8"))))


if __name__ == "__main__":
    main()
