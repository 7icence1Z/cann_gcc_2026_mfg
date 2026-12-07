# -*- coding: utf-8 -*-
"""c5gate_probe —— `v2402-c5cells` 的「候选表空间四分」闸门读数（**只读仪表**）。

量的是 `RadiusCellExact4<DD>`（L2080）这道闸：
    `if (DD != 3 || nq < 12 || used < 256 || used > u.slab) { return false; }`
① 调用次数 / 闸开次数 / 闸关次数；四个子条件**各自**被违反多少次（独立求值，不短路）；
② 每次调用的 `nq` 分布；③ 每次调用的 `used` 分布 + `u.slab` 的值；
④ 闸开之后内部失败的点（退化 / 空桶 / 容量）；⑤ `RadiusCellExactFast` 总调用 = 四分 + 回退；
⑥ **每核 `ok=0/1` 计数 + `Σnq == m`**（AGENTS §9 ⑳，判题拓扑 `bn=40`）。

纪律：
  * **只读**：`ops/radius/**` 一个字节不改；插桩只在内存字符串上做，产物落 `build/v2202_suite/_out/`。
  * 计数一律 `__atomic_fetch_add`（40 核伪并发），**只报条数/分布，绝不把计数换算成 µs**。
  * 无 `PRINTF` / `getenv`。
  * `--close`：把调用点 `if (!RadiusCellExact4(...))` 换成 `if (true)`（**只在内存里**），
    得到"父路原样"的 A/B 对照 —— 用来判定输出 DIFF 是不是这个机制造成的。

用法：
  python -X utf8 -B build/c5gate_probe.py                    # v2402-c5cells，bn=40 与 bn=1 各一遍
  python -X utf8 -B build/c5gate_probe.py --bn=40            # 只跑判题拓扑
  python -X utf8 -B build/c5gate_probe.py --close            # 强制关闸（父路对照）
  python -X utf8 -B build/c5gate_probe.py --dens20           # 追加 c5 判题密度档（r=20 ⇒ h≈30）
"""
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402  （只用 GXX/DRV/SIM/case_of/run/cmp_gold，不跑它的 main）

ab = RS.ab

_argv = sys.argv[1:]
PKG = ([a for a in _argv if not a.startswith('-')] or ['v2402-c5cells'])[0]
CLOSE = '--close' in _argv
FIX = '--fix' in _argv          # 试验性: 给 ExactFast 的 ys 读加"段基址"(只在内存里)
ONLY = ''
for _a in _argv:
    if _a.startswith('--only='):
        ONLY = _a.split('=', 1)[1]
DENS20 = '--dens20' in _argv
BNS = [40]
for _a in _argv:
    if _a.startswith('--bn='):
        BNS = [int(x) for x in _a.split('=', 1)[1].split(',')]

# ---------------------------------------------------------------- 计数器声明
DECLX = RS.DECL + (
    'static long long g_c5g_arm = 0;        // 进入 cells 臂次数（= 分到「按格扫点」的核数）\n'
    'static long long g_c5g_n = -1, g_c5g_m = -1;   // args 里的 n / m（-1 = 从未进入 cells 臂）\n'
    'static long long g_c5g_slab = -1;      // u.slab 的实测值\n'
    'static long long g_c5g_e4 = 0;         // RadiusCellExact4 调用次数（= 闸被求值次数）\n'
    'static long long g_c5g_pass = 0;       // 闸开\n'
    'static long long g_c5g_fail = 0;       // 闸关\n'
    'static long long g_c5g_ok = 0;         // 闸开后完整走完四分\n'
    'static long long g_c5g_c[4] = {0,0,0,0};   // 四个子条件各自被违反的次数\n'
    'static long long g_c5g_in[4] = {0,0,0,0};  // 闸内失败: 0=退化轴 1=nz<3 2=空桶 3=超容量\n'
    'static long long g_c5g_fast = 0;       // RadiusCellExactFast 入口总次数\n'
    'static long long g_c5g_fast4 = 0;      // 其中由四分段的四次调用\n'
    'static long long g_c5g_fastfb = 0;     // 其中由单表回退\n'
    'static long long g_c5g_segsum = 0;     // Σ(四分段每次 ExactFast 的 used = cnt4[k])\n'
    'static long long g_c5g_ufull = 0;      // Σ(闸开时的整表 used)\n'
    'static long long g_c5g_nqsum = 0;      // Σ(每次调用的 nq)\n'
    'static long long g_c5g_grp = 0;        // RadiusCellGroup 调用次数\n'
    'static long long g_c5g_grpnq = 0;      // Σ(每组的 nq) —— 应 == m\n'
    'static long long g_c5g_slot = 0;\n'
    'static long long g_c5g_snq[4096]; static long long g_c5g_sused[4096];\n'
    'static long long g_c5g_sbid[4096]; static long long g_c5g_sok[4096];\n'
    'static long long g_c5g_bc[64] = {0};   // 每核: 调用数\n'
    'static long long g_c5g_bp[64] = {0};   // 每核: 闸开次数\n'
    'static long long g_c5g_bo[64] = {0};   // 每核: 走完四分次数\n'
    'static long long g_c5g_bnq[64] = {0};  // 每核: Σ组 nq\n'
    'static long long g_c5g_bg[64] = {0};   // 每核: 组数\n'
    'static thread_local long long g_c5g_yb = 0;  // [--fix] ExactFast 读 u.ys 的段基址\n'
)

