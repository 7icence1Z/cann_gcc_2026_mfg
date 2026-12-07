# -*- coding: utf-8 -*-
"""c6k32_probe：把 c6 的 `!spOK` 臂按**向量原语**逐条记账（每核 + 全体）。

目的：`v2388-c6k32` 要压的是"每核向量指令条数"，所以必须先知道 c6 那 841 条是什么。
只读 + 只计数，不改任何既有包与既有 build/ 脚本。
用法：python -X utf8 -B build/c6k32_probe.py [包名]
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

C6OUT = os.path.join(ROOT, 'build', 'c6k32_out')   # 私有输出目录：_out 是多 agent 共享区，会被并发清掉
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

# ---- 计数器：0..N 求和型，P 前缀是"按核"数组（bid）----
_CNT = ('g_c_q', 'g_c_adds', 'g_c_mul', 'g_c_add', 'g_c_cmp', 'g_c_dup',
        'g_c_gmask', 'g_c_cast', 'g_c_muls', 'g_c_gather', 'g_c_row',
        'g_c_pkt', 'g_c_nspok', 'g_c_nqarm', 'g_c_nscal', 'g_c_nhsum', 'g_c_k32', 'g_c_drain', 'g_c_drain1')
DECL5 = RS.DECL + ''.join('static long long %s = 0;\n' % n for n in _CNT)

DUMP5 = RS.DUMP + (
    '\nnamespace { struct C6Dump { ~C6Dump() {\n'
    '    fprintf(stderr, "C6V q=%lld adds=%lld mul=%lld add=%lld cmp=%lld dup=%lld '
    'gmask=%lld cast=%lld muls=%lld gather=%lld row=%lld pkt=%lld nspok=%lld '
    'qarm=%lld scal=%lld nhsum=%lld k32=%lld drain=%lld drain1=%lld\\n",\n'
    '        g_c_q, g_c_adds, g_c_mul, g_c_add, g_c_cmp, g_c_dup, g_c_gmask, g_c_cast,\n'
    '        g_c_muls, g_c_gather, g_c_row, g_c_pkt, g_c_nspok, g_c_nqarm, g_c_nscal,\n'
    '        g_c_nhsum, g_c_k32, g_c_drain, g_c_drain1);\n'
    '} } g_c6_dump; }\n')

_ADD = ('++g_c_adds;', '__x')

INJ5 = RS.INJ + [
    # 每批入口（含 spOK / 非 spOK 两臂）
    ('const int32_t w = nb * as;',
     '__atomic_fetch_add(&g_c_mul, 1, __ATOMIC_RELAXED);   // 批计数占位\n'
     '                    const int32_t w = nb * as;'),
    # 逐查询距离 `Adds`（每 d 每 ts 一条）
    ('Adds(tgt[ts * as], src, -y, al);',
     '__atomic_fetch_add(&g_c_adds, 1, __ATOMIC_RELAXED);\n'
     '                            Adds(tgt[ts * as], src, -y, al);'),
    ('Mul(tgt, tgt, tgt, (uint32_t)w);',
     '__atomic_fetch_add(&g_c_mul, 1, __ATOMIC_RELAXED);\n'
     '                        Mul(tgt, tgt, tgt, (uint32_t)w);'),
    ('if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }',
     'if (d) { __atomic_fetch_add(&g_c_add, 1, __ATOMIC_RELAXED);'
     ' Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }'),
    ('CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);',
     '__atomic_fetch_add(&g_c_cmp, 1, __ATOMIC_RELAXED);\n'
     '                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);'),
    ('                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n'
     '                    PipeBarrier<PIPE_V>();\n'
     '                    if (spOK) {',
     '__atomic_fetch_add(&g_c_dup, 1, __ATOMIC_RELAXED);\n'
     '                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n'
     '                    PipeBarrier<PIPE_V>();\n'
     '                    if (spOK) {'),
    # spOK 臂与 !spOK 臂各一条 GatherMask
    ('GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),',
     '__atomic_fetch_add(&g_c_gmask, 1, __ATOMIC_RELAXED);\n'
     '                            GatherMask(ddI[(uint32_t)(tq * as)],'
     ' u.ppj.template ReinterpretCast<int32_t>(),'),
    ('GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),',
     '__atomic_fetch_add(&g_c_gmask, 1, __ATOMIC_RELAXED);\n'
     '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),'),
    # 逐查询计数 + 臂归属（非 spOK 臂的 `nhx` 处）
    ('const int32_t nhx = (int32_t)nh;',
     'const int32_t nhx = (int32_t)nh;\n'
     '                    __atomic_fetch_add(&g_c_q, 1, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_c_nhsum, (long long)nhx, __ATOMIC_RELAXED);\n'
     '                    if (qsArm && (nhx > 0) && (nhx <= 96)) {'
     ' __atomic_fetch_add(&g_c_nqarm, 1, __ATOMIC_RELAXED); }'
     ' else { __atomic_fetch_add(&g_c_nscal, 1, __ATOMIC_RELAXED); }'),
    ('const int32_t nhx = (int32_t)nhv[tq];',
     'const int32_t nhx = (int32_t)nhv[tq];\n'
     '                            __atomic_fetch_add(&g_c_nspok, 1, __ATOMIC_RELAXED);'),
    # 逐查询行写（kW staging 回读 / !kW 直写）
    ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],',
     '__atomic_fetch_add(&g_c_row, 1, __ATOMIC_RELAXED);\n'
     '                            DataCopyPad(gST[(uint32_t)(qi * rst)],'
     ' u.row32[(uint32_t)(tq * kk8)],'),
    # 每格（packet）计数
    ('        if (qn <= 0) { continue; }',
     '        if (qn <= 0) { continue; }\n'
     '        __atomic_fetch_add(&g_c_pkt, 1, __ATOMIC_RELAXED);'),
    # [v2388] 新臂触发闸：只在 v2388-c6k32 里存在 ⇒ 允许"锚点缺席"（基线包照跑）
    ('                               true, al, {1, 1, 0, 0}, nh);'
     '\n                    PipeBarrier<PIPE_ALL>();',
     '                               true, al, {1, 1, 0, 0}, nh);'
     '\n                    PipeBarrier<PIPE_ALL>();'
     '\n                    __atomic_fetch_add(&g_c_drain, 1, __ATOMIC_RELAXED);'),
    ('                    if (k32) {',
     '                    if (k32) { __atomic_fetch_add(&g_c_k32, (long long)nb, __ATOMIC_RELAXED);',
     1),
    ('                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S\n',
     '                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S\n'
     '                        __atomic_fetch_add(&g_c_drain1, 1, __ATOMIC_RELAXED);\n', 1),
]

CASES = [
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 6.0, 'f32', 0, False),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 6.0, 'f32', 0, False),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for it in INJ5:
        old, new = it[0], it[1]
        opt = (len(it) > 2)
        n = core.count(old)
        if opt and n == 0:
            continue          # 基线包没有这一段 ⇒ 该计数器恒 0
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c6k32_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL5, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP5,
    ]
    tag = '_c6p_' + pkg
    tu = os.path.join(C6OUT, '_tu%s.cpp' % tag)
    exe = os.path.join(C6OUT, '_%s.exe' % tag)
    os.makedirs(C6OUT, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


KEY = ['q', 'adds', 'mul', 'add', 'cmp', 'dup', 'gmask', 'cast',
       'muls', 'gather', 'row', 'pkt', 'nspok', 'qarm', 'scal', 'nhsum', 'k32', 'drain', 'drain1']


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 120)
    print('[c6k32_probe] %s   bn=%d   编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 120)
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(C6OUT, 'c6p_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-26s CRASH %s' % (name, (err or '')[-140:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C6V '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2 and kv[0] in KEY:
                        st[kv[0]] = int(kv[1])
        print('%-26s %s   m=%d  k=%d  n=%d' % (name, 'PASS' if ok else 'FAIL', m, k, n))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        q = st.get('q', 0)
        nq = st.get('k32', 0) + st.get('nspok', 0)
        print('   [v2388] k32 新臂命中查询=%-6d (占 %5.1f%%)   V→S 排空: 老臂点=%-6d(%.3f/查询)  新臂点=%-6d(%.3f/批)'
              % (st.get('k32', 0), (100.0 * st.get('k32', 0) / nq if nq else 0.0),
                 st.get('drain', 0), (st.get('drain', 0) / q if q else 0.0),
                 st.get('drain1', 0), (st.get('drain1', 0) / st.get('pkt', 1))))
        print('   包络: packets=%-5d  q(非spOK查询)=%-6d  spOK查询=%-5d  qsArm=%-5d  纯标量=%-6d  nhsum=%-6d'
              % (st.get('pkt', 0), q, st.get('nspok', 0), st.get('qarm', 0), st.get('scal', 0), st.get('nhsum', 0)))
        print('   向量原语(全体/40核): adds=%-6d mul=%-6d add=%-5d cmp=%-5d dup=%-5d gmask=%-6d'
              ' cast=%-5d muls=%-5d gather=%-5d row=%-5d'
              % (st.get('adds', 0), st.get('mul', 0), st.get('add', 0), st.get('cmp', 0),
                 st.get('dup', 0), st.get('gmask', 0), st.get('cast', 0), st.get('muls', 0),
                 st.get('gather', 0), st.get('row', 0)))
        tot = sum(st.get(x, 0) for x in ('adds', 'mul', 'add', 'cmp', 'dup', 'gmask',
                                         'cast', 'muls', 'gather'))
        print('   记账和=%-6d (每核 %-7.1f)   每查询向量指令 %-6.3f   每查询 add=%-6.3f gmask=%-6.3f'
              % (tot, tot / 40.0, (tot / q if q else 0), (st.get('adds', 0) / q if q else 0),
                 (st.get('gmask', 0) / q if q else 0)))
    print('-' * 120)


if __name__ == '__main__':
    main()
