# -*- coding: utf-8 -*-
"""`v2500-qvsc3` 的**执行计数**探针（AGENTS §9-⑳：常设门禁全跑 `bn=1`，对"每核工作量/核数"零覆盖）。

数什么（判题 c3 真形状 `n=17515 · m=346 · D=2 · k=64 · fp16`，`bn=40`）：
  ① 每核 `touch`（进入 `RadiusGridScan` 本臂）/ `pair`（2 路交织真正执行）—— 期望 40/40 核、36 对/核、Σ=1440；
  ② `ubEnd` / `wEnd` —— 本包 +16 704 B 后**唯一会静默失效**的两个闸（>188 KiB ⇒ `return false` ⇒ 整臂退回）；
  ③ `bs` 通过率 —— `bs=0` 意味着 8 槽攒批被关、退回逐槽标量写（静默变慢）。

做法：复用 `run_suite.build_exe` 生成标准 TU（它带全部 shim，含 Sort32/MrgSort），
再在 `RadiusPut2` 前插入 PROBE 与 `#define RADIUS_QV2_CNT`，只在本机 TU 里编计数。
**判题包不带这些字节**（`#ifdef` 未定义 ⇒ 零指令）。
用法: python -B -X utf8 build/qvsc3/qv2cnt.py [--bn=40]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'build', 'research', '2dtile'),
           os.path.join(ROOT, 'build', 'v2202_suite')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402

PKG = 'v2500-qvsc3'

PROBE = r'''
// ===== [v2500-qvsc3 探针] 只在本机 TU 里 =====
#include <cstdio>
static long long g_qv2_touch[64];
static long long g_qv2_pair[64];
static long long g_qv2_ub = -1;
static long long g_qv2_w = -1;
static long long g_qv2_cfg = 0;
static long long g_qv2_bs_ok = 0;
static long long g_qv2_bs_n = 0;
static inline void RadiusQv2Touch(int core) { if (core >= 0 && core < 64) { g_qv2_touch[core] += 1; } }
static inline void RadiusQv2Pair(int core)  { if (core >= 0 && core < 64) { g_qv2_pair[core] += 1; } }
static inline void RadiusQv2Cfg(long long ub, long long w, int ok) {
    g_qv2_ub = ub; g_qv2_w = w; g_qv2_cfg += 1; (void)ok;
}
static inline void RadiusQv2Snk(int bs) { g_qv2_bs_n += 1; if (bs) { g_qv2_bs_ok += 1; } }
struct Qv2Dump {
    ~Qv2Dump() {
        std::fprintf(stderr, "QCFG ub=%lld wend=%lld cfg=%lld bs=%lld/%lld\n",
                     g_qv2_ub, g_qv2_w, g_qv2_cfg, g_qv2_bs_ok, g_qv2_bs_n);
        std::fprintf(stderr, "QPH");
        for (int i = 0; i < 64; ++i) {
            if (g_qv2_touch[i] || g_qv2_pair[i]) {
                std::fprintf(stderr, " %d:t%lld/p%lld", i, g_qv2_touch[i], g_qv2_pair[i]);
            }
        }
        std::fprintf(stderr, "\n");
    }
} g_qv2d;
#define RADIUS_QV2_CNT 1
'''

ANCHOR = 'template <class ARGS>\n__aicore__ inline void RadiusPut2'


def build():
    exe0, dt = rs.build_exe(PKG, '_qv2')
    tu = os.path.join(rs.OUTD, '_tu_%s_qv2.cpp' % PKG)
    s = io.open(tu, encoding='utf-8').read()
    # 探针只依赖 <cstdio> 与普通整数（不碰 AscendC 类型）⇒ 直接前置到 TU 顶部最稳
    s = PROBE + '\n' + s
    tu2 = os.path.join(rs.OUTD, '_tu_%s_qv2c.cpp' % PKG)
    io.open(tu2, 'w', encoding='utf-8', newline='\n').write(s)
    exe = os.path.join(rs.OUTD, '_%s_qv2c.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu2],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '')[-2000:] + (p.stderr or '')[-7000:])
        raise SystemExit('探针 TU 编译失败')
    return exe, dt


# 判题 c3：n=17515 · m=346 · D=2 · k=64 · fp16（`half=400` 与 c3split 同口径）
CASES = [
    ('c3-sparse', 17515, 346, 2, 64, 1.00, 'f16', 400),
    ('c3-dense',  17515, 346, 2, 64, 2.00, 'f16', 400),
]


def main(argv):
    bn = 40
    for a in argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
    exe, dt = build()
    print('编译 OK %s %s' % (exe, dt))
    for nm, n, m, d, k, r, dtp, hf in CASES:
        seed = (zlib.crc32(('qv2-' + nm).encode()) & 0xFFFF) + 7
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dtp, seed=seed,
                            same=False, half=hf)
        outp = os.path.join(rs.OUTD, 'out_%s.bin' % nm)
        raw, err = ab.run(exe, c, outp, bn)
        cfg = ''
        ph = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('QCFG'):
                cfg = ln.strip()
            elif ln.startswith('QPH'):
                for tok in ln.strip().split()[1:]:
                    i, rest = tok.split(':')
                    t, p = rest.split('/')
                    ph[int(i)] = (int(t[1:]), int(p[1:]))
        yield nm, (n, m, d, k, r, dtp), bn, raw is not None, cfg, ph


if __name__ == '__main__':
    for nm, shape, bn, ok, cfg, ph in main(sys.argv):
        cores = len(ph)
        pairs = sum(v[1] for v in ph.values())
        touches = sum(v[0] for v in ph.values())
        print('\n=== %s  n=%d m=%d D=%d k=%d r=%.2f %s  bn=%d  run=%s' %
              ((nm,) + shape + (bn, 'OK' if ok else 'CRASH')))
        print('  ' + cfg)
        print('  进入核数=%d（touch 合计 %d）  配对合计=%d' % (cores, touches, pairs))
        print('  每核 pair: %s' % ' '.join('%d=%d' % (i, ph[i][1]) for i in sorted(ph)))
        print('  每核 touch: %s' % ' '.join('%d=%d' % (i, ph[i][0]) for i in sorted(ph)))