DUMPX = (
    '\nnamespace { struct C5GateDump { ~C5GateDump() {\n'
    '    fprintf(stderr, "ARM calls=%lld n=%lld m=%lld slab=%lld\\n",\n'
    '        g_c5g_arm, g_c5g_n, g_c5g_m, g_c5g_slab);\n'
    '    fprintf(stderr, "E4 calls=%lld pass=%lld fail=%lld ok=%lld nqsum=%lld\\n",\n'
    '        g_c5g_e4, g_c5g_pass, g_c5g_fail, g_c5g_ok, g_c5g_nqsum);\n'
    '    fprintf(stderr, "E4C dd=%lld nqlt12=%lld usedlt256=%lld usedgtslab=%lld\\n",\n'
    '        g_c5g_c[0], g_c5g_c[1], g_c5g_c[2], g_c5g_c[3]);\n'
    '    fprintf(stderr, "E4IN deg=%lld nz=%lld empty=%lld cap=%lld\\n",\n'
    '        g_c5g_in[0], g_c5g_in[1], g_c5g_in[2], g_c5g_in[3]);\n'
    '    fprintf(stderr, "FAST entry=%lld from4=%lld fb=%lld\\n",\n'
    '        g_c5g_fast, g_c5g_fast4, g_c5g_fastfb);\n'
    '    fprintf(stderr, "SEG sum=%lld ufull=%lld\\n", g_c5g_segsum, g_c5g_ufull);\n'
    '    fprintf(stderr, "GRP calls=%lld nq=%lld\\n", g_c5g_grp, g_c5g_grpnq);\n'
    '    { long long ns = g_c5g_slot < 4096 ? g_c5g_slot : 4096;\n'
    '      for (long long i = 0; i < ns; ++i) {\n'
    '          fprintf(stderr, "S nq=%lld used=%lld bid=%lld ok=%lld\\n",\n'
    '              g_c5g_snq[i], g_c5g_sused[i], g_c5g_sbid[i], g_c5g_sok[i]); }\n'
    '    for (int b = 0; b < 64; ++b) {\n'
    '        if (g_c5g_bc[b] || g_c5g_bg[b]) {\n'
    '            fprintf(stderr, "B bid=%d calls=%lld pass=%lld ok=%lld grp=%lld nq=%lld\\n",\n'
    '                b, g_c5g_bc[b], g_c5g_bp[b], g_c5g_bo[b], g_c5g_bg[b], g_c5g_bnq[b]); } }\n'
    '} } } g_c5g_dump; }\n'
)


def _cnt(var, expr='1LL'):
    return '__atomic_fetch_add(&%s, (long long)(%s), __ATOMIC_RELAXED); ' % (var, expr)


def _bid(prefix):
    return ('{ long long _b = (long long)a.bid; if (_b >= 0 && _b < 64) { '
            '__atomic_fetch_add(&%s[_b], 1LL, __ATOMIC_RELAXED); } } ' % prefix)


