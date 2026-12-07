# -*- coding: utf-8 -*-
"""[v2068-us4-fast] 入口快路 A/B + 插桩计数：证明"改的正是本包动的那一段"。

## 为什么还要单跑一道（`gate_v2068.py` 已经 75/75 逐字节过了）

`gate_v2068.py` 只证 **输出逐字节相同 + 真执行**，它对"到底少了几条 op / 几道屏障"零信息 ——
而本包**唯一**的机制就是"少屏障、少预填"，所以必须把 shim 的计数器打出来，否则
"机制没跑到"和"机制跑了但没收益"分不开（AGENTS §9-⑳ 的插桩要求）。

## 三条判据（逐 (用例, bn) 都查）

  ① `Δvec == -(Σrem - bat)`：本包把 `rem` 条 `Duplicate(tmpB,-1,kk8)` 换成**批内 1 条**
     `Duplicate(tmpB,-1,rem*as)` ⇒ 每批少 `rem-1` 条向量 op，全函数别处逐字未动；
  ② `Δbar == -3*(Σrem - bat)`：父包每查询 3 道 `PIPE_V`（`Duplicate`/`GatherMask`/`Adds` 各夹 1 道），
     本包每批固定 5 道（`CompareScalar` 前后 2 + 三段各 1）⇒ 每批省 `3*(rem-1)` 道；
     `rem == 1` 的尾批两边都是 5 道 ⇒ 贡献 0（公式里正好被 `Σrem-bat` 吸收）；
  ③ `Δgmsk == 0`（`GatherMask` 条数与长度都不许动）+ 输出**逐字节**相同。

计数口径：`PPROBE bat/remsum/bm` = 批循环次数 / Σ批内查询数 / 走整批掩码的批数（注在两包
**逐字相同**的锚点行后面，只读）；`bar/vec/gmsk` = shim 的 `PipeBarrier` / 向量 API / `GatherMask`
计数器。用法: python -X utf8 -B build/v2068_gate/instr_v2068.py [-v]

只证"执行次数 + 语义"，不证时间；任何 µs 收益一律 `[UNVERIFIED]`。
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
VERBOSE = '-v' in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
GATE = os.path.join(HERE, 'gate_v2068.py')

#   ⚠️ 只切**最后**一处 `sys.exit(main())`：gate_v2068.py 的源码里还有一处**同名字符串常量**
#   （它用来给自己内部的 v2059 库去尾），全局 replace 会把那个常量一起改掉 ⇒ 内层 v2059 的 main 就会真跑。
_src = io.open(GATE, encoding='utf-8').read()
_TAIL = 'sys.exit(main())'
_i = _src.rindex(_TAIL)
_src = _src[:_i] + 'GATE_LOADED = True' + _src[_i + len(_TAIL):]
G = {'__name__': 'gate_v2068_lib', '__file__': GATE}
exec(compile(_src, GATE, 'exec'), G)
ab = G['ab']
np = ab.np
mkcase = G['mkcase']

NEW = 'v2068-us4-fast'
OLD = 'v2058-t8-halo2d-ycast'
OUTD = os.path.join(HERE, '_out_instr')
os.makedirs(OUTD, exist_ok=True)

#   ===== 注入点（两包**逐字相同**的三行）=====
ANCHOR_REM = ('const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);',
              'const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);'
              ' ++g_p_bat; g_p_remsum += (long long)rem;')
ANCHOR_BM = ('const bool batchMask = (rem >= 2);',
             'const bool batchMask = (rem >= 2); if (batchMask) { ++g_p_bm; }')
ANCHOR_CAST = ('Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);',
               'Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i); g_p_tot += (long long)tot8i;')

#   ===== 驱动：逐字复刻 `radius()` 入口快路（含 v2058 的两道容量闸），直接调 `entryFull = true` =====
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);'
DRV_NEW = '''        { const int64_t qaE = ((c.K & 7LL) == 0LL) ? 1LL
                             : (((c.K & 3LL) == 0LL) ? 2LL
                             : (((c.K & 1LL) == 0LL) ? 4LL : 8LL));
          const bool kAli = ((c.K & 7LL) != 0LL);
          const int64_t kp0 = (c.K + 7LL) & ~7LL;
          const int64_t maxNq = (c.M + bn - 1LL) / bn + qaE;
          const bool entOK = ((int64_t)c.px.size() == 2LL)
              && (c.N >= 64 && c.N <= 2048 && c.K > 0 && c.K <= 64)
              && (c.D == 2 || c.D == 3) && (c.r > 0.0f)
              && ((c.r * c.r) <= 3.402823466e38f);
          int64_t w0 = a.q0, w1 = a.q1;
          bool hitS = false;
          if (entOK) {
              w0 = ((a.q0 + qaE - 1LL) / qaE) * qaE;
              w1 = ((a.q1 + qaE - 1LL) / qaE) * qaE;
              if (w1 > c.M) { w1 = c.M; }
              const int64_t ze = c.M * c.K;
              const bool capOK = kAli ? (((ze & 7LL) == 0LL) && (maxNq * kp0 <= 1024LL))
                                      : ((w1 - w0) <= 16LL && (w1 - w0) * c.K <= 1024LL);
              if (capOK && w0 < w1) {
                  hitS = RadiusSmallDirect<DD, FP16>(a, w0, w1, 0, ze, 0, ze, true);
              }
          }
          if (hitS) { ++g_p_hit; } else { ++g_p_decl; RadiusRunRange<DD, FP16, true>(a); } }'''

#   `out` 必须 64 B 对齐（真机 GM 512 B 对齐；`std::vector` 只有 16 B）。
DECL_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DECL_NEW = ('    alignas(64) static int64_t g_bigbuf[200000];\n'
            '    struct BigArr { int64_t *p; int64_t &operator[](size_t i) { return p[i]; }\n'
            '                    int64_t *data() { return p; } } big;\n'
            '    big.p = g_bigbuf;\n'
            '    if ((size_t)(2 * E + 2 * PAD) > 200000u) { std::fprintf(stderr, "BIGOVF\\n"); std::exit(9); }\n'
            '    for (size_t i = 0; i < (size_t)(2 * E + 2 * PAD); ++i) { big.p[i] = 424242; }')

PROBE_HEAD = ('\nstatic long long g_p_bat = 0, g_p_remsum = 0, g_p_bm = 0;\n'
              'static long long g_p_tot = 0, g_p_hit = 0, g_p_decl = 0;\n')
PROBE_TAIL = ('\n#include <cstdio>\nnamespace { struct V2068IProbe { ~V2068IProbe() {\n'
              '  std::fprintf(stderr, "PPROBE bat=%lld remsum=%lld bm=%lld totsum=%lld hit=%lld decl=%lld",\n'
              '               g_p_bat, g_p_remsum, g_p_bm, g_p_tot, g_p_hit, g_p_decl);\n'
              '  std::fputc(10, stderr); } } g_v2068iprobe; }\n')


def build_exe(pkg, tag):
    kern = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(kern)
    for old, new in (ANCHOR_REM, ANCHOR_BM, ANCHOR_CAST):
        if core.count(old) != 1:
            raise SystemExit('%s: 注入点不唯一（%d）%s' % (pkg, core.count(old), old[:40]))
        core = core.replace(old, new)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new, what in ((DRV_OLD, DRV_NEW, '驱动调用点'), (DECL_OLD, DECL_NEW, 'out 缓冲声明')):
        if drv.count(old) != 1:
            raise SystemExit('%s 不是恰好 1 处（%d）' % (what, drv.count(old)))
        drv = drv.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v2068_gate/instr_v2068.py）  %s' % pkg,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        G['SORT_SHIM'], PROBE_HEAD,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv, PROBE_TAIL,
    ]
    tu = os.path.join(OUTD, '_tu_instr_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_instr_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def run_probe(exe, case, tag, bn):
    out = os.path.join(OUTD, 'instr_%s_%s.txt' % (tag, os.getpid()))
    raw, err = ab.run(exe, case, out, bn=bn)
    if raw is None:
        raise SystemExit('跑挂了: %s\n%s' % (tag, err))
    d = {}
    for ln in err.split('\n'):
        for pre in ('PPROBE ', 'STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return raw, d


def build_jobs():
    """(名字, 用例, bn, 备注, 是否应当进臂)。bn 主扫判题拓扑 20 / 40。"""
    J = []

    def add(name, case, bn, note, expect_in=True):
        J.append((name, case, bn, note, expect_in))

    #  ① 判题 c1 真身（`m=75 / k=32 / D=3 / n=448`）：bn=20 ⇒ 每核 nq=4 = 一整批（rem=4 主档）
    add('c1-m75-k32-d3', mkcase(448, 75, 3, 32, 100.0, 'f32', False, 4, [0, 448], [0, 75], 'c1img'),
        20, 'rem=4 主档（c1 画像）')
    add('c1-m75-k32-d3@bn40', mkcase(448, 75, 3, 32, 100.0, 'f32', False, 4, [0, 448], [0, 75], 'c1img'),
        40, 'bn=40（每核 nq=2）')
    #  ② c7 同形状 fp16（`y` 走 `rawYf` = `oRAWH`）
    add('c7-m75-k32-d3-f16', mkcase(448, 75, 3, 32, 100.0, 'f16', False, 4, [0, 448], [0, 75], 'c7img'),
        20, 'fp16 主档')
    #  ③ c8 画像：fp16 · D2 · `by>1` · k=17（kk8=24 ⇒ `kk8 != kk` 支）
    add('c8-m256-k17-f16-by', mkcase(1024, 256, 2, 17, 100.0, 'f16', False, 4,
                                     [0, 1024], [0, 85, 170, 256], 'c8img'),
        20, 'c8 画像（4 批/核）')
    #  ④ `kk8 != kk` ∧ D3（`oPK32`/`oMKP` 支）
    add('k17-d3-m64', mkcase(1024, 64, 3, 17, 100.0, 'f32', False, 4, [0, 1024], [0, 64], 'k17d3'),
        20, 'kAli + D3')
    #  ⑤ **多批**：n=2048 ⇒ as=2048 ⇒ Tb=2 ⇒ m=8 拆 4 批（跨批覆写 `tmpB`）
    add('k25-n2048-m8', mkcase(2048, 8, 3, 25, 100.0, 'f32', False, 4, [0, 2048], [0, 8], 'k25n2k'),
        1, 'Tb=2 · 4 批')
    #  ⑥ **`rem = 1` 尾批**：m=5 ⇒ 批 1 rem=4、批 2 rem=1（`batchMask == false` 支，Δbar 贡献 0）
    add('k32-m5-rem1', mkcase(448, 5, 3, 32, 100.0, 'f32', False, 4, [0, 448], [0, 5], 'k32m5'),
        1, 'rem=1 尾批')
    #  ⑦ `ignSame = 1`（`n == m`）：整批 2 道 `PIPE_ALL`，毒化 lane 序号带 `q0`
    add('ign-m256-k32', mkcase(256, 256, 2, 32, 100.0, 'f32', True, 4, [0, 256], [0, 256], 'ign256'),
        20, 'ignSame=1')
    #  ⑧ 稀疏 `r = 6`：压实结果只有前几槽非空（尾部 `-1` 必须还在）
    add('sparse-r6-m64', mkcase(448, 64, 2, 32, 6.0, 'f32', False, 400, [0, 448], [0, 64], 'r6m64'),
        20, '稀疏 r=6')
    #  ⑨ 稠密 `r = 100`：`selv` 顶到 `nvu`（写外延必须由 `tmpB` 的 `as` 槽接住）
    add('dense-r100-m128', mkcase(448, 128, 3, 32, 100.0, 'f32', False, 4, [0, 448], [0, 128], 'd128'),
        20, '稠密 r=100')
    #  ⑩ 对照：`r = 0` ⇒ `!(a.r > 0)` 闸，**必须 decline**
    add('CTRL-r0-m64', mkcase(448, 64, 2, 32, 0.0, 'f32', False, 4, [0, 448], [0, 64], 'r0m64'),
        20, '对照：不进', False)
    #  ⑪ 对照：`nq = 64 > 16` ⇒ `kk8 == kk` 支的容量闸必须挡住
    add('CTRL-capblock-m64-k64', mkcase(1024, 64, 2, 64, 100.0, 'f32', False, 4,
                                        [0, 1024], [0, 64], 'capm64'),
        1, '对照：不进', False)
    return J


def main():
    eN = build_exe(NEW, 'new')
    eO = build_exe(OLD, 'old')
    JOBS = build_jobs()

    print('')
    print('== [v2068] 入口快路 A/B + 插桩计数：%s  vs  父包 %s ==' % (NEW, OLD))
    print('   PPROBE: bat=批循环次数 / remsum=Σrem / bm=整批掩码次数 / totsum=Σtot8')
    print('   shim  : bar=PipeBarrier / vec=向量 API / gmsk=GatherMask')
    print('   预期  : Δvec = -(Σrem-bat)   Δbar = -3*(Σrem-bat)   Δgmsk = 0   输出逐字节同')
    bad = 0
    fired = 0
    for name, c, bn, note, expect_in in JOBS:
        rO, sO = run_probe(eO, c, name[:12] + '_O', bn)
        rN, sN = run_probe(eN, c, name[:12] + '_N', bn)
        dbar = sN.get('bar', 0) - sO.get('bar', 0)
        dvec = sN.get('vec', 0) - sO.get('vec', 0)
        dgms = sN.get('gmsk', 0) - sO.get('gmsk', 0)
        bat, rsum = sO.get('bat', 0), sO.get('remsum', 0)
        bm = sO.get('bm', 0)
        pbar = -3 * (rsum - bat)
        pvec = -(rsum - bat)
        same = ab.cmp_bytes(rO, rN)
        tag = []
        if bat > 0:
            fired += 1
        if dgms != 0:
            tag.append('Δgmsk!=0')
        if bat > 0 and dbar != pbar:
            tag.append('Δbar≠%d' % pbar)
        if bat > 0 and dvec != pvec:
            tag.append('Δvec≠%d' % pvec)
        if same != 'OK':
            tag.append('字节不同')
        if bat == 0 and expect_in:
            tag.append('未进臂(应进)')
        if bat > 0 and not expect_in:
            tag.append('意外进臂')
        print('  %-24s bn=%-2d bat=%-3d remsum=%-4d bm=%-3d  bar %4d→%4d (Δ%+4d 预%+4d)'
              '  vec %5d→%5d (Δ%+4d 预%+4d)  %s'
              % (name, bn, bat, rsum, bm, sO.get('bar', 0), sN.get('bar', 0), dbar, pbar,
                 sO.get('vec', 0), sN.get('vec', 0), dvec, pvec,
                 'OK' if not tag else 'x ' + '/'.join(tag)))
        if VERBOSE:
            print('      gmsk %d→%d   totsum %d   hit %d/%d  [%s]'
                  % (sO.get('gmsk', 0), sN.get('gmsk', 0), sN.get('totsum', 0),
                     sN.get('hit', 0), sO.get('hit', 0), note))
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
