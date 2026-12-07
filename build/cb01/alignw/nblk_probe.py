# -*- coding: utf-8 -*-
"""nblk 本地插桩 —— 数的是控制流次数，不是时间。

## 这是什么 / 不是什么
- **是**结构证据：`nblk`（每查询进入块循环几次）、`cntq` 收敛块号、行满/行不满的条数。
- **不是**性能证据：本脚本不产出任何 cycle 或 µs，一个都不产出。
  （AGENTS §0「仿真只能证语义」禁止的是拿 hostsim 的**时间**当证据；本脚本数的是控制流，
   与 `qvs2` 量 `bar` 325→195 是同一类读数。）

## 通道
复用 `build/research/2dtile/ab2dt.py`（`v1032_pc.py` 用的同一套）：shim + 内核 CORE 段 + `drv.cpp`，
`g++ -O2` 编成 PC 可执行，`bn` 显式给判题机拓扑值（40）。

## 唯一变量
在内核 CORE 段里插 4 处计数器（见 PATCHES），**不改任何语义**；被插桩的内核是
`ops/radius/v940-c2vec/op_kernel/radius.cpp` 的**副本**（`ops/` 下一个字节都不动）。

用法:
    python -X utf8 -B build/cb01/alignw/nblk_probe.py --m 52028 --cases full
    python -X utf8 -B build/cb01/alignw/nblk_probe.py --m 2000  --cases sweep
"""
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec', 'op_kernel', 'radius.cpp')
PROBE_DIR = os.path.join(HERE, 'probe')
_TAG = str(os.getpid())
PATCHED = os.path.join(PROBE_DIR, 'radius_nblk_%s.cpp' % _TAG)
OUTD = os.path.join(PROBE_DIR, '_out_%s' % _TAG)
BN = 40

GLOBALS = r'''
// ===================== [NBLK-PROBE] 计数器（只数控制流，不改语义）=====================
#define RADIUS_NBLK_PROBE 1
unsigned long long g_touch = 0;      // 查询-块 触达总次数 = Σ nblk
unsigned long long g_nqdone = 0;     // 完成（处理过至少一块）的查询数
unsigned long long g_full = 0;       // 行满：cntq >= kk
unsigned long long g_part = 0;       // 行不满
unsigned long long g_hits = 0;       // Σ min(cntq, kk)
unsigned long long g_qblk[520];      // 每查询的块数
unsigned long long g_qrot[520];      // 每查询最后一次所在的 rot
unsigned long long g_hist[48];       // nblk 直方图
unsigned long long g_conv[48];       // 首次达到 kk 的块号直方图
unsigned long long g_convrot[4];     // 首次达到 kk 的 rot 直方图
unsigned long long g_rotiter[4];     // 每 rot 的块循环迭代总数
unsigned long long g_seg_true = 0;   // segGate 为真的 chunk 数
unsigned long long g_chunks = 0;     // chunk 总数
// ---- bs（burst 写回门）逐项归因 ----
unsigned long long g_bs_try = 0, g_bs_true = 0, g_flush_true = 0;
unsigned long long g_fail_nslot = 0, g_fail_wok = 0, g_fail_own0 = 0, g_fail_own1 = 0;
unsigned long long g_fail_align = 0, g_fail_base = 0;
unsigned long long g_nslot_max = 0, g_nslot_last = 0;
// ====================================================================================
'''

# ---- 4 处插入点（锚串逐字来自 radius.cpp，行号为活体行号）----
A_TOUCH = '''            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }'''
I_TOUCH = A_TOUCH + '''
#ifdef RADIUS_NBLK_PROBE
                ++g_touch;
                if (q < 520) { ++g_qblk[q]; g_qrot[q] = (unsigned long long)rot; }
#endif'''

A_CONV = '''                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }'''
I_CONV = '''#ifdef RADIUS_NBLK_PROBE
                if (cntq >= kk) {
                    const int _b = (int)((nbase - lo) / NB);
                    if (_b >= 0 && _b < 48) { ++g_conv[_b]; }
                    if (rot >= 0 && rot < 4) { ++g_convrot[rot]; }
                }
#endif
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }'''