# 0) gate 求值点（四个子条件独立求值，不短路）
_GATE_OLD = '    if (DD != 3 || nq < 12 || used < 256 || used > u.slab) { return false; }'
_GATE_NEW = (
    '    long long _e4s = (long long)__atomic_fetch_add(&g_c5g_slot, 1LL, __ATOMIC_RELAXED);\n'
    '    const bool _e4c0 = (DD != 3), _e4c1 = (nq < 12), _e4c2 = (used < 256), _e4c3 = (used > u.slab);\n'
    '    ' + _cnt('g_c5g_e4') + _cnt('g_c5g_nqsum', 'nq') + _bid('g_c5g_bc') +
    '__atomic_store_n(&g_c5g_slab, (long long)u.slab, __ATOMIC_RELAXED);\n'
    '    __atomic_store_n(&g_c5g_n, (long long)a.n, __ATOMIC_RELAXED);\n'
    '    __atomic_store_n(&g_c5g_m, (long long)a.m, __ATOMIC_RELAXED);\n'
    '    if (_e4c0) { ' + _cnt('g_c5g_c[0]') + '}\n'
    '    if (_e4c1) { ' + _cnt('g_c5g_c[1]') + '}\n'
    '    if (_e4c2) { ' + _cnt('g_c5g_c[2]') + '}\n'
    '    if (_e4c3) { ' + _cnt('g_c5g_c[3]') + '}\n'
    '    if (_e4s >= 0 && _e4s < 4096) { g_c5g_snq[_e4s] = (long long)nq; g_c5g_sused[_e4s] = (long long)used;'
    ' g_c5g_sbid[_e4s] = (long long)a.bid; g_c5g_sok[_e4s] = 0; }\n'
    '    if (_e4c0 || _e4c1 || _e4c2 || _e4c3) { ' + _cnt('g_c5g_fail') + 'return false; }\n'
    '    ' + _cnt('g_c5g_pass') + _cnt('g_c5g_ufull', 'used') + _bid('g_c5g_bp') + '\n'
)

# 1) 闸开成功后：四分段的四次 ExactFast + 成功标记
_OK_OLD = (
    '        RadiusCellExactFast<DD>(a, u, epoch, first+qs4[k], qn4[k], cnt4[k], off4[k]);\n'
    '    }\n'
    '    return true;\n'
    '}\n'
)
_OK_NEW = (
    '        RadiusCellExactFast<DD>(a, u, epoch, first+qs4[k], qn4[k], cnt4[k], off4[k]);\n'
    '        ' + _cnt('g_c5g_segsum', 'cnt4[k]') + _cnt('g_c5g_fast4') + '\n'
    '    }\n'
    '    if (_e4s >= 0 && _e4s < 4096) { g_c5g_sok[_e4s] = 1; }\n'
    '    ' + _cnt('g_c5g_ok') + _bid('g_c5g_bo') + '\n'
    '    return true;\n'
    '}\n'
)

INJX = [
    # cells 臂入口：n / m（-1 = 该核从未进 cells 臂）
    ('const int nc = (a.n > 32768) ? 40 : 80;',
     _cnt('g_c5g_arm') +
     '__atomic_store_n(&g_c5g_n, (long long)a.n, __ATOMIC_RELAXED); '
     '__atomic_store_n(&g_c5g_m, (long long)a.m, __ATOMIC_RELAXED); '
     'const int nc = (a.n > 32768) ? 40 : 80;', 1),
    # 每组的 nq 与组数（Σnq 应 == m）
    ('    float lo[3]={}, hi[3]={};\n    for (int q=0; q<nq; ++q) {',
     '    ' + _cnt('g_c5g_grp') + _cnt('g_c5g_grpnq', 'nq') + _bid('g_c5g_bg') +
     '{ long long _b = (long long)a.bid; if (_b >= 0 && _b < 64) { '
     '__atomic_fetch_add(&g_c5g_bnq[_b], (long long)(nq), __ATOMIC_RELAXED); } }\n'
     '    float lo[3]={}, hi[3]={};\n    for (int q=0; q<nq; ++q) {', 1),
    # 闸
    (_GATE_OLD, _GATE_NEW, 1),
    # 闸内四个 return false
    ('    if (!(mx[A] > mn[A]) || !(mx[B] > mn[B])) { return false; }',
     '    if (!(mx[A] > mn[A]) || !(mx[B] > mn[B])) { ' + _cnt('g_c5g_in[0]') + 'return false; }', 1),
    ('    if (nz < 3) { return false; }',
     '    if (nz < 3) { ' + _cnt('g_c5g_in[1]') + 'return false; }', 1),
    ('        if (cnt4[k] <= 0) { return false; }',
     '        if (cnt4[k] <= 0) { ' + _cnt('g_c5g_in[2]') + 'return false; }', 1),
    ('    if (tot > u.capacity) { return false; }',
     '    if (tot > u.capacity) { ' + _cnt('g_c5g_in[3]') + 'return false; }', 1),
    # 成功出口
    (_OK_OLD, _OK_NEW, 1),
    # ExactFast 入口 = 总次数
    ('int first, int nq, int used, int cbase) {\n    const int al = (used+63)&~63;',
     'int first, int nq, int used, int cbase) {\n    ' + _cnt('g_c5g_fast') +
     'const int al = (used+63)&~63;', 1),
    # 单表回退
    ('                    RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,0);',
     '                    ' + _cnt('g_c5g_fastfb') +
     'RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,0);', 1),
]


