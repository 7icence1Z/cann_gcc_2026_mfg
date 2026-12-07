# -*- coding: utf-8 -*-
"""v1938-cells-l2sub 专用门禁（**不是**常设门禁，只为本包服务）。

## 为什么必须另建（四条，每条都对应一次已知盲区）

1. **常设门禁对 `RadiusCellExact` 零覆盖**：`build/_suite_vec.py` 的 29 个用例 `n ≤ 16385`、
   `m ≤ 75`，格内 `used` 远达不到 `256` ⇒ 本包的二级子格分支**一次都不进**
   （`v1610-exactq4` NOTES 实测：对 `RadiusCellExact` 做无条件变异，M0 0 红）。
2. **五道门全跑 `bn=1`**（AGENTS §9 ⑳）：本包改的 `al → sub_al` 由**每核每格**的 `used`
   决定，而 `bn=1` 时 `nOwn = nc`，格数与每格查询数与判题机 `blockDim=40` 完全不同
   （`v1032-cellgroup` 先例：五门全绿但新分支一次没跑）。
3. **"本地全绿"≠"机制真跑"**（`v1290-qtile8` / `v1231-idrow` 两个先例）⇒ 本脚本自带插桩探针，
   把每次二级调用的 `al`、每个触发子格的 `sub_al`、以及**每核触发次数**打出来。
4. **三密度**（AGENTS §0.0）：`r ∈ {0.1, 0.126, 2.0}` 必须都 A/B，缺一个不许发炮；
   另外补 `r=6.0 + half=200`（复现判题 c4 的 `h≈53`）与 `half=4/20`（顶满容量的边界档）。

## 三列 + 一探针

| 列 | 内核 | 含义 |
|---|---|---|
| `A` | 本包，**不开** `RADIUS_HAVE_VEC` | 标量链参考（独立实现，语义基准） |
| `B` | 本包，开 `RADIUS_HAVE_VEC` | 本包的向量路径（干净，无插桩） |
| `P` | 父包 `v1923-dma-tiling`，开 `RADIUS_HAVE_VEC` | 唯一变量之前的向量路径 |
| `R` | 本包 + 插桩，开 `RADIUS_HAVE_VEC` | 计数器来源；`B==R` 证明插桩透明 |

判据：`A==B`（语义）、`B==P`（相对父包逐字节等价）、`B==R`（插桩透明）、
`Σ nq(每核组数之和) == m`、每核 `trig>0` 才算 `ok=1`、触发的子格必须 `sub_al < al`。

用法: python -X utf8 -B build/v1938_l2sub/test_v1938.py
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
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1938-cells-l2sub'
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

#  name                  n      m     d  k    r      dt    half  ign   same
CASES = [
    ('c4-r0126-h400',   20000,  8000, 2, 64,  0.126, 'f32', 400, False, False),
    ('c4-r20-h200',     20000,  8000, 2, 64,  2.0,   'f32', 200, False, False),
    ('c4-r60-h200',     20000,  8000, 2, 64,  6.0,   'f32', 200, False, False),
    ('c4-r60-h400',     20000,  8000, 2, 64,  6.0,   'f32', 400, False, False),
    ('c4-ultra-h4',     20000,  8000, 2, 64,  2.0,   'f32',   4, False, False),
    ('c5-d3-r0126',     61440,  5100, 3, 64,  0.126, 'f32', 400, False, False),
    ('c5-d3-r20',       61440,  5100, 3, 64,  2.0,   'f32', 400, False, False),
    ('c5-d3-ultra-h20', 61440,  5100, 3, 64,  2.0,   'f32',  20, False, False),
    ('c5-d3-f16-r0126', 61440,  5100, 3, 64,  0.126, 'f16', 400, False, False),
    ('c4-ign-k16',      20000, 20000, 2, 16,  6.0,   'f32', 200, True,  True),
]

PROBE_HEAD = r'''
// ===== v1938 插桩（只存在于本脚本生成的探针副本里，包内源码不含任何 print/计数器）=====
//   目的：证明「二级子格 `GatherMask` 筛选」在 bn=40 判题拓扑下**真的执行**，并给出
//   真实的 `al → sub_al` 压缩比与**每核**触发次数（AGENTS §9 ⑳ 要求的执行计数）。
static long long g18_l2 = 0;       // 进 RadiusCellExactL2 的 flush 次数
static long long g18_gate = 0;     // 门 1 回退（used<256 或 nq<8S）
static long long g18_over = 0;     // 分桶溢出（>CAPP）回退
static long long g18_nsub = 0;     // 被处理过的非空子格数
static long long g18_trig = 0;     // 真的走了二级压实（SEL=2）的子格数
static long long g18_fsmall = 0;   // 回退 SEL=1：子格查询数 < 4
static long long g18_fnofil = 0;   // 回退 SEL=1：压实后 ncs<=0 / su>SCAP / su>=used
static long long g18_base = 0;     // Σ al（只对触发子格）
static long long g18_sub = 0;      // Σ sub_al（只对触发子格）
static long long g18_sumbase = 0;  // Σ al*nqS（查询加权）
static long long g18_sumsub = 0;   // Σ sub_al*nqS
static long long g18_grp = 0;      // RadiusCellGroup 次数
static long long g18_gnq = 0;      // Σ nq over groups（必须 == m）
static long long g18_key[64];      // 每核键 = a.q0（driver 里 = M*bid/bn）
static long long g18_pcgrp[64], g18_pctrig[64], g18_pcnq[64];
static int g18_npc = 0;
static int g18_slot(const RadiusCoreArgs &a) {
    for (int i = 0; i < g18_npc; ++i) { if (g18_key[i] == a.q0) { return i; } }
    if (g18_npc >= 64) { return 0; }
    g18_key[g18_npc] = a.q0;
    return g18_npc++;
}
struct V1938Dump {
    ~V1938Dump() {
        fprintf(stderr,
                "V1938 l2=%lld gate=%lld over=%lld nsub=%lld trig=%lld fsmall=%lld"
                " fnofil=%lld base=%lld sub=%lld sumbase=%lld sumsub=%lld grp=%lld gnq=%lld npc=%d pc=",
                g18_l2, g18_gate, g18_over, g18_nsub, g18_trig, g18_fsmall,
                g18_fnofil, g18_base, g18_sub, g18_sumbase, g18_sumsub,
                g18_grp, g18_gnq, g18_npc);
        for (int i = 0; i < g18_npc; ++i) {
            fprintf(stderr, "%sq%lld:t%lld/g%lld/n%lld",
                    i ? "," : "", g18_key[i], g18_pctrig[i], g18_pcgrp[i], g18_pcnq[i]);
        }
        fprintf(stderr, "\n");
    }
};
static V1938Dump g_v18_dump;
// ===== 插桩结束 =====

'''

# (anchor, replacement) —— 每处 anchor 在包内源码里必须恰好出现 1 次
INS = [
    # ① 调度器入口：每次「整格 flush」一次
    ('const float *lo, const float *hi) {',
     'const float *lo, const float *hi) {\n'
     '    { const int s18 = g18_slot(a); ++g18_l2; }'),
    # ② 门 1：候选表太小 / 查询太稀
    ('    if (used < 256 || nq < 8 * S) {',
     '    if (used < 256 || nq < 8 * S) {\n'
     '        ++g18_gate;'),
    # ③ 分桶溢出
    ('    if (over) { return RadiusCellExact<DD,0>(a, u, epoch, first, nq, used, isLast); }',
     '    if (over) { ++g18_over; return RadiusCellExact<DD,0>(a, u, epoch, first, nq, used, isLast); }'),
    # ④ 每个非空子格
    ('        if (nqS < 4) {',
     '        ++g18_nsub;\n'
     '        if (nqS < 4) {\n'
     '            ++g18_fsmall;'),
    # ⑤ 压实失败（越界 / 压不动）回退
    ('        if (ncs <= 0 || su > SCAP || su >= used) {',
     '        if (ncs <= 0 || su > SCAP || su >= used) {\n'
     '            ++g18_fnofil;'),
    # ⑥ 真正的二级压实被采用
    ('        pending += RadiusCellExact<DD,2>(a, u, epoch, first, nqS, su, isLast, qb);',
     '        { const int s18 = g18_slot(a);\n'
     '          ++g18_trig; ++g18_pctrig[s18];\n'
     '          g18_base += al; g18_sub += su;\n'
     '          g18_sumbase += (long long)al * nqS; g18_sumsub += (long long)su * nqS; }\n'
     '        pending += RadiusCellExact<DD,2>(a, u, epoch, first, nqS, su, isLast, qb);'),
    # ⑦ 组入口：Σnq 与每核组数
    ('int first, int nq) {',
     'int first, int nq) {\n'
     '    { const int s18 = g18_slot(a);\n'
     '      ++g18_grp; g18_gnq += nq; ++g18_pcgrp[s18]; g18_pcnq[s18] += nq; }'),
]


def compose(kernel, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1938_l2sub/test_v1938.py）  %s  %s' % (tag, os.path.basename(kernel)),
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
        assert n == 1, 'anchor 命中 %d 次（应为 1）: %s' % (n, anchor[:70])
        src = src.replace(anchor, rep, 1)
    head = '// ===== [v1938 · 本包唯一机制变量] 二级 UB 子格 `GatherMask` 筛选 ====='
    assert src.count(head) == 1, '探针头锚点命中 %d 次' % src.count(head)
    src = src.replace(head, PROBE_HEAD + '// ===== [v1938 · 本包唯一机制变量] 二级 UB 子格 `GatherMask` 筛选 =====', 1)
    p = os.path.join(OUTD, 'radius_probe.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return p


def v18(err):
    for ln in err.split('\n'):
        if ln.startswith('V1938 '):
            d = {}
            for it in ln[len('V1938 '):].split():
                k, v = it.split('=', 1)
                d[k] = v
            return d
    return {}


def main():
    print('== %s 专用门禁 · bn=%d（判题拓扑）· %d 个用例 × 4 列 ==' % (PKG, BN, len(CASES)))
    exA = compose(K_NEW, False, 'A_new')
    exB = compose(K_NEW, True, 'B_new')
    exP = compose(K_PAR, True, 'B_par')
    exR = compose(make_probe(), True, 'B_probe')

    bad = 0
    print('')
    print('  %-16s | %-5s %-5s %-5s | %7s %7s %7s | %5s %5s' %
          ('case', 'A==B', 'B==P', 'B==R', 'al_bar', 'sub_al', 'shr%', 'trig', 'nsub'))
    for (name, n, m, d, k, r, dt, hf, ign, same) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=hf)
        runs = {}
        for tag, exe in (('A', exA), ('B', exB), ('P', exP), ('R', exR)):
            out = os.path.join(OUTD, '%s.%s.txt' % (name, tag))
            raw, err = ab.run(exe, c, out, BN)
            runs[tag] = (raw, err)
            if raw is None:
                print('  %-16s 运行失败 %s: %s' % (name, tag, err[:120]))
                bad += 1
        if any(runs[t][0] is None for t in runs):
            continue
        cab = ab.cmp_bytes(runs['A'][0], runs['B'][0])
        cbp = ab.cmp_bytes(runs['B'][0], runs['P'][0])
        cbr = ab.cmp_bytes(runs['B'][0], runs['R'][0])
        pr = v18(runs['R'][1])
        trig = int(pr.get('trig', 0))
        nsub = int(pr.get('nsub', 0))
        base = int(pr.get('base', 0))
        sub = int(pr.get('sub', 0))
        albar = (base / trig) if trig else 0.0
        subbar = (sub / trig) if trig else 0.0
        shr = (100.0 * (1.0 - sub / base)) if base else 0.0
        note = ''
        if cab != 'OK' or cbp != 'OK' or cbr != 'OK':
            bad += 1
            note += '  <<< 输出不一致'
        gnq = int(pr.get('gnq', 0))
        if gnq != m:
            bad += 1
            note += '  <<< Σnq(%d) != m(%d)' % (gnq, m)
        if trig and sub >= base:
            bad += 1
            note += '  <<< 触发了却没有压缩'
        if note == '' and trig == 0 and int(pr.get('l2', 0)) == 0:
            note = '  (本用例不进 cells 臂)'
        print('  %-16s | %-5s %-5s %-5s | %7.1f %7.1f %7.2f | %5d %5d%s'
              % (name, cab, cbp, cbr, albar, subbar, shr, trig, nsub, note))
        print('        l2=%s gate=%s over=%s fsmall=%s fnofil=%s grp=%s Σnq=%s(=m) '
              'qweighted shr=%s npc=%s'
              % (pr.get('l2'), pr.get('gate'), pr.get('over'), pr.get('fsmall'),
                 pr.get('fnofil'), pr.get('grp'), gnq,
                 ('%.2f%%' % (100.0 * (1.0 - int(pr.get('sumsub', 0)) / int(pr.get('sumbase', 1)))))
                 if int(pr.get('sumbase', 0)) else '-', pr.get('npc')))
        pcs = []
        for it in (pr.get('pc') or '').split(','):
            if not it:
                continue
            head, rest = it.split(':', 1)
            t = rest.split('/')
            pcs.append((head, int(t[0][1:]), int(t[1][1:]), int(t[2][1:])))
        nok = sum(1 for p_ in pcs if p_[1] > 0)
        print('        每核 ok（trig>0 记 1）= %d/%d ; 核键=Σnq 三元组 %s'
              % (nok, len(pcs), ' '.join('%s:%d/%d' % (p_[0], p_[1], p_[3]) for p_ in pcs[:6])
                 + (' …' if len(pcs) > 6 else '')))

    print('')
    print('RESULT: %s   (%d 项不合格 / 共 %d 个用例)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