A_SUM = '''        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----'''
I_SUM = '''#ifdef RADIUS_NBLK_PROBE
        ++g_chunks; if (segGate) { ++g_seg_true; }
        for (int64_t _qq = 0; _qq < nq; ++_qq) {
            const unsigned long long _nb = g_qblk[_qq];
            ++g_hist[_nb < 47 ? (int)_nb : 47];
            const int64_t _cs = (int64_t)qct.GetValue((uint32_t)_qq);
            g_hits += (unsigned long long)(_cs < kk ? _cs : kk);
            if (_cs >= kk) { ++g_full; } else { ++g_part; }
            ++g_nqdone;
            g_qblk[_qq] = 0; g_qrot[_qq] = 0;
        }
#endif
''' + A_SUM

A_BURST = '''        bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                  (((nslot * 8) & 31) == 0) &&
                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);'''
I_BURST = A_BURST + '''
#ifdef RADIUS_NBLK_PROBE
        {
            ++g_bs_try;
            if (bs) { ++g_bs_true; }
            else {
                if (nslot > (int64_t)WSLOT) { ++g_fail_nslot; }
                if (!wOK) { ++g_fail_wok; }
                if (!(a0 <= sbase) || !(b0 >= sbase + nslot)) { ++g_fail_own0; }
                if (!(a1 <= sbase) || !(b1 >= sbase + nslot)) { ++g_fail_own1; }
                if ((((sbase * 8) & 31) != 0) || (((nslot * 8) & 31) != 0)) { ++g_fail_align; }
                if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { ++g_fail_base; }
            }
            g_nslot_last = (unsigned long long)nslot;
            if ((unsigned long long)nslot > g_nslot_max) { g_nslot_max = (unsigned long long)nslot; }
        }
#endif'''

A_FLUSH = '''        if (sk.burst) {'''
I_FLUSH = '''        if (sk.burst) { ++g_flush_true;'''

# 每 rot 的迭代数：块循环头（L1161）
A_ROT = '''        for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {'''
I_ROT = A_ROT + '''
#ifdef RADIUS_NBLK_PROBE
            if (rot >= 0 && rot < 4) { ++g_rotiter[rot]; }
#endif'''

DUMP = r'''
// ===================== [NBLK-PROBE] 退出时打印 =====================
#include <cstdio>
static void __attribute__((destructor)) nblk_dump(void) {
    fprintf(stderr, "NBLK nqdone=%llu touch=%llu full=%llu part=%llu hits=%llu chunks=%llu segtrue=%llu\n",
            g_nqdone, g_touch, g_full, g_part, g_hits, g_chunks, g_seg_true);
    fprintf(stderr, "NBLK rotiter r0=%llu r1=%llu\n", g_rotiter[0], g_rotiter[1]);
    fprintf(stderr, "NBLK convrot r0=%llu r1=%llu\n", g_convrot[0], g_convrot[1]);
    fprintf(stderr, "NBLK BS try=%llu true=%llu flush=%llu nslot_max=%llu nslot_last=%llu\n",
            g_bs_try, g_bs_true, g_flush_true, g_nslot_max, g_nslot_last);
    fprintf(stderr, "NBLK BSFAIL nslot=%llu wok=%llu own0=%llu own1=%llu align=%llu base=%llu\n",
            g_fail_nslot, g_fail_wok, g_fail_own0, g_fail_own1, g_fail_align, g_fail_base);
    int i;
    fprintf(stderr, "NBLK HIST nblk");
    for (i = 0; i < 48; ++i) { if (g_hist[i]) { fprintf(stderr, " %d:%llu", i, g_hist[i]); } }
    fprintf(stderr, "\n");
    fprintf(stderr, "NBLK CONV blk");
    for (i = 0; i < 48; ++i) { if (g_conv[i]) { fprintf(stderr, " %d:%llu", i, g_conv[i]); } }
    fprintf(stderr, "\n");
}
'''


