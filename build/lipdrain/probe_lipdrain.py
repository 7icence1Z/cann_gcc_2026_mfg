# -*- coding: utf-8 -*-
"""lipdrain/probe_lipdrain —— v2594-lipdrain 的**窄门执行计数**探针（只读包体，不改包）。

交办第 4 条："必须证明机制真跑 —— 用 `__atomic_fetch_add` 计数'预取跨格到达'；
  如果它仍然在发出格内被排空，机制等于没改，直接判负。"
本脚本就是回答这句话的仪器（判题形状 `c4-n24025-m7585-k64-f32`、`bn=40` = 40 核）。

计数槽（全部 `__atomic_fetch_add`；40 核 = 40 线程共享计数器，裸 `++` 实测丢 18%）：
    0 = 预取发出（9 条 `DataCopyPad` 落到 `[halfP, pcap)`）
    1 = **跨格消费**（`pfHit`：上一格装、本格 `Adds` 搬）——"预取真的跨了格"的正向证据
    2 = 预取还在飞的时候，发出格内**已经**有一条 `PIPE_ALL` 落地（L5509 / L5540）⇒ **就地排空**
    3 = 本包那道窄门（L5675）执行时 `pfC >= 0`（名义上仍在飞的预取）
    4 = §7 的失配排空（`pfC >= 0 && !pfHit`，稳态应为 0）
    5 = 格入口（c4 恒等式分母）

预登记恒等式（任一不成立 ⇒ 配对被破坏 / 机制没改，包作废）：
    (a) 1 == 0                每个预取恰好被下一格消费一次
    (b) **2 == 0**            ★ 每一条预取都在发出格内被排空 ⇒ 机制**没**改（本条就是判负证据）
    (c) 3 == 0                窄门执行时预取都在飞（父包此处早落地，故 3 与 2 一起看）
    (d) 4 == 0                c4 无失配格（`pfHit` 或 `pfC == -1` 覆盖全部）
    (e) 5 == 1058             c4 的格总数（与 v2592 探针同口径）

⚠️ 本探针为了**编译真机分支**，只在内存里给冻结桩的 `HardEvent` 枚举补一个 `S_MTE2 = 9`，
   然后 `#undef V2202_SHIM_INLINED` 再拼内核（冻结文件一个字节都不动）。
   桩里 `SetFlag/WaitFlag` 只自增计数器、**不模拟时序** ⇒ 本探针**不**、也**不可能**证明"省了多少 µs"。

用法：python -X utf8 -B build/lipdrain/probe_lipdrain.py [包名]   （默认 v2594-lipdrain）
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2594-lipdrain'
BN = 40
NSLOT = 6

MYDEF = '''
static long long g_ld[%d] = {%s};
extern "C" void RadiusLdHit(int32_t k) {
    if (k >= 0 && k < %d) { __atomic_fetch_add(&g_ld[k], 1, __ATOMIC_RELAXED); }
}
''' % (NSLOT, ', '.join(['0'] * NSLOT), NSLOT)

DUMPMY = '''
namespace { struct LdDump { ~LdDump() {
    fprintf(stderr, "LD hit=%lld,%lld,%lld,%lld,%lld,%lld\\n",
        g_ld[0], g_ld[1], g_ld[2], g_ld[3], g_ld[4], g_ld[5]);
} } g_ld_dump; }
'''

# 冻结桩的 HardEvent 枚举只差 S_MTE2 —— 只在内存里补，不落盘。
_OLDENUM = 'enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8 };'
_NEWENUM = 'enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8, S_MTE2 = 9 };'


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count('RADIUS_LD_HIT(') >= 6, 'kernel 缺计数点位: %d' % core.count('RADIUS_LD_HIT(')
    sbase = RS.SHIMBASE
    assert sbase.count(_OLDENUM) == 1, '桩枚举锚点没命中（冻结文件被改过？）'
    sbase = sbase.replace(_OLDENUM, _NEWENUM)
    parts = [
        '// auto (build/lipdrain/probe_lipdrain.py)  pkg=%s' % pkg,
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sbase, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        MYDEF,
        '#undef V2202_SHIM_INLINED',      # ← 让内核走**真机分支**（S_MTE2）
        core, RS.RUNTIME, drv + DUMPMY,
    ]
    tu = os.path.join(RS.OUTD, '_tu_ld_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_ld_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-DRADIUS_LD_PROBE', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)  [真机分支 S_MTE2 已编译]' % (exe, os.path.getsize(exe)))
    return exe


def main():
    exe = build_exe(PKG)
    nm, n, m, d, k, r, dt = 'c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32'
    c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'ld_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        raise SystemExit('CRASH %s' % (err or '')[-400:])
    ok, msg, det = RS.cmp_gold(raw2, c)
    ld = None
    for ln in (err or '').split('\n'):
        if ln.startswith('LD hit='):
            ld = [int(x) for x in ln[7:].split(',')]
    pa = RS.parse_all(err)
    print('=' * 96)
    print('%-28s %s  bn=%d' % (nm, 'PASS' if ok else 'FAIL ' + str(msg)[:60], BN))
    print('    [LOCAL] csrok=%s csrno=%s poolg=%s spok=%s gmsk=%s' %
          (pa.get('csrok'), pa.get('csrno'), pa.get('poolg'), pa.get('spok'), pa.get('gmsk')))
    if not ld:
        raise SystemExit('no LD line')
    names = ['prefetch.issue', 'prefetch.cross', 'inCell.drain', 'gate.seen', 'guard.fire', 'cells']
    for i, v in enumerate(ld):
        print('    %-16s %8d   /核 %8.2f' % (names[i], v, v / float(BN)))
    print('    比率: cross/issue = %.4f   inCell.drain/issue = %.4f   guard/cells = %.4f'
          % (ld[1] / float(ld[0] or 1), ld[2] / float(ld[0] or 1), ld[4] / float(ld[5] or 1)))
    checks = [
        ('(0) golden 对拍', bool(ok)),
        ('(e) cells == 1058 (c4 格总数，与 v2592 同口径)', ld[5] == 1058),
        ('(a) prefetch.cross == prefetch.issue == %d' % ld[0], ld[1] == ld[0]),
        ('(b) inCell.drain == 0   <- 本步的判负线（预期 != 0）', ld[2] == 0),
        ('(c) gate.seen == 0      <- 窄门处已无在飞预取', ld[3] == 0),
        ('(d) guard.fire == 0     <- c4 无失配格', ld[4] == 0),
    ]
    print('  ' + '-' * 94)
    for t, good in checks:
        print('    %-58s %s' % (t, 'OK' if good else '*** 不成立 ***'))
    verdict = 'PASS' if all(g for _, g in checks) else 'FAIL'
    print('  RESULT: %s' % verdict)
    if ld[2] != 0:
        print('  >>> 判负：inCell.drain = %d == issue %d ⇒ 预取仍在**发出格内**被 PIPE_ALL 排空，'
              '机制没改（拆的是它后面那道闸）。' % (ld[2], ld[0]))


if __name__ == '__main__':
    main()
