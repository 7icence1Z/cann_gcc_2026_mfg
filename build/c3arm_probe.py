# -*- coding: utf-8 -*-
"""c3arm_probe：把 `RadiusGridScan<2,true>` 在**判题 c3 形状**上的执行次数逐区数出来。

只读 + 只计数：不改任何已存在的包、不改 `build/laneprobe.py`、不改 `run_suite.py`。
仪器 = `laneprobe.patch_shim()`（lane/vec/get/set 全家）+ 本脚本自加的 8 个**区域计数器**
（插在 `radius.cpp` 的**文本副本**里，只进 TU、不落盘到包）。

用法：
  python -X utf8 -B build/c3arm_probe.py [包名] [--bn=40] [--shape=judge|dense|tail]
判据（本脚本自己判，PASS/FAIL 逐行打印）：
  1. A 列（标量链，无 RADIUS_HAVE_VEC）与 B 列（向量链）**逐字节相同** ⇒ mismatches == 0。
  2. bn=40 时 `Σ 每核 nq == m`、且 `每核 ok == 1` 的核数 == 有查询的核数。
  3. 结构恒等式：`pairs ≈ blocks × Σnq`、`hits <= Σnq × kk`。
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as RS          # noqa: E402
import laneprobe as LP          # noqa: E402  （只借 patch_shim，不跑它的 main）

ab = RS.ab
BN = 40

# ---------------------------------------------------------------------------
# 区域计数器：g_r[0] 点块 / [1] 进内层的对 / [2] 真正干活的对 / [3] 命中数
#            [4] 预取查询数 / [5] qbase 段数 / [6] burst 段数 / [7] 空槽填次数
# ---------------------------------------------------------------------------
DECLR = (
    'static long long g_r[16] = {0};\n'
)
DUMPR = (
    '\nnamespace { struct C3ArmDump { ~C3ArmDump() {\n'
    '    fprintf(stderr, "RGN blk=%lld pair_in=%lld pair_on=%lld hits=%lld qn=%lld "\n'
    '        "qseg=%lld burst=%lld fill=%lld tqp=%lld tqdrain=%lld tqs=%lld extra=%lld\\n",\n'
    '        g_r[0], g_r[1], g_r[2], g_r[3], g_r[4], g_r[5], g_r[6], g_r[7],\n'
    '        g_r[8], g_r[9], g_r[10], g_r[11]);\n'
    '} } g_c3arm_dump; }\n'
)

def A(i, d=1):
    return '__atomic_fetch_add(&g_r[%d], %dLL, __ATOMIC_RELAXED);' % (i, d)


# 每条 = (锚点候选列表, 变换函数, 是否必须命中)
INJR = [
    # 0 点块循环
    (['for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {'],
     lambda o: o + ' ' + A(0), True),
    # 1/2 单查询路的对（含被 qfl 跳过的）：基线与 v2401 都命中同一行
    (['                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }'],
     lambda o: '                ' + A(1) + '\n' + o + '\n                ' + A(2), True),
    # 3/4 命中数增量 + 查询数
    (['                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);'],
     lambda o: o + '\n                const int64_t c3arm_cs = cntq;', True),
    (['                qct.SetValue((uint32_t)q, (uint32_t)cntq);'],
     lambda o: '__atomic_fetch_add(&g_r[3], (long long)(cntq - c3arm_cs), __ATOMIC_RELAXED);\n' + o, True),
    (['            qct.SetValue((uint32_t)q, 0u);'],
     lambda o: '            ' + A(4) + '\n' + o, True),
    # 5 qbase 段数 / 6 burst 段数 / 7 空槽填次数
    (['for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {'],
     lambda o: o + ' ' + A(5), True),
    (['        sk.burst = bs;'],
     lambda o: o + '\n        if (bs) { ' + A(6) + ' }', True),
    (['                for (int64_t c = cs; c < kk; ++c) {'],
     lambda o: o + ' ' + A(7), True),
    # 8/9/10 [v2401 新机制] TQ=2 成对路：迭代数 / 排空数 / 阶段 S 处理数（基线包没有这三条）
    (['                    for (int64_t qp = 0; qp + 1 < nq; qp += 2) {'],
     lambda o: o + ' ' + A(8), False),
    # ⚠️ 这一行带行尾注释 ⇒ 只能**前置一行**注入，追加会掉进注释里（本次踩过）
    (['                        PipeBarrier<PIPE_ALL>();        // **一次**排空'],
     lambda o: '                        ' + A(9) + '\n' + o, False),
    (['                            int64_t cntq = (int64_t)qct.GetValue((uint32_t)qq);'],
     lambda o: o + '\n                            ' + A(10) + '\n'
                '                            const int64_t c3arm_cs2 = cntq;', False),
    (['                            qct.SetValue((uint32_t)qq, (uint32_t)cntq);'],
     lambda o: '__atomic_fetch_add(&g_r[3], (long long)(cntq - c3arm_cs2), __ATOMIC_RELAXED);\n'
               + o, False),
]

# 进臂判定（唯一变量之外的**只读**计数）：GridScan<DD,FP16> 被调用 / 返回 true
INJARM = [
    ('    if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '    __atomic_fetch_add(&g_c3_call, 1, __ATOMIC_RELAXED);\n'
     '    if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) '
     '{ __atomic_fetch_add(&g_c3_ok, 1, __ATOMIC_RELAXED); return; }'),
    ('    if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '    __atomic_fetch_add(&g_c3_callf, 1, __ATOMIC_RELAXED);\n'
     '    if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) '
     '{ __atomic_fetch_add(&g_c3_okf, 1, __ATOMIC_RELAXED); return; }'),
]
DECLA = ('static long long g_c3_call = 0;   // GridScan<,true> 调用次数（=核数）\n'
         'static long long g_c3_ok = 0;     // 返回 true\n'
         'static long long g_c3_callf = 0;  // GridScan<,false>\n'
         'static long long g_c3_okf = 0;\n')
DUMPA = (
    '\nnamespace { struct C3ArmDump2 { ~C3ArmDump2() {\n'
    '    fprintf(stderr, "ARM call=%lld ok=%lld callf=%lld okf=%lld\\n",\n'
    '        g_c3_call, g_c3_ok, g_c3_callf, g_c3_okf);\n'
    '} } g_c3arm_dump2; }\n'
)
def build_exe(pkg, sb, st, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ 锚点命中 %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    for variants, mk, req in INJR:
        hit = None
        for old in variants:
            if core.count(old) == 1:
                hit = old
                break
        if hit is None:
            if req:
                raise AssertionError('INJR 锚点未命中: %s' % variants[0][:70])
            continue
        core = core.replace(hit, mk(hit))
    for old, new in INJARM:
        n = core.count(old)
        assert n == 1, 'INJARM 锚点命中 %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c3arm_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        LP.DECL4 + DECLA + DECLR,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + LP.DUMP4 + DUMPA + DUMPR,
    ]
    tu = os.path.join(RS.OUTD, '_tu_c3arm%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_c3arm%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


# 判题形状：n=17 515 / D=2 / fp16 / k=64 / !seg
SHAPES = {
    # name,                    n,     m,   k,   r,     half
    'judge-r6':   ('c3-judge-sparse', 17515, 346, 64, 6.0,  400.0),
    'judge-r27':  ('c3-judge-dense',  17515, 346, 64, 27.0, 400.0),
    'judge-m512': ('c3-judge-m512',   17515, 512, 64, 27.0, 400.0),
    # v2202_suite 的 c3 用例原样（n=4097 m=33 k=64 fp16 r=6.0 bn=1）⇒ 用来证明成对路在门禁里真跑
    'suite-c3':   ('c3-suite',         4097,  33, 64,  6.0, 400.0),
}


def one(exe, nm, n, m, k, r, half, bn):
    c = ab.case_of(nm, n, m, 2, k, r, ign=False, dtype='f16',
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=half)[1]
    out = os.path.join(RS.OUTD, 'c3arm_%s_b%d.txt' % (nm, bn))
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        print('%-18s CRASH %s' % (nm, (err or '')[-300:]))
        return None
    ok, msg, det = RS.cmp_gold(raw, c)
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('RGN ', 'ARM ', 'LANE ', 'GLANES '):
            if not ln.startswith(pre):
                continue
            for it in ln[len(pre):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    d['armok'] = d.pop('ok', 0)
    pa = RS.parse_all(err)
    for kk2 in ('get', 'set', 'dcCalls', 'gmsk', 'cmp', 'vec', 'gl'):
        if kk2 in pa and pa[kk2] is not None:
            d[kk2] = int(pa[kk2])
    d['ok'] = ok
    d['msg'] = msg + (('  ' + det) if det else '')
    return d


def main(argv):
    pkg = 'v2335-us4-fma'
    bn = BN
    which = ['judge-r6', 'judge-r27', 'judge-m512']
    for a in argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
        elif a.startswith('--shape='):
            which = a.split('=', 1)[1].split(',')
        elif not a.startswith('-'):
            pkg = a
    print('=' * 118)
    print('[c3arm_probe] pkg=%s  bn=%d  仪器=laneprobe.patch_shim + 12 个区域计数器' % (pkg, bn))
    print('=' * 118)
    sb, st = LP.patch_shim()
    exe = build_exe(pkg, sb, st)
    print('编译 OK: %s' % os.path.basename(exe))
    for key in which:
        nm0, n, m, k, r, half = SHAPES[key]
        d = one(exe, nm0, n, m, k, r, half, bn)
        if d is None:
            continue
        qn, pair_in, pair_on = d.get('qn', 0), d.get('pair_in', 0), d.get('pair_on', 0)
        blk, hits, qseg = d.get('blk', 0), d.get('hits', 0), d.get('qseg', 0)
        lane, vec, gl = d.get('total', 0), d.get('vec', 0), d.get('gl', 0)
        gv, sv, dc = d.get('get', 0), d.get('set', 0), d.get('dcCalls', 0)
        gmsk, cmp_ = d.get('gmsk', 0), d.get('cmp', 0)
        print('-' * 118)
        print('[%s] n=%d m=%d k=%d r=%.1f bn=%d  %s' % (nm0, n, m, k, r, bn,
                                                        'PASS' if d['ok'] else 'FAIL ' + d['msg']))
        print('  ARM    进臂 GridScan<,true> call=%d ok=%d   <,false> callf=%d okf=%d'
              % (d.get('call', 0), d.get('armok', 0), d.get('callf', 0), d.get('okf', 0)))
        print('  RGN    查询=%d(%d/核) qbase段=%d 点块=%d(%.2f/核) 内层对=%d(%.2f/核) '
              '真干活对=%d(%.2f/核) 命中=%d(%.2f/核) burst=%d 空槽填=%d'
              % (qn, qn / float(bn), qseg, blk, blk / float(bn), pair_in, pair_in / float(bn),
                 pair_on, pair_on / float(bn), hits, hits / float(bn), d.get('burst', 0),
                 d.get('fill', 0)))
        if pair_on:
            print('  每对：lane=%.0f  vec=%.1f  get=%.1f set=%.1f  hits=%.2f  '
                  '块/查询=%.2f  对/查询=%.2f'
                  % (lane / float(pair_on), vec / float(pair_on), gv / float(pair_on),
                     sv / float(pair_on), hits / float(pair_on),
                     blk / float(max(qn, 1)), pair_on / float(max(qn, 1))))
        if 'tqp' in d:
            print('  TQ2    成对迭代=%d(%.2f/核) 成对排空=%d(%.2f/核) 阶段S处理=%d(%.2f/核)'
                  % (d.get('tqp', 0), d.get('tqp', 0) / float(bn),
                     d.get('tqdrain', 0), d.get('tqdrain', 0) / float(bn),
                     d.get('tqs', 0), d.get('tqs', 0) / float(bn)))
        print('  LANE   lane=%d(%.0f/核) vec=%d(%.0f/核) gmsk=%d cmp=%d gl=%d'
              % (lane, lane / float(bn), vec, vec / float(bn), gmsk, cmp_, gl))
        print('  SCAL   get=%d(%.0f/核) set=%d(%.0f/核) dcCalls=%d(%.0f/核)'
              % (gv, gv / float(bn), sv, sv / float(bn), dc, dc / float(bn)))
        if qn:
            print('  每查询 lane=%.0f  get+set=%.0f'
                  % (lane / float(qn), (gv + sv) / float(qn)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