def patch_kernel():
    os.makedirs(PROBE_DIR, exist_ok=True)
    os.makedirs(OUTD, exist_ok=True)
    shutil.copyfile(SRC, PATCHED)
    with io.open(PATCHED, encoding='utf-8') as f:
        src = f.read()
    for name, a, i in (('touch', A_TOUCH, I_TOUCH), ('conv', A_CONV, I_CONV),
                       ('sum', A_SUM, I_SUM), ('rot', A_ROT, I_ROT),
                       ('burst', A_BURST, I_BURST), ('flush', A_FLUSH, I_FLUSH)):
        n = src.count(a)
        if n != 1:
            raise SystemExit('锚串 %s 命中 %d 次（必须恰好 1 次）' % (name, n))
        src = src.replace(a, i)
    with io.open(PATCHED, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return PATCHED


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    opts = {}
    for i, a in enumerate(sys.argv[1:]):
        if a.startswith('--'):
            opts[a[2:]] = sys.argv[2 + i]
    M = int(opts.get('m', 52028))
    MODE = opts.get('cases', 'sweep')

    spec = importlib.util.spec_from_file_location('ab2dt', AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    ab.CASE = os.path.join(OUTD, '_case.txt')

    kpath = patch_kernel()

    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kpath)
    parts = [
        '// NBLK-PROBE 自动生成  bn=%d  m=%d' % (BN, M),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        GLOBALS,
        core,
        drv,
        DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_nblk.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_nblk.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    print('编译 OK: %s' % exe)

    # (name, n, m, d, k, r, dtype, ign, same, half)
    if MODE == 'full':
        cases = [('c6-judge-r6', 8192, M, 2, 16, 6.0, 'f32', False, False, 400),
                 ('c6-judge-r20', 8192, M, 2, 16, 20.0, 'f32', False, False, 400)]
    elif MODE == 'cross':
        cases = [
            ('cross-r20', 8192, M, 2, 16, 20.0, 'f32', False, False, 400),
            ('cross-r30', 8192, M, 2, 16, 30.0, 'f32', False, False, 400),
            ('cross-r40', 8192, M, 2, 16, 40.0, 'f32', False, False, 400),
            ('cross-r60', 8192, M, 2, 16, 60.0, 'f32', False, False, 400),
        ]
    elif MODE == 'c4':
        cases = [('c4-shape', 20000, 6000, 2, 64, 0.243, 'f32', False, False, 400),
                 ('c4-nb2048', 20000, 200, 2, 64, 6.0, 'f32', False, False, 400)]
    elif MODE == 'fine':
        cases = [
            ('fine-r11', 8192, M, 2, 16, 11.0, 'f32', False, False, 400),
            ('fine-r12', 8192, M, 2, 16, 12.0, 'f32', False, False, 400),
            ('fine-r13', 8192, M, 2, 16, 13.0, 'f32', False, False, 400),
            ('fine-r14', 8192, M, 2, 16, 14.0, 'f32', False, False, 400),
        ]
    elif MODE == 'cross2':
        cases = [
            ('cross-r35', 8192, M, 2, 16, 35.0, 'f32', False, False, 400),
            ('cross-r45', 8192, M, 2, 16, 45.0, 'f32', False, False, 400),
        ]
    else:
        cases = [
            ('c6-sparse-r6',  8192, M, 2, 16, 6.0,  'f32', False, False, 400),
            ('c6-sparse-r4',  8192, M, 2, 16, 4.0,  'f32', False, False, 400),
            ('c6-sparse-r10', 8192, M, 2, 16, 10.0, 'f32', False, False, 400),
            ('c6-dense-h4',   8192, M, 2, 16, 2.0,  'f32', False, False, 4),
        ]
    print('== nblk 插桩 · bn=%d（判题拓扑）· m=%d · %d 个用例 ==' % (BN, M, len(cases)))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        o = os.path.join(OUTD, '%s.txt' % name)
        raw, err = ab.run(exe, c, o, BN)
        print('--- %s  n=%d m=%d D=%d k=%d r=%.2f half=%d' % (name, n, m, d, k, r, half))
        if raw is None:
            print('   运行失败: %s' % err[:400])
            bad += 1
            continue
        got = [l for l in err.split('\n') if l.startswith('NBLK')]
        if not got:
            print('   ⚠ 没有 NBLK 行 —— 计数器没被触发或 dump 没链上')
            bad += 1
            continue
        for l in got:
            print('   ' + l)
        nd = {}
        for l in got:
            for it in l[5:].split():
                if '=' in it:
                    kk_, vv = it.split('=')
                    nd[kk_] = vv
        sq = int(nd.get('nqdone', -1))
        print('   断言 Σnq == m : %d == %d  %s' % (sq, m, 'OK' if sq == m else '*** 不符 ***'))
        if sq != m:
            bad += 1
    print('')
    print('DONE bad=%d' % bad)
    return 0 if bad == 0 else 1


sys.exit(main())
