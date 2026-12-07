# -*- coding: utf-8 -*-
"""cellrow 的插桩诊断台（只写 build/cb01/cellrow/，不改 build/ 既有脚本）。

做的事：读 `ops/radius/<pkg>/op_kernel/radius.cpp` 的 CORE 段 → 打**文本级**补丁（插桩或改语义）
→ 用 `build/research/2dtile` 的 shim/drv 整文件编译 → 跑 cells 的 8 个用例之一 → 打计数器。

用法:
  python -X utf8 -B build/cb01/cellrow/dbg2.py <pkg> <用例下标...> [--patch=名字,名字] [--nopatch]
  python -X utf8 -B build/cb01/cellrow/dbg2.py <pkg> 5 6 7 --patch=instr
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_dbg')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440, 5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]

# ---- 计数器注入块：放在 shim 之后、core 之前 ----
COUNTERS = r'''
static long long g_cr[24];
static int g_core = 0;
static long long g_pc[64][4];   // [core][0]=fast_dma [1]=groups [2]=queries [3]=scalar_ev
static const char *g_cr_name[] = {
  "exact_calls",      // 0  RadiusCellExact 调用次数
  "fast_dma",         // 1  整行落盘（两次 DataCopyPad）真的执行了
  "fast_wr0",         // 2  其中 wr==0（本 packet 无命中，只铺 -1）
  "fast_fullk",       // 3  其中 wr==kk（本 packet 就填满 k）
  "fast_partial",     // 4  其中 0<wr<kk
  "rej_ign",          // 5  ok=0 因为 ignSame 命中 i
  "rej_neg",          // 6  ok=0 因为 last<0
  "rej_align",        // 7  ok=0 因为 p0/p1 没 32B 对齐
  "rej_chk2",         // 8  因为 u.chk==2 整条快路被永久关掉
  "chk2_set",         // 9  自检判失败（chk 置 2）
  "tail_ran",         // 10 组末尾 -1 回填循环真的为某行跑了
  "tail_skipdone",    // 11 组末尾因为 done[q]!=0 跳过
  "tail_wrote",       // 12 回填写出的槽数
  "break_cnt",        // 13 因 pending==0 提前 break 的次数
  "grp_cnt",          // 14 组数
  "scalar_ev",        // 15 标量追加循环进入次数
  "scalar_wrote",     // 16 标量追加写出的槽数
  "counts_gt0",       // 17 进入 Exact 时 count>0 的查询次数
  "counts0",          // 18 进入 Exact 时 count==0 的查询次数
  "pending_ret0",     // 19 Exact 返回 0 的次数
  "fastwaste",        // 20 快路在 wr 之后又被打断的次数（占位）
  "slice_cnt",        // 21 物理 slab 迭代次数
  "ignore",           // 22
  "ignore2"           // 23
};
'''

COUNTER_PRINT = '''    fprintf(stderr, "CELLROW");
    for (int _i = 0; _i < 24; ++_i) { if (g_cr[_i]) fprintf(stderr, " %s=%lld", g_cr_name[_i], g_cr[_i]); }
    fprintf(stderr, "\\n");
    for (int _c = 0; _c < 64; ++_c) {
        if (g_pc[_c][0] || g_pc[_c][1] || g_pc[_c][2])
            fprintf(stderr, "CELLPC %d fast=%lld grp=%lld q=%lld sc=%lld\\n",
                    _c, g_pc[_c][0], g_pc[_c][1], g_pc[_c][2], g_pc[_c][3]);
    }
'''

# ---- 语义补丁（诊断/修复候选）----
SEM = {
    # 假设 H2：pending 少了 fast-path 的贡献 → 提前 break
    'pend': [('        u.done.SetValue(q, 1);\n                continue;',
              '        u.done.SetValue(q, 1);\n                pending += (wr < a.k);\n                continue;')],
    # 假设 H1：done 落在 plane(0) 死区，被 RadiusCellLoad 踩掉
    'done_out': [('    LocalTensor<int32_t> done{TPosition::VECCALC, 16*1024+1024+2048+2048, 512};',
                  '    LocalTensor<int32_t> done{TPosition::VECCALC, 170*1024+6144, 512};')],
}

INSTR = [
    # Exact 入口
    ('    const int al = (used+63)&~63;\n    int pending = 0;',
     '    const int al = (used+63)&~63;\n    int pending = 0;\n    ++g_cr[0];'),
    # count 统计 + chk2 拒绝
    ('        if (count == a.k) { continue; }',
     '        if (count == a.k) { continue; }\n        if (count) { ++g_cr[17]; } else { ++g_cr[18]; }'),
    ('        if (count == 0 && kk <= 256 && u.chk != 2) {',
     '        if (count == 0 && kk <= 256 && u.chk == 2) { ++g_cr[8]; }\n'
     '        if (count == 0 && kk <= 256 && u.chk != 2) {'),
    # 三条拒绝理由
    ('                if (!(last >= 0.0f)) { ok = 0; }',
     '                if (!(last >= 0.0f)) { ok = 0; ++g_cr[6]; }'),
    ('                    if (hit) { ok = 0; }',
     '                    if (hit) { ok = 0; ++g_cr[5]; }'),
    ('            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;',
     '            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;\n'
     '            if (!ok) { ++g_cr[7]; }'),
    # 自检
    ('                    u.chk = good ? 1 : 2;',
     '                    u.chk = good ? 1 : 2;\n                    if (!good) { ++g_cr[9]; }'),
    # 快路执行点（两条 DMA 之后）
    ('                u.counts.SetValue(q, wr);\n                u.done.SetValue(q, 1);',
     '                ++g_cr[1]; ++g_pc[g_core][0];\n'
     '                if (wr == 0) { ++g_cr[2]; } else if (wr >= kk) { ++g_cr[3]; } else { ++g_cr[4]; }\n'
     '                u.counts.SetValue(q, wr);\n                u.done.SetValue(q, 1);'),
    # 组入口：数组、数查询（每核）
    ('    int used=0;\n    for (int st=0; st<a.n; st+=u.slab) {',
     '    ++g_cr[14]; ++g_pc[g_core][1]; g_pc[g_core][2] += nq;\n'
     '    int used=0;\n    for (int st=0; st<a.n; st+=u.slab) {'),
    # slab 迭代次数
    ('        RadiusCellLoad<DD,FP16>(u,a.x,st,len);',
     '        ++g_cr[21];\n        RadiusCellLoad<DD,FP16>(u,a.x,st,len);'),
    # 标量追加
    ('        for (int j=0; j<(int)nh && count<a.k; ++j) {',
     '        ++g_cr[15]; ++g_pc[g_core][3];\n        for (int j=0; j<(int)nh && count<a.k; ++j) {'),
    ('            a.o1[i*a.k+count] = id;\n            ++count;',
     '            a.o1[i*a.k+count] = id;\n            ++count;\n            ++g_cr[16];'),
    # Exact 返回 0
    ('    return pending;\n}',
     '    if (pending == 0) { ++g_cr[19]; }\n    return pending;\n}'),
    # 组内：break 计数、tail 循环
    ('            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }',
     '            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { ++g_cr[13]; break; }'),
    ('        if (u.done.GetValue((uint32_t)q)) { continue; }',
     '        if (u.done.GetValue((uint32_t)q)) { ++g_cr[11]; continue; }'),
    ('        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }',
     '        ++g_cr[10];\n'
     '        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; ++g_cr[12]; }'),
]


def patched_core(pkg, patches):
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for (old, new) in patches:
        cnt = core.count(old)
        if cnt != 1:
            raise SystemExit('补丁锚点命中 %d 次（要求 1）:\n%s' % (cnt, old[:120]))
        core = core.replace(old, new)
    return core


def compose(pkg, tag, patches, vec):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if patches:
        drv = drv.replace('    FILE *o = fopen(argv[2], "wb");', COUNTER_PRINT + '    FILE *o = fopen(argv[2], "wb");', 1)
        old = '    for (int64_t bid = 0; bid < bn; ++bid) {'
        if drv.count(old) != 1:
            raise SystemExit('drv 的 bid 循环锚点命中 %d 次' % drv.count(old))
        drv = drv.replace(old, old + ' g_core = (int)bid;', 1)
    core = patched_core(pkg, patches)
    parts = [
        '// 自动生成（build/cb01/cellrow/dbg2.py） %s %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        COUNTERS if patches else '',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg.replace('-', '_'), tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg.replace('-', '_'), tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def parse_cr(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('CELLROW'):
            for it in ln[7:].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


def parse_pc(err):
    rows = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CELLPC'):
            d = {}
            for it in ln[6:].split():
                if '=' not in it:
                    continue
                k, v = it.split('=')
                if k.isdigit():
                    d['_core'] = int(k)
                    continue
                d[k] = int(v)
            rows.append(d)
    return rows


def main():
    pkg = sys.argv[1]
    bn = 1
    idxs = []
    pats = []
    for a in sys.argv[2:]:
        if a.startswith('--patch='):
            for nm in a.split('=', 1)[1].split(','):
                if nm == 'instr':
                    pats += INSTR
                else:
                    pats += SEM[nm]
        elif a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
        else:
            idxs.append(int(a))
    exeB = compose(pkg, 'B', pats, True)
    exeA = compose(pkg, 'A', [], False)
    for ci in idxs:
        name, n, m, d, k, r, dt, ign, same, half = CASES[ci]
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (pkg, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (pkg, name))
        rA, eA = ab.run(exeA, c, oA, bn)
        rB, eB = ab.run(exeB, c, oB, bn)
        cr = parse_cr(eB)
        pc = parse_pc(eB)
        same_ = (rA == rB) if (rA and rB) else 'CRASH A=%s B=%s' % (eA[:60], eB[:60])
        stb = ab.parse_stat(eB or '')
        print('== [%d] %-22s n=%d m=%d k=%d %s ign=%d bn=%d  A==B: %s' % (ci, name, n, m, k, dt, ign, bn, same_))
        if cr:
            print('   ' + ' '.join('%s=%d' % (kk, vv) for kk, vv in cr.items()))
        print('   STAT B: %s' % stb)
        if pc:
            tot = [sum(r.get(x, 0) for r in pc) for x in ('fast', 'grp', 'q', 'sc')]
            live = [r for r in pc if r.get('fast', 0) > 0]
            print('   per-core: cores=%d 有快路核=%d(%.1f%%)  Σq=%d  Σfast=%d  Σgrp=%d  Σscalar=%d' % (
                len(pc), len(live), 100.0 * len(live) / max(1, len(pc)), tot[2], tot[0], tot[1], tot[3]))
            print('   每核 fast/q: ' + ' '.join('%d:%d/%d' % (r.get('_core', -1), r.get('fast', 0), r.get('q', 0)) for r in pc[:12]) + ' ...')
    return 0


sys.exit(main())
