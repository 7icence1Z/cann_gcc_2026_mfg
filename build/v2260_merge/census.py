# -*- coding: utf-8 -*-
"""v2260 静默回退的因果复现 + 修复验证（纯本地，不改包、不发平台）。

判题机事实链（逐行）：
  host `SetTiling` L6081-6084：
      gate322 = (bx>1 || by>1) && (isFp16 || k>=64 || d>=3) && n < 131072
      args_.probe = !gate322
  ⇒ c6 是单批（bx=by=1）⇒ gate322 恒假 ⇒ **args_.probe 恒为 1**
  ⇒ 臂 L3596 `if (a.seg || a.bx != 1 || a.by != 1 || a.probe) { return false; }` **恒拒**
  ⇒ T78 180.780 / T83 183.070 / T84 181.770 三次逐 µs 相同（与 n/m/k/对齐都无关）。

本地桩 `drv.cpp` 的 `probe` 默认 0（argv[6]），所以本地五门永远 40/40 进 —— 这就是覆盖洞。

四组（全部 bn=40 / d=2 / f32 / !seg，`probe=1 bhead=0` 与判题机一致）：
  A  包原样                     ⇒ 期望 C6DBG call=40 true=0（复现 T84）
  B  去 `|| a.probe`            ⇒ 期望 true=40 + PASS（根因确认 + 修法 1）
  C  去 probe 门 + o0/o1 63→31（ze%8=4 的用例）⇒ 期望 true=40 + PASS（修法 2 的安全性）
  D  只去 probe 门（ze%8=4）    ⇒ 期望 true=0（证明 64 B 门确实还会二次拦截）

用法：python -B build\v2260_merge\census.py
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

C6 = run.SMOKE[0]                                                   # n=8192 m=4320 k=12
ZE4 = ('al-ze4-32b', 5000, 8195, 2, 12, 6.0, 'f32', 0, 400, 0)      # m*k=98340, %8=4

GROUPS = [
    ('A', '包原样，probe=1（判题等价）', C6, dict()),
    ('B', '去 `|| a.probe`，probe=1', C6, dict(drop_probe_gate=True)),
    ('C', '去 probe 门 + o0/o1 63→31，ze%8=4', ZE4, dict(drop_probe_gate=True, relax_align=True)),
    ('D', '只去 probe 门（不动对齐），ze%8=4', ZE4, dict(drop_probe_gate=True)),
]


def one(tag, cs, kw):
    exe = run.build_tu('v2260-c5c6-combo', '_c%s' % tag, bnv_relax=True, force_c6=True, **kw)
    name, n, m, d, k, r, dt, ign, hf, nhit = cs[:10]
    c = run.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       nohit=bool(nhit), same=False, bx=1, by=1, half=hf)[1]
    out = os.path.join(run.OUTD, 'CEN_%s_%s.txt' % (tag, name))
    raw, err = run.ab.run(exe, c, out, 40, 0, 1, 0)     # bn=40 probe=1 bhead=0
    for ln in (err or '').split('\n'):
        if 'C6DBG' in ln:
            print('   stderr: %s' % ln.strip())
    if raw is None:
        print('%-8s CRASH  %s' % (tag, (err or '')[-160:]))
        return 1
    rr = run.rs.cmp_gold(raw, c)
    print('%-8s %s' % (tag, 'PASS' if rr[0] else 'FAIL  ' + str(rr[2])[:160]))
    return 0 if rr[0] else 1


def main():
    bad = 0
    for tag, desc, cs, kw in GROUPS:
        print('===== %s  %s' % (tag, desc))
        bad += one(tag, cs, kw)
    print('非 PASS 组数 = %d / %d' % (bad, len(GROUPS)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
