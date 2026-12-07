# -*- coding: utf-8 -*-
"""qoverlap：c4 到底"每查询扫多少点"、每次扫完付几次 V->S（判题拓扑 bn=40）。

只读：不改任何既有包、不改 build/ 里任何既有脚本；新增文件只落在 build/qoverlap/。
复用 build/c4sel_count.py 的 shim 逐族补丁（算术/Sort32/MrgSort/Gather/GatherMask/
CompareScalar/Cast 计数已原子化），再自己加 5 类"串行面"计数：

  UB 标量读/写 (GetValue/SetValue)、GM 标量读、SetFlag/WaitFlag、DataCopyPad 读/写
  （后两类是本炮唯一新增的插桩面：pads 是 MTE2/MTE3 描述符数，c4 的每格价全压在它上面）

内核侧（`RadiusGlobalCSR` 阶段 5）加 4 个锚点，量"每查询实际扫的点数"：
  A1 `if (qn <= 0) { continue; }`           -> cells / sum qn
  A2 `const int32_t al64 = (used + 63) & ~63;` -> sum al64 / 直方（池长 = 每查询扫的点数）
  A3 `const int32_t w = nb * as;`           -> 批数 / sum nb / sum(nb*al) / sum w / nb 直方

用法：python -X utf8 -B build/qoverlap/probe_qoverlap.py [包名]
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BUILD = os.path.join(ROOT, 'build')
sys.path.insert(0, os.path.join(BUILD, 'v2202_suite'))
sys.path.insert(0, BUILD)
_argv = list(sys.argv)
sys.argv = ['probe_qoverlap']          # 别让 c4sel_count 的模块级 argv 解析看到我们的参数
import c4sel_count as CS               # noqa: E402
sys.argv = _argv
import run_suite as RS                 # noqa: E402
ab = RS.ab

PKG = 'v2571-yub'
if len(_argv) > 1 and not _argv[1].startswith('-'):
    PKG = _argv[1]
BN = 40
OUT = os.path.join(BUILD, 'qoverlap', '_out')

MYDECL = '''
static long long g_qo_cells = 0, g_qo_qnsum = 0, g_qo_alsum = 0, g_qo_realsum = 0;
static long long g_qo_batch = 0, g_qo_bq = 0, g_qo_pairs = 0, g_qo_wsum = 0;
static long long g_qo_get = 0, g_qo_set = 0, g_qo_getgm = 0, g_qo_sf = 0, g_qo_wait = 0;
static thread_local long long g_qo_ph = 0;    /* 区域标记（线程私有）：0=序言/阶段1-4 1=格前置 2=批内距离链 3=批后 4=预取/池排 5=批尾 6=阶段6及以后 */
static long long g_qo_getp[8] = {0,0,0,0,0,0,0,0}, g_qo_setp[8] = {0,0,0,0,0,0,0,0};
static long long g_qo_pn[8] = {0,0,0,0,0,0,0,0};   /* 每个区域标记被执行多少次 */
static long long g_qo_dcpR = 0, g_qo_dcpRB = 0, g_qo_dcpW = 0, g_qo_dcpWB = 0;
static long long g_qo_h[13] = {0,0,0,0,0,0,0,0,0,0,0,0,0};
static long long g_qo_nbhist[8] = {0,0,0,0,0,0,0,0};
'''

DUMP5 = CS.DUMP4 + (
    '\nnamespace { struct QoDump { ~QoDump() {\n'
    '    fprintf(stderr, "QO cells=%lld qnsum=%lld alsum=%lld realsum=%lld batch=%lld bq=%lld '
    'pairs=%lld wsum=%lld get=%lld set=%lld getgm=%lld sf=%lld wait=%lld '
    'dcpR=%lld dcpRB=%lld dcpW=%lld dcpWB=%lld"\n'
    '            " h=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"\n'
    '            " nb=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"\n'
    '            " getp=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"\n'
    '            " setp=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"\n'
    '            " pn=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\\n",\n'
    '        g_qo_cells, g_qo_qnsum, g_qo_alsum, g_qo_realsum, g_qo_batch, g_qo_bq,\n'
    '        g_qo_pairs, g_qo_wsum, g_qo_get, g_qo_set, g_qo_getgm, g_qo_sf, g_qo_wait,\n'
    '        g_qo_dcpR, g_qo_dcpRB, g_qo_dcpW, g_qo_dcpWB,\n'
    '        g_qo_h[0], g_qo_h[1], g_qo_h[2], g_qo_h[3], g_qo_h[4], g_qo_h[5], g_qo_h[6],\n'
    '        g_qo_h[7], g_qo_h[8], g_qo_h[9], g_qo_h[10], g_qo_h[11], g_qo_h[12],\n'
    '        g_qo_nbhist[0], g_qo_nbhist[1], g_qo_nbhist[2], g_qo_nbhist[3],\n'
    '        g_qo_nbhist[4], g_qo_nbhist[5], g_qo_nbhist[6], g_qo_nbhist[7],\n'
    '        g_qo_getp[0], g_qo_getp[1], g_qo_getp[2], g_qo_getp[3],\n'
    '        g_qo_getp[4], g_qo_getp[5], g_qo_getp[6], g_qo_getp[7],\n'
    '        g_qo_setp[0], g_qo_setp[1], g_qo_setp[2], g_qo_setp[3],\n'
    '        g_qo_setp[4], g_qo_setp[5], g_qo_setp[6], g_qo_setp[7],\n'
    '        g_qo_pn[0], g_qo_pn[1], g_qo_pn[2], g_qo_pn[3],\n'
    '        g_qo_pn[4], g_qo_pn[5], g_qo_pn[6], g_qo_pn[7]);\n'    '} } g_qo_dump; }\n'
)

# ---- shim 侧：把还留在"裸 ++"上的串行面计数器改成原子 ----
SHIMP = [
    ('    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
     '    T GetValue(uint32_t i) const { ++g_n_get; '
     '__atomic_fetch_add(&g_qo_get, 1, __ATOMIC_RELAXED); '
     '__atomic_fetch_add(&g_qo_getp[g_qo_ph & 7], 1, __ATOMIC_RELAXED); return p[i]; }'),
    ('    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
     '    void SetValue(uint32_t i, T v) { ++g_n_set; '
     '__atomic_fetch_add(&g_qo_set, 1, __ATOMIC_RELAXED); '
     '__atomic_fetch_add(&g_qo_setp[g_qo_ph & 7], 1, __ATOMIC_RELAXED); p[i] = v; }'),
    ('    T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
     '    T GetValue(uint32_t i) const { ++g_n_get_gm; '
     '__atomic_fetch_add(&g_qo_getgm, 1, __ATOMIC_RELAXED); return p[i]; }'),
    ('template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }',
     'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; '
     '__atomic_fetch_add(&g_qo_sf, 1, __ATOMIC_RELAXED); }'),
    ('template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }',
     'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; '
     '__atomic_fetch_add(&g_qo_wait, 1, __ATOMIC_RELAXED); }'),
    # GM->UB 的 DataCopyPad（池装填 / 查询块）
    ('    (void)pp;\n    ++g_n_dc;',
     '    (void)pp;\n    ++g_n_dc;\n'
     '    __atomic_fetch_add(&g_qo_dcpR, 1, __ATOMIC_RELAXED);\n'
     '    __atomic_fetch_add(&g_qo_dcpRB, (long long)p.blockLen * (long long)p.blockCount, __ATOMIC_RELAXED);'),
    # UB->GM 的 DataCopyPad（逐查询 512 B 行落盘）
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
     'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    __atomic_fetch_add(&g_qo_dcpW, 1, __ATOMIC_RELAXED);\n'
     '    __atomic_fetch_add(&g_qo_dcpWB, (long long)p.blockLen * (long long)p.blockCount, __ATOMIC_RELAXED);\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);'),
]

# ---- 内核侧：阶段 5 的三个锚点（每个锚点在整个内核里恰好一次）----
KINJ = [
    ('        if (qn <= 0) { continue; }\n',
     '        if (qn <= 0) { continue; }\n'
     '        __atomic_fetch_add(&g_qo_cells, 1, __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_qo_qnsum, (long long)qn, __ATOMIC_RELAXED);\n'),
    ('        const int32_t al64 = (used + 63) & ~63;',
     '        g_qo_ph = 1; __atomic_fetch_add(&g_qo_pn[1], 1, __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_qo_alsum, (long long)((used + 63) & ~63), __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_qo_realsum, (long long)real, __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_qo_h[((((used + 63) & ~63) >> 6) < 12) ? ((((used + 63) & ~63) >> 6)) : 12], 1, __ATOMIC_RELAXED);\n'
     '        const int32_t al64 = (used + 63) & ~63;'),
    ('            if (pfHit) {',
     '            g_qo_ph = 4; __atomic_fetch_add(&g_qo_pn[4], 1, __ATOMIC_RELAXED);\n'
     '            if (pfHit) {'),
    ('                    if (spOK) {\n                        // ===== [v2091 · QBT]',
     '                    g_qo_ph = 5; __atomic_fetch_add(&g_qo_pn[5], 1, __ATOMIC_RELAXED);\n'
     '                    if (spOK) {\n                        // ===== [v2091 · QBT]'),
    ('                    const int32_t w = nb * as;\n',
     '                    const int32_t w = nb * as;\n'
     '                    g_qo_ph = 2; __atomic_fetch_add(&g_qo_pn[2], 1, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qo_batch, 1, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qo_bq, (long long)nb, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qo_pairs, (long long)nb * (long long)(int64_t)al, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qo_wsum, (long long)w, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_qo_nbhist[(nb > 7) ? 7 : (nb - 1)], 1, __ATOMIC_RELAXED);\n'),
    ('                }       // while (q < qm)\n',
     '                }       // while (q < qm)\n'
     '                g_qo_ph = 3; __atomic_fetch_add(&g_qo_pn[3], 1, __ATOMIC_RELAXED);\n'),
    ('    // [v2121 M2(a)]',
     '    g_qo_ph = 6; __atomic_fetch_add(&g_qo_pn[6], 1, __ATOMIC_RELAXED);\n'
     '    // [v2121 M2(a)]'),
]


def patch_shim():
    sb, st = CS.patch_shim()
    for old, new in SHIMP:
        n = sb.count(old)
        assert n == 1, 'SHIMP anchor %d: %r' % (n, old[:70])
        sb = sb.replace(old, new)
    return sb, st


def build_exe(pkg, sb, st):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    for old, new in KINJ:
        n = core.count(old)
        assert n == 1, 'KINJ %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/qoverlap/probe_qoverlap.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        CS.DECL4 + MYDECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP5,
    ]
    os.makedirs(OUT, exist_ok=True)
    tu = os.path.join(OUT, '_tu_qo_%s.cpp' % pkg)
    exe = os.path.join(OUT, '_qo_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-5000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


CASES = [
    # 判题 c4 形状（m=7585、k=64、n 落在 [16384,24576)）—— 本炮主用例
    ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, False),
    # 同一 CSR 臂的较小 c4 形状（对照：al64 均值是否随 m 变）
    ('c4c-n16385-m512-k64-f32', 16385, 512, 2, 64, 6.0, 'f32', 0, False),
]


def parse_qo(err):
    q, s = {}, {}
    for ln in (err or '').split('\n'):
        if ln.startswith('QO '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) != 2:
                    continue
                elif kv[0] in ('h', 'nb', 'getp', 'setp', 'pn'):
                    q[kv[0]] = [int(x) for x in kv[1].split(',')]
                else:
                    q[kv[0]] = int(kv[1])
        elif ln.startswith('CSEL '):
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if len(kv) != 2:
                    continue
                if kv[0] == 'fam':
                    for i2, v2 in enumerate(kv[1].split(',')):
                        s['fam:' + CS.FAM[i2]] = int(v2)
                else:
                    s[kv[0]] = int(kv[1])
        elif ln.startswith('LANE '):
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    s['lane:' + kv[0]] = int(kv[1])
    return q, s


def main():
    sb, st = patch_shim()
    exe = build_exe(PKG, sb, st)
    for (nm, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'qo_%s.txt' % nm)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-28s CRASH %s' % (nm, (err or '')[-300:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        stt = RS.parse_all(err)
        q, s = parse_qo(err)
        ncore = float(BN)
        mq = float(m)
        print('=' * 108)
        print('%-26s bn=%d  %s %s' % (nm, BN, 'PASS' if ok else 'FAIL', msg + (' ' + det if det else '')))
        print('  --- 每核阶段5 结构（40 核实测总和 / 40）---')
        cells = q.get('cells', 0)
        qsum = q.get('qnsum', 0)
        als = q.get('alsum', 0)
        rls = q.get('realsum', 0)
        print('  cells=%-6d (%.2f/核)  Σqn=%-6d  == m? %s   查询/格=%.2f'
              % (cells, cells / ncore, qsum, 'YES' if qsum == m else 'NO(%d)' % qsum,
                 qsum / float(cells or 1)))
        print('  Σal64=%-8d  均值 al64=%.1f  (= 每查询扫的点数)   Σreal=%-8d  均值 real=%.1f'
              % (als, als / float(cells or 1), rls, rls / float(cells or 1)))
        print('  al64 直方(64 一档)=' + ' '.join('%d:%d' % ((i + 1) * 64, v)
                                              for i, v in enumerate(q.get('h', [])) if v))
        print('  --- 每查询摊到的点数 / 车道数 ---')
        pairs = q.get('pairs', 0)
        print('  批数=%-6d  每核 %.2f 批   Σnb=%-6d   批宽 nb 直方='
              % (q.get('batch', 0), q.get('batch', 0) / ncore, q.get('bq', 0))
              + ' '.join('%d:%d' % (i + 1, v) for i, v in enumerate(q.get('nb', [])) if v))
        print('  Σ(nb*al)=%-9d  => 每查询 %.1f 点, 每(查询,点)对 %.1f 个维度 => %.1f (点,维) 对/查询'
              % (pairs, pairs / mq, float(d), pairs * d / mq))
        lane = s.get('lane:total', 0)
        print('  Σlane=%-10d  => 每查询 %.0f lane（含 Sort/Gather/GatherMask/Cast）' % (lane, lane / mq))
        print('  族计数=' + ' '.join('%s:%d' % (k2, v) for k2, v in sorted(s.items())
                                   if k2.startswith('fam:')))
        for k2 in ('gath', 'cmp', 'gmsk', 's32', 's32rep', 'mrg', 'mrgpairs', 'castf', 'casth', 'bar',
                   'get', 'set', 'getgm', 'sf', 'wait', 'dcpR', 'dcpRB', 'dcpW', 'dcpWB'):
            if k2 in s or k2 in q:
                v = q.get(k2, s.get(k2, 0))
                print('  %-8s %-10d /核 %-8.1f /查询 %-8.2f' % (k2, v, v / ncore, v / mq))
        gp, spp = q.get('getp', [0] * 8), q.get('setp', [0] * 8)
        pn = q.get('pn', [0] * 8)
        if any(pn):
            print('  区域进入次数 pn=%s  (=0:%d 1:%d 2:%d 3:%d 4:%d 5:%d 6:%d)' %
                  (pn, pn[0], pn[1], pn[2], pn[3], pn[4], pn[5], pn[6]))
        if gp[1] or spp[1]:
            print('  UB 标量访问按区域（0=序言/阶段1-4 1=格前置 2=批内 3=批后 4=预取消费 5=spOK前置）')
            tot = float(max(1, sum(gp)))
            print('    get : ' + ' '.join('%d:%d(%.0f%%)' % (i, v, 100.0 * v / tot)
                                          for i, v in enumerate(gp) if v))
            tot = float(max(1, sum(spp)))
            print('    set : ' + ' '.join('%d:%d(%.0f%%)' % (i, v, 100.0 * v / tot)
                                          for i, v in enumerate(spp) if v))
        print('  --- 排序链/SORT 行 ---')
        print('  ' + '  '.join('%s=%d' % (k2, v) for k2, v in sorted(stt.items())))


if __name__ == '__main__':
    main()
