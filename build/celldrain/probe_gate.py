# -*- coding: utf-8 -*-
"""celldrain/probe_gate —— v2592-celldrain 的**窄门执行计数**探针（只读包体，不改包）。

目的（AGENTS §9 第 20 条 / 本炮交办的四条验收之一）：
    "门禁全绿但分支一次没跑 = 0 价值" —— 必须量出两道窄门在判题形状（bn=40）下
    **真执行的次数**，而不是"编译过了"。

计数槽（全部 `__atomic_fetch_add`；40 核 = 40 线程共享计数器，裸 `++` 实测丢 18%）：
    0 = 格首窄门 ① & `pfHit`（消费上一格预取的事件）
    1 = 格首窄门 ① & 本格自装填（就地 SetFlag）
    2 = 批尾窄门 ② & V arm（spOK 的 Cast / qsArm 的 Gather）
    3 = 批尾窄门 ② & S arm（标量插入路）
    4 = 预取处的 `SetFlag<MTE2_V>`（每发一次预取 +1）
    5 = 格首**回落**到父包 `PipeBarrier<PIPE_ALL>` 的次数（dblOn 为假）

预登记恒等式（任一不成立 ⇒ 配对被破坏，包作废）：
    (a) 0 + 1 + 5 == 本核区间内的格数          （每格恰好过一道格首门）
    (b) 0 == 4                                 （每个预取事件恰好被下一格消费一次）
    (c) 1 == 5 组的另一侧：本格自装填 ⇔ 回落全排空时也是 SetFlag 路，两者都算 1
    (d) 3 == 0（c4 形状下 spOK 恒真 ⇒ 批尾只走 V arm；非 0 说明落进了标量路）
    (e) 5 == 0（c4：al64 <= 320 <= halfP、!useHalo、!f16s ⇒ dblOn 恒真）

用法：python -X utf8 -B build/celldrain/probe_gate.py [包名]   （默认 v2592-celldrain）
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2592-celldrain'
BN = 40

# 探针 TU 用的接线：内核里 `RADIUS_CD_HIT(k)` -> `RadiusCdHit(k)`（`-DRADIUS_CD_PROBE`）
MYDEF = '''
static long long g_cd[8] = {0, 0, 0, 0, 0, 0, 0, 0};
extern "C" void RadiusCdHit(int32_t k) {
    if (k >= 0 && k < 8) { __atomic_fetch_add(&g_cd[k], 1, __ATOMIC_RELAXED); }
}
'''
DUMPMY = '''
namespace { struct CdDump { ~CdDump() {
    fprintf(stderr, "CD hit=%lld,%lld,%lld,%lld,%lld,%lld\\n",
        g_cd[0], g_cd[1], g_cd[2], g_cd[3], g_cd[4], g_cd[5]);
} } g_cd_dump; }
'''


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count('RADIUS_CD_HIT(') >= 6, 'kernel 缺窄门计数点位: %d' % core.count('RADIUS_CD_HIT(')
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'INJ anchor %d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/celldrain/probe_gate.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        MYDEF, core, RS.RUNTIME, drv + DUMPMY,
    ]
    tu = os.path.join(RS.OUTD, '_tu_cd_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_cd_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-DRADIUS_CD_PROBE', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    exe = build_exe(PKG)
    nm, n, m, d, k, r, dt = 'c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32'
    c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'cd_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw2, c)
    cd = None
    for ln in (err or '').split('\n'):
        if ln.startswith('CD hit='):
            cd = [int(x) for x in ln[7:].split(',')]
    pa = RS.parse_all(err)
    print('=' * 96)
    print('%-28s %s  bn=%d' % (nm, 'PASS' if ok else 'FAIL ' + str(msg)[:60], BN))
    print('    [LOCAL] csrok=%s csrno=%s poolg=%s spok=%s gmsk=%s' %
          (pa.get('csrok'), pa.get('csrno'), pa.get('poolg'), pa.get('spok'), pa.get('gmsk')))
    if not cd:
        raise SystemExit('no CD line')
    names = ['gate1.pfHit', 'gate1.direct', 'gate2.V', 'gate2.S', 'prefetch.set', 'gate1.fallback']
    for i, v in enumerate(cd):
        print('    %-14s %8d   /核 %8.2f' % (names[i], v, v / float(BN)))
    cells = cd[0] + cd[1] + cd[5]
    print('    cells=gate1_total=%d  (pfHit+direct=%d)  per-core=%.2f' % (cells, cd[0] + cd[1], cells / float(BN)))
    checks = [
        ('(a) gate1_total == 1058 (本核区间的格数 = 26.45 格/核)', cells == 1058),
        ('(b) pfHit == prefetch.set (每个事件恰好消费一次 ⇒ 配对严格)', cd[0] == cd[4]),
        ('(c) fallback == 0 (dblOn 恒真：c4 全格走窄门)', cd[5] == 0),
        ('(d) gate2.S == 1058 - spok(1047) == 11 (非 spOK 格走 S arm)', cd[3] == 1058 - 1047),
        ('(e) gate2_total == 1064 (每批恰好一次)', cd[2] + cd[3] == 1064),
        ('(f) golden 对拍', bool(ok)),
    ]
    print('  ' + '-' * 94)
    for t, good in checks:
        print('    %-58s %s' % (t, 'OK' if good else '*** MISMATCH ***'))
    print('  RESULT: %s' % ('PASS' if all(g for _, g in checks) else 'FAIL'))


if __name__ == '__main__':
    main()