def build_exe(pkg, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ 锚点 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    for old, new, want in INJX:
        n = core.count(old)
        assert n == want, '%s: 锚点命中 %d 次（期望 %d）: %s' % (pkg, n, want, old[:70])
        core = core.replace(old, new)
    if CLOSE:
        old = '                if (!RadiusCellExact4<DD>(a,u,epoch,first,nq,used)) {'
        assert core.count(old) == 1, 'CLOSE 锚点 %d 次' % core.count(old)
        core = core.replace(old, '                if (true) {')
    if FIX:
        # (a) 两个 u.ys 读加段基址
        for old, new in [
            ('u.ys.GetValue(d * 512 + qa + t)',
             'u.ys.GetValue(d * 512 + (int)g_c5g_yb + qa + t)'),
            ('u.ys.GetValue(d*512+q0+qq)',
             'u.ys.GetValue(d*512+(int)g_c5g_yb+q0+qq)'),
        ]:
            assert core.count(old) == 1, 'FIX ys 锚点 %d 次: %s' % (core.count(old), old)
            core = core.replace(old, new)
        # (b) 四分段调用前设段基址
        old = '        RadiusCellExactFast<DD>(a, u, epoch, first+qs4[k], qn4[k], cnt4[k], off4[k]);'
        assert core.count(old) == 1
        core = core.replace(old, '        g_c5g_yb = (long long)qs4[k];\n' + old)
        # (c) 单表回退把基址归零
        old = 'RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,0);'
        assert core.count(old) == 1
        core = core.replace(old, 'g_c5g_yb = 0; ' + old)
    parts = [
        '// auto (build/c5gate_probe.py)  pkg=%s  close=%d' % (pkg, int(CLOSE)),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECLX, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMPX,
    ]
    sfx = ('_close' if CLOSE else '') + ('_fix' if FIX else '')
    tu = os.path.join(RS.OUTD, '_tu_c5gate_%s%s%s.cpp' % (pkg, tag, sfx))
    exe = os.path.join(RS.OUTD, '_c5gate_%s%s%s.exe' % (pkg, tag, sfx))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-6000:])
        raise SystemExit('compile failed: %s' % pkg)
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


# name, n, m, d, k, r, dtype, half
CASES = [
    ('c5-n57344-m1515-d3-k64-f16', 57344, 1515, 3, 64, 6.0, 'f16', 400),
    ('c5-n57344-m5100-d3-k64-f16', 57344, 5100, 3, 64, 6.0, 'f16', 400),
]
if DENS20:
    CASES += [
        ('c5-n57344-m1515-d3-k64-f16-r20', 57344, 1515, 3, 64, 20.0, 'f16', 400),
        ('c5-n57344-m5100-d3-k64-f16-r20', 57344, 5100, 3, 64, 20.0, 'f16', 400),
    ]


def pct(xs, q):
    if not xs:
        return -1
    ys = sorted(xs)
    i = int(round((len(ys) - 1) * q))
    return ys[max(0, min(len(ys) - 1, i))]


def parse(err):
    d = {'S': [], 'B': []}
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln:
            continue
        tag, rest = ln.split(' ', 1) if ' ' in ln else (ln, '')
        kv = {}
        for it in rest.split():
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    kv[k] = int(v)
                except ValueError:
                    kv[k] = v
        if tag in ('ARM', 'E4', 'E4C', 'E4IN', 'FAST', 'GRP', 'SEG'):
            d[tag] = kv
        elif tag in ('S', 'B'):
            d[tag].append(kv)
    return d


