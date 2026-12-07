# -*- coding: utf-8 -*-
"""[v2059-us4-directcs] 入口路 A/B + 插桩计数门（本发变的**那一支**的真覆盖）。

## 为什么还需要这道门（这是本包发现的最要命的一件事）

`gate_v2059.py`（69 用例）的 `T` 列把驱动里的 `RadiusRunRange<DD, FP16>(a)` 改成 3 参，
于是它走的是 `RadiusSmallDirect(..., entryFull = false)`（**回落路**）。而这条路上有两道闸
使得**本门 69 条用例没有一条进得去这个函数**：

  ① 回落路的形状闸：`(!entryFull) && ((kk & 7) != 0) ⇒ decline`
     —— 本门每条 US4 用例的 `k` 都是 17 / 25（`k % 8 != 0`）⇒ 全部 decline；
  ② 即使 `k % 8 == 0`，还有 64 B 接缝闸 `(kk8 != kk) && (p0 & 63)`，而驱动的
     `std::vector<int64_t> big(...)`（+`PAD = 64`）只有 16 B 对齐 ⇒ 真机形状也会 decline。

实测插桩：那份 69 用例门禁里 `bat = 0`（`RadiusSmallDirect` 的批循环**执行 0 次**）。
⇒ **"69/69 PASS" 对本发改的那 30 行一行都没覆盖**（与 AGENTS §9-⑳ 记的两个反例同类）。

判题真机走的是 `radius()` 入口快路（`op_kernel/radius.cpp` L5740-5813）：
`entryFull = true`、`k % 8 != 0` **允许**，代价是它自带两道额外要求 ——
`(m*k % 8) == 0`（`o1` 行首 64 B 对齐）与窗口按 `qa` 外扩对齐。本门逐字复刻这两条
（`qa = k%8==0 ? 1 : k%4==0 ? 2 : k%2==0 ? 4 : 8`），把驱动换成对
`RadiusSmallDirect(..., entryFull = true)` 的直接调用，`out` 缓冲换 `alignas(64)`，
于是**被打到的就是判题机真正执行的那份代码**。

## 三门判据（每格都查）

  ① `Δvec == 0 ∧ Δgmsk == 0`：本发只该改屏障，不该改 op 条数与长度；
  ② `Δbar == -3 * (Σrem − 批次数)`：省的屏障数正好是"每条查询 3 道 → 每批 3 道"；
  ③ 输出**逐字节**相同（父包 vs 本包，同一份插桩驱动）。

计数口径：`PPROBE bat/remsum/bm` = 批循环执行次数 / Σ批内查询数 / 走整批掩码的次数
（注入在两包**逐字相同**的两行后面，只读）；`bar/vec/gmsk` = shim 的
`PipeBarrier` / 向量 API / `GatherMask` 计数器。

用法: python -X utf8 -B build/v2059_us4_gate/instr_barriers.py [-v]
只证"执行次数 + 语义"，不证时间；任何 µs 一律 `[UNVERIFIED]`。
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
VERBOSE = '-v' in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
GATE = os.path.join(HERE, 'gate_v2059.py')

src = io.open(GATE, encoding='utf-8').read().replace('sys.exit(main())', 'GATE_LOADED = True')
G = {'__name__': 'gate_v2059_lib', '__file__': GATE}
exec(compile(src, GATE, 'exec'), G)
ab = G['ab']
np = ab.np

NEW = 'v2059-us4-directcs'
OLD = 'v2058-t8-halo2d-ycast'

#   ===== 注入点（两包逐字相同）=====
ANCHOR_REM = ('const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);',
              'const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);'
              ' ++g_p_bat; g_p_remsum += (long long)rem;')
ANCHOR_BM = ('const bool batchMask = (rem >= 2);',
             'const bool batchMask = (rem >= 2); if (batchMask) { ++g_p_bm; }')

DRV_OLD = '        RadiusRunRange<DD, FP16>(a);'
DRV_NEW = '''        { const int64_t qaE = ((c.K & 7LL) == 0LL) ? 1LL
                             : (((c.K & 3LL) == 0LL) ? 2LL
                             : (((c.K & 1LL) == 0LL) ? 4LL : 8LL));
          int64_t w0 = ((a.q0 + qaE - 1LL) / qaE) * qaE;
          int64_t w1 = ((a.q1 + qaE - 1LL) / qaE) * qaE;
          if (w1 > c.M) { w1 = c.M; }
          if (w0 < w1) {
              RadiusSmallDirect<DD, FP16>(a, w0, w1, 0, c.M * c.K, 0, c.M * c.K, true);
          } }'''

#   `out` 必须 64 B 对齐（真机 GM 是 512 B 对齐的；驱动的 vector 只有 16 B）。
DECL_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DECL_NEW = ('    alignas(64) static int64_t g_bigbuf[131072];\n'
            '    struct BigArr { int64_t *p; int64_t &operator[](size_t i) { return p[i]; }\n'
            '                    int64_t *data() { return p; } } big;\n'
            '    big.p = g_bigbuf;\n'
            '    for (size_t i = 0; i < (size_t)(2 * E + 2 * PAD); ++i) { big.p[i] = 424242; }')

PROBE_HEAD = '\nstatic long long g_p_bat = 0, g_p_remsum = 0, g_p_bm = 0;\n'
PROBE_TAIL = ('\n#include <cstdio>\nnamespace { struct V2059Probe { ~V2059Probe() {\n'
              '  std::fprintf(stderr, "PPROBE bat=%lld remsum=%lld bm=%lld",\n'
              '               g_p_bat, g_p_remsum, g_p_bm);\n'
              '  std::fputc(10, stderr); } } g_v2059probe; }\n')


def build_exe(pkg, tag):
    """与 `gate_v2059.compose('T')` 同源；只多注入只读计数器 + 入口路驱动。"""
    kern = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(kern)
    for old, new in (ANCHOR_REM, ANCHOR_BM):
        if core.count(old) != 1:
            raise SystemExit('%s: 注入点不唯一（%d）' % (pkg, core.count(old)))
        core = core.replace(old, new)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new, what in ((DRV_OLD, DRV_NEW, '驱动调用点'), (DECL_OLD, DECL_NEW, 'out 缓冲声明')):
        if drv.count(old) != 1:
            raise SystemExit('%s 不是恰好 1 处（%d）' % (what, drv.count(old)))
        drv = drv.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v2059_us4_gate/instr_barriers.py）  %s' % pkg,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        G['SORT_SHIM'], PROBE_HEAD,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv, PROBE_TAIL,
    ]
    tu = os.path.join(HERE, '_out_stress', '_tu_instr_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_out_stress', '_instr_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def run_probe(exe, case, tag, bn):
    out = os.path.join(HERE, '_out_stress', 'instr_%s_%s.txt' % (tag, os.getpid()))
    raw, err = ab.run(exe, case, out, bn=bn)
    if raw is None:
        raise SystemExit('跑挂了: %s\n%s' % (tag, err))
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('PPROBE '):
            for it in ln[len('PPROBE '):].split():
                k, v = it.split('=')
                d[k] = int(v)
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return raw, d


def dense_case(m, k, hits, slots, d=2, r=1.0, dt='f32'):
    """与 `stress_crossq.py` 同一构造器：`slots` 里的查询钉在稠密簇上，其余钉在 3000 远处。"""
    n = 448
    rng = np.random.default_rng(20261201)
    gx = np.zeros((n, d), np.float32)
    gx[:hits, :] = rng.uniform(-0.6, 0.6, size=(hits, d)).astype(np.float32)
    if n > hits:
        gx[hits:, 0] = (1000.0 + np.arange(n - hits) * 0.5).astype(np.float32)
    gy = np.full((m, d), 3000.0, np.float32)
    for q in slots:
        gy[q, :] = 0.0
    if dt == 'f16':
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    return ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dt)


def build_jobs():
    """入口路可达的形状矩阵：`(m*k) % 8 == 0` ∧ `nq*kk8 <= 1024` ∧ `n >= 64` 才进得去。

    元组 = (名字, 用例, bn, 备注, 是否应当进臂)
    """
    J = []

    def add(name, case, bn, note, expect_in=True):
        J.append((name, case, bn, note, expect_in))

    #  ① 整批 `rem = 4` 主档（k=17 ⇒ kk8=24；as=512 ⇒ Tb=4）
    for n in (448, 512, 1024):
        add('k17-n%d-m32-d3' % n,
            G['mkcase'](n, 32, 3, 17, 100.0, 'f32', False, 4, [0, n], [0, 32], 'probe-k17-n%d-m32' % n),
            1, 'rem=4 主档')
    #  ② 判题拓扑 bn=20 / 40（窗口按 `qa=8` 外扩 ⇒ 每核 nq ∈ {8}）
    for bn in (20, 40):
        add('k17-n448-m32-d3@bn%d' % bn,
            G['mkcase'](448, 32, 3, 17, 100.0, 'f32', False, 4, [0, 448], [0, 32], 'probe-k17-m32'),
            bn, '判题拓扑')
    #  ③ `rem = 2`（n=2048 ⇒ as=2048 ⇒ Tb=2）· fp16 · k=25（kk8=32）
    add('k25-f16-n2048-m8-d3',
        G['mkcase'](2048, 8, 3, 25, 100.0, 'f16', False, 4, [0, 2048], [0, 8], 'probe-k25-m8'),
        1, 'rem=2 · fp16')
    #  ④ fp16 的 D2 档（c8 画像）
    add('k17-f16-n1024-m24-d2',
        G['mkcase'](1024, 24, 2, 17, 100.0, 'f16', False, 4, [0, 1024], [0, 24], 'probe-k17-m24'),
        1, 'c8 画像')
    #  ⑤ `ignSame = 1`（毒化支：整批 2 道 `PIPE_ALL`）：`ignSame` 要求 `n == m`,而
    #     容量闸 `nq*kk8 <= 1024`（k=17 ⇒ `nq <= 42`）⇒ 只有 `bn >= 20` 把 `nq` 拆到 8 才进得去。
    add('k17-ign-n64-m64-d2@bn20',
        G['mkcase'](64, 64, 2, 17, 100.0, 'f32', True, 4, [0, 64], [0, 64], 'probe-ign-64'),
        20, 'ignSame=1（判题拓扑）')
    #  ⑥ 稀疏 `r`（`r = 0` 由 `!(a.r > 0)` 闸**故意** decline ⇒ 那格作"零影响"对照）
    add('k17-sparse-r6-m32',
        G['mkcase'](448, 32, 2, 17, 6.0, 'f32', False, 400, [0, 448], [0, 32], 'probe-r6'),
        1, '稀疏')
    #  ⑦ 稠密/稀疏交错（跨查询污染压力，m=8 / m=16）
    add('xq-dense-m8', dense_case(8, 17, 448, (0,)), 1, '跨查询污染')
    add('xq-sparse-m16', dense_case(16, 17, 448, (3, 11)), 1, '跨查询污染')
    #  ⑧ `n = 64`（最小形状，as = 256 ⇒ Tb = 4）
    add('k17-n64-m32',
        G['mkcase'](64, 32, 2, 17, 100.0, 'f32', False, 4, [0, 64], [0, 32], 'probe-n64'),
        1, 'n=64 最小')
    #  ⑨ **`rem = 1` 尾批**（`batchMask == false` 支）—— 唯一能同时走到两条支的形态：
    #     `k = 24`（`k % 8 == 0` ⇒ `qa = 1`，窗口不外扩）· `m = 5` ⇒ 第 1 批 `rem = 4`、第 2 批 `rem = 1`。
    #     `kk8 == kk = 24` ⇒ 走父包原样形态（`fastW`）⇒ 同时覆盖"`k%8==0` 的老路一字未动"。
    add('k24-m5-n448（rem=4 批 + rem=1 尾批）',
        G['mkcase'](448, 5, 2, 24, 100.0, 'f32', False, 4, [0, 448], [0, 5], 'probe-k24-m5'),
        1, 'rem=1 尾批')
    add('k32-m5-n448（同上，kk8=32）',
        G['mkcase'](448, 5, 3, 32, 100.0, 'f32', False, 4, [0, 448], [0, 5], 'probe-k32-m5'),
        1, 'rem=1 尾批')
    #  ⑨ 对照：`r = 0`（`!(a.r > 0)` 闸）与 `m*k % 8 != 0`（`o1` 行首不对齐）⇒ 真机入口也 decline
    add('CTRL-r0-m32（r=0 闸）',
        G['mkcase'](448, 32, 2, 17, 0.0, 'f32', False, 4, [0, 448], [0, 32], 'probe-r0'),
        1, '对照：不进', False)
    add('CTRL-k17-m1（m*k%8≠0 闸）',
        G['mkcase'](448, 1, 2, 17, 100.0, 'f32', False, 4, [0, 448], [0, 1], 'probe-ctrl-m1'),
        1, '对照：不进', False)
    return J


def main():
    eN = build_exe(NEW, 'new')
    eO = build_exe(OLD, 'old')
    JOBS = build_jobs()

    print('== [v2059] 入口路 A/B + 插桩计数：%s  vs  父包 %s ==' % (NEW, OLD))
    print('   PPROBE: bat=批循环次数 / remsum=Σrem / bm=整批掩码次数;'
          ' shim: bar=PipeBarrier / vec=向量 API / gmsk=GatherMask')
    bad = 0
    fired = 0
    for name, c, bn, note, expect_in in JOBS:
        rO, sO = run_probe(eO, c, name[:10] + '_O', bn)
        rN, sN = run_probe(eN, c, name[:10] + '_N', bn)
        dbar = sN.get('bar', 0) - sO.get('bar', 0)
        dvec = sN.get('vec', 0) - sO.get('vec', 0)
        dgms = sN.get('gmsk', 0) - sO.get('gmsk', 0)
        bat, rsum, bm = sO.get('bat', 0), sO.get('remsum', 0), sO.get('bm', 0)
        pred = -3 * (rsum - bat)
        same = ab.cmp_bytes(rO, rN)
        tag = []
        if bat > 0:
            fired += 1
        if dvec != 0 or dgms != 0:
            tag.append('Δvec/Δgmsk≠0')
        if bat > 0 and dbar != pred:
            tag.append('Δbar≠-3(Σrem-bat)')
        if same != 'OK':
            tag.append('字节不同')
        if bat == 0 and expect_in:
            tag.append('未进臂(应进)')
        if bat > 0 and not expect_in:
            tag.append('意外进臂')
        print('  %-26s bn=%-2d bat=%-2d remsum=%-3d bm=%-2d bar %4d→%4d (Δ%+d, 预期 %+d)  %s'
              % (name, bn, bat, rsum, bm, sO.get('bar', 0), sN.get('bar', 0), dbar, pred,
                 'OK' if not tag else 'x ' + '/'.join(tag)))
        if VERBOSE:
            print('      vec %d→%d  gmsk %d→%d   [%s]'
                  % (sO.get('vec', 0), sN.get('vec', 0), sO.get('gmsk', 0), sN.get('gmsk', 0), note))
        if tag:
            bad += 1
    print('')
    if fired == 0:
        print('!! 没有任何用例进 `RadiusSmallDirect` ⇒ 本门无效（形参/缓冲对齐又退化了？）')
        bad += 1
    print('  进臂用例 %d / %d' % (fired, len(JOBS)))
    print('RESULT: %s   (%d 处异常)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
