# -*- coding: utf-8 -*-
"""v1937-c4-tlane 专用门禁（**不是**常设门禁，只为本包服务）。

## 为什么要它（三个理由，每个都对应一次已知的盲区）

1. **`build/_suite_vec.py` 的 29 个用例一次都不进 `RadiusCellExact`**（`v1610-exactq4` NOTES 实测：
   对 `RadiusCellExact` 做无条件变异，M0 0 红）⇒ 常设门禁对本包的机制**零覆盖**。
2. **五道门全跑 `bn=1`**（AGENTS §9 ⑳）：本包改的分支依赖 `al`，而 `al` 由每格每核的 `used` 决定
   ⇒ 必须按判题拓扑 `bn=40` 再跑一遍。
3. **"本地全绿"不等于"机制真跑"**（AGENTS §9 ⑳ 的 `v1290-qtile8` 先例：七门全绿但触发 0 次）
   ⇒ 本脚本自带 **插桩探针**，把 `al` / `Tn` / 每次 `RadiusCellExact` 的 `nq` 逐次打出来，
   证明 `Tn>=2` 在 c4 典型 `al` 上**真的发生**，并校验 `Σ nq == m`。

## 三列对拍

| 列 | 内核 | 含义 |
|---|---|---|
| `A` | 本包，**不开** `RADIUS_HAVE_VEC` | 标量链参考（独立实现，语义基准） |
| `B` | 本包，开 `RADIUS_HAVE_VEC` | 本包的向量路径 |
| `P` | 父包 `v1923-dma-tiling`，开 `RADIUS_HAVE_VEC` | 唯一变量前的向量路径 |

`A == B` 证语义；`B == P` 证**本包相对父包逐字节等价**（这正是"唯一变量不改结果"要的证据）。

密度三档（AGENTS §0.0：任何候选必须在 `r ∈ {0.1, 0.126, 2.0}` 上 A/B，缺一个就不许发炮）
＋ c5 形状 ＋ `ignore_same_index` 形状 ＋ `half=4` 超稠密档（把 `al` 顶到 4096 的边界）。

用法: python -X utf8 -B build/v1937_tlane/test_v1937.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1937-c4-tlane'
PARENT = 'v1923-dma-tiling'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
BN = 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

#  name                 n      m     d  k    r      dt    half  ign   same
CASES = [
    ('c4like-r0126',  20000,  6000, 2, 64,  0.126, 'f32', 400, False, False),
    ('c4like-r20',    20000,  6000, 2, 64,  2.0,   'f32', 400, False, False),
    ('c4like-r60',    20000,  6000, 2, 64,  6.0,   'f32', 400, False, False),
    ('c4like-ultra',  20000,  6000, 2, 64,  2.0,   'f32',   4, False, False),
    ('c5like-d3-r60', 61440,  5100, 3, 64,  6.0,   'f32', 400, False, False),
    ('c5like-f16-d3', 61440,  5100, 3, 64,  6.0,   'f16', 400, False, False),
    ('c4like-ign',    20000, 20000, 2, 16,  6.0,   'f32', 400, True,  True),
]

PROBE_HEAD = r'''
// ===== v1937 插桩（只存在于本脚本生成的探针副本里，包内源码不含任何 print/计数器）=====
static long long g_v37_call = 0, g_v37_nq = 0, g_v37_grp = 0;
static long long g_v37_al_sum = 0, g_v37_al_min = (1LL << 40), g_v37_al_max = -1;
static long long g_v37_al_hist[16] = {0};
static long long g_v37_tn[8] = {0};
static long long g_v37_multi = 0, g_v37_lanes = 0, g_v37_mlanes = 0;
static long long g_v37_tenter = 0, g_v37_tok = 0;
struct V1937Dump {
    ~V1937Dump() {
        fprintf(stderr,
                "V1937 call=%lld nq=%lld grp=%lld al_min=%lld al_max=%lld al_sum=%lld"
                " t1=%lld t2=%lld t3=%lld t4=%lld multi=%lld lanes=%lld mlanes=%lld"
                " tenter=%lld tok=%lld alh=",
                g_v37_call, g_v37_nq, g_v37_grp,
                (g_v37_call ? g_v37_al_min : -1), g_v37_al_max, g_v37_al_sum,
                g_v37_tn[1], g_v37_tn[2], g_v37_tn[3], g_v37_tn[4],
                g_v37_multi, g_v37_lanes, g_v37_mlanes, g_v37_tenter, g_v37_tok);
        for (int i = 0; i < 16; ++i) { fprintf(stderr, "%s%lld", i ? "," : "", g_v37_al_hist[i]); }
        fprintf(stderr, "\n");
    }
};
static V1937Dump g_v37_dump;
// ===== 插桩结束 =====
'''

INS = [
    # (anchor, replacement)  —— 每处 anchor 在文件里必须恰好出现 1 次
    ('                                      int first, int nq, int used, bool isLast) {',
     '                                      int first, int nq, int used, bool isLast) {\n'
     '    { const int alx = (used+63)&~63;\n'
     '      ++g_v37_call; g_v37_nq += nq; g_v37_al_sum += alx;\n'
     '      if (alx < g_v37_al_min) { g_v37_al_min = alx; }\n'
     '      if (alx > g_v37_al_max) { g_v37_al_max = alx; }\n'
     '      const int bk = (alx >> 8) > 15 ? 15 : (alx >> 8); ++g_v37_al_hist[bk]; }'),
    ('        const int Tmax = ((DD == 2) && al > 0 && al * 2 <= RadiusCellUB::capacity)',
     '        ++g_v37_grp;\n'
     '        const int Tmax = ((DD == 2) && al > 0 && al * 2 <= RadiusCellUB::capacity)'),
    ('            const int Tn = (na - b0 < Tb) ? (na - b0) : Tb;',
     '            const int Tn = (na - b0 < Tb) ? (na - b0) : Tb;\n'
     '            ++g_v37_tn[Tn]; g_v37_lanes += Tn * al;\n'
     '            if (Tn > 1) { ++g_v37_multi; g_v37_mlanes += Tn * al; }'),
    ('                if (canTile && count == 0 && ((int)nh >= kk || isLast)) {',
     '                ++g_v37_tenter;\n'
     '                if (canTile && count == 0 && ((int)nh >= kk || isLast)) {'),
    ('                    hitQq[hitCnt] = qq;',
     '                    ++g_v37_tok;\n'
     '                    hitQq[hitCnt] = qq;'),
]


def compose(kernel, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1937_tlane/test_v1937.py）  %s  %s' % (tag, os.path.basename(kernel)),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def make_probe():
    src = io.open(K_NEW, encoding='utf-8', newline='').read()
    assert '\r' not in src
    for anchor, rep in INS:
        n = src.count(anchor)
        assert n == 1, 'anchor 命中 %d 次（应为 1）: %s' % (n, anchor[:60])
        src = src.replace(anchor, rep, 1)
    # 计数器定义插在 CORE 段里的 `template<int DD>` 之前（紧随 fenced 段首即可）
    anchor = 'template<int DD>\n__aicore__ inline int RadiusCellExact('
    assert src.count(anchor) == 1
    src = src.replace(anchor, PROBE_HEAD + anchor, 1)
    p = os.path.join(OUTD, 'radius_probe.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return p


def v37(err):
    for ln in err.split('\n'):
        if ln.startswith('V1937 '):
            d = {}
            for it in ln[len('V1937 '):].split():
                k, v = it.split('=', 1)
                d[k] = v
            return d
    return {}


def stat(err):
    return ab.parse_stat(err)


def main():
    print('== v1937-c4-tlane 专用门禁 · bn=%d（判题拓扑）· %d 个用例 × 3 列 ==' % (BN, len(CASES)))
    exA = compose(K_NEW, False, 'A_new')
    exB = compose(K_NEW, True, 'B_new')
    exP = compose(K_PAR, True, 'B_par')
    exPr = compose(make_probe(), True, 'B_probe')

    bad = 0
    print('')
    print('  %-16s %7s %7s %7s %7s | %-5s %-5s | %6s %6s' %
          ('case', 'vec(P)', 'vec(B)', 'dvec', 'dpred', 'A==B', 'B==P', 'multi', 'batches'))
    for (name, n, m, d, k, r, dt, hf, ign, same) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=hf)
        runs = {}
        for tag, exe in (('A', exA), ('B', exB), ('P', exP), ('R', exPr)):
            out = os.path.join(OUTD, '%s.%s.txt' % (name, tag))
            raw, err = ab.run(exe, c, out, BN)
            runs[tag] = (raw, err)
            if raw is None:
                print('  %-16s 运行失败 %s: %s' % (name, tag, err[:120]))
                bad += 1
        if any(runs[t][0] is None for t in runs):
            continue
        ab_ = ab.cmp_bytes(runs['A'][0], runs['B'][0])
        bp = ab.cmp_bytes(runs['B'][0], runs['P'][0])
        stP, stB = stat(runs['P'][1]), stat(runs['B'][1])
        pr = v37(runs['R'][1])
        vP, vB = stP.get('vec', -1), stB.get('vec', -1)
        t = [int(pr.get('t%d' % i, 0)) for i in (1, 2, 3, 4)]
        qsum = sum((i + 1) * t[i] for i in range(4))
        nb = sum(t)
        dv, dpred = vP - vB, 3 * qsum - 3 * nb
        note = ''
        if ab_ != 'OK' or bp != 'OK':
            bad += 1
            note += '  <<< 输出不一致'
        if dv != dpred:
            bad += 1
            note += '  <<< vec 降幅与账不符'
        if qsum != m:
            bad += 1
            note += '  <<< ΣTn != m'
        print('  %-16s %7d %7d %7d %7d | %-5s %-5s | %6s %6d%s'
              % (name, vP, vB, dv, dpred, ab_, bp, pr.get('multi'), nb, note))
        print('        al[min=%s max=%s] calls=%s groups=%s t1..t4=%d/%d/%d/%d ΣTn=%d(=m) '
              'lanes=%s tile enter=%s ok=%s alh=%s'
              % (pr.get('al_min'), pr.get('al_max'), pr.get('call'), pr.get('grp'),
                 t[0], t[1], t[2], t[3], qsum, pr.get('lanes'),
                 pr.get('tenter'), pr.get('tok'), pr.get('alh')))

    print('')
    print('RESULT: %s   (%d 项不合格 / 共 %d 个用例)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