def main():
    exe = build_exe(PKG)
    print('=' * 112)
    print('PKG = %s   BNS = %s   close=%d  fix=%d' % (PKG, BNS, int(CLOSE), int(FIX)))
    print('=' * 112)
    for (nm, n, m, d, k, r, dt, hf) in CASES:
        if ONLY and ONLY not in nm:
            continue
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                            seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7, same=False, half=hf)
        for bn in BNS:
            out = os.path.join(RS.OUTD, '_c5gate_out_%d.bin' % os.getpid())
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                verdict = 'CRASH'
                print('  [stderr] ' + (err or '')[-2500:].replace('\n', ' | '))
            else:
                _r = RS.cmp_gold(raw, c)
                verdict = _r[1] + (('  |  ' + _r[2]) if _r[2] else '')
            g = parse(err)
            arm = g.get('ARM', {})
            e4 = g.get('E4', {})
            cc = g.get('E4C', {})
            ii = g.get('E4IN', {})
            ff = g.get('FAST', {})
            gr = g.get('GRP', {})
            S = g.get('S', [])
            B = g.get('B', [])
            print('-' * 112)
            print('%-34s bn=%-3d  verdict=%-10s' % (nm, bn, verdict))
            print('  [入臂] cells臂=%d  n=%s  m=%s  u.slab=%s' % (
                arm.get('calls', 0), arm.get('n', -1), arm.get('m', -1), arm.get('slab', -1)))
            print('  [闸]   求值=%d 开=%d 关=%d 走完=%d  Σnq=%d' % (
                e4.get('calls', 0), e4.get('pass', 0), e4.get('fail', 0),
                e4.get('ok', 0), e4.get('nqsum', 0)))
            print('  [四子条件/违反次数] DD!=3=%d  nq<12=%d  used<256=%d  used>slab=%d' % (
                cc.get('dd', 0), cc.get('nqlt12', 0), cc.get('usedlt256', 0), cc.get('usedgtslab', 0)))
            print('  [闸内失败] 退化轴=%d  nz<3=%d  空桶=%d  超容量=%d' % (
                ii.get('deg', 0), ii.get('nz', 0), ii.get('empty', 0), ii.get('cap', 0)))
            print('  [ExactFast] 入口总=%d  四分=%d  回退=%d   自洽(入口==四分+回退)=%s' % (
                ff.get('entry', 0), ff.get('from4', 0), ff.get('fb', 0),
                'OK' if ff.get('entry', 0) == ff.get('from4', 0) + ff.get('fb', 0) else 'MISMATCH'))
            print('  [组] 调用=%d  Σnq=%d   m=%s   Σnq==m: %s' % (
                gr.get('calls', 0), gr.get('nq', 0), arm.get('m', -1),
                'OK' if gr.get('nq', 0) == arm.get('m', -2) else 'MISMATCH'))
            sg = g.get('SEG', {})
            if sg.get('ufull', 0) > 0:
                print('  [分段候选] Σcnt4=%d  Σ整表used=%d  工作量比≈Σcnt4/(4Σused)=%.3f' % (
                    sg.get('sum', 0), sg.get('ufull', 0),
                    sg.get('sum', 0) / (4.0 * sg.get('ufull', 1))))
            if S:
                nqs = [x['nq'] for x in S]
                uss = [x['used'] for x in S]
                print('  [nq/次] n=%d min=%d p50=%d p95=%d max=%d mean=%.2f' % (
                    len(nqs), min(nqs), pct(nqs, 0.5), pct(nqs, 0.95), max(nqs),
                    sum(nqs) / float(len(nqs))))
                print('  [used/次] n=%d min=%d p50=%d p95=%d max=%d mean=%.2f  slab=%s' % (
                    len(uss), min(uss), pct(uss, 0.5), pct(uss, 0.95), max(uss),
                    sum(uss) / float(len(uss)), arm.get('slab', -1)))
                print('  [逐次] ' + ' '.join(
                    'bid%d(nq%d,u%d,%s)' % (x['bid'], x['nq'], x['used'],
                                            'ok' if x['ok'] else 'fb') for x in S))
            if B:
                n_ok = sum(1 for x in B if x['ok'] > 0)
                n_pass = sum(1 for x in B if x['pass'] > 0)
                print('  [每核] 有调用的核=%d  闸开过的核=%d  走完的核=%d  ok=1:%d  ok=0:%d' % (
                    len(B), n_pass, n_ok, n_ok, len(B) - n_ok))
                print('  [每核明细] ' + ' '.join(
                    '%d:%d/%d/%d' % (x['bid'], x['calls'], x['pass'], x['ok']) for x in B))
            print('')
    try:
        os.remove(os.path.join(RS.OUTD, '_c5gate_out_%d.bin' % os.getpid()))
    except OSError:
        pass


if __name__ == '__main__':
    main()
