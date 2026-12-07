# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""[v2068-us4-fast] `RadiusSmallDirect` 批内压实三段流水 + 整批单次预填：三列对拍 + 入口路真执行插桩。

## 本包改了什么（全部在 `op_kernel/radius.cpp` 的 `RadiusSmallDirect` 里；`cap` 一个字节不动）

  · 机制 1：压实落点从 `tmpf`(`oTT`，与 `tt` 同址 ⇒ 只能逐查询串行) 改成批内 `rem` 槽
    `tmpB`(`oRAW`，槽步长 `as`) ⇒ `rem` 条查询的 `Duplicate/GatherMask/Adds` 可以**分三段发射**；
  · 机制 2：`-1` 预填从"每查询 1 条 `Duplicate`(kk8)"改成"整批 1 条 `Duplicate`(tl = rem*as)"；
  · 屏障：每批 `3*rem → 3` 道 `PIPE_V`；逐查询 `PIPE_ALL` 本来就是 0（只有 `ignSame` 每批 2 道）。

## 三列（`SMALL_US = true` = 判题机 µs 四格真身）

  REF = 不定义 `RADIUS_HAVE_VEC`  ⇒ 逐查询标量链（语义参照）
  B   = v2058 内核 + 入口快路驱动 ⇒ **父包**在这一格的真实行为
  T   = v2068 内核 + 入口快路驱动 ⇒ 本包（驱动与 B **逐字相同**）

B/T 的驱动都复刻 `radius()` 入口快路（`entryFull = true`、`qa` 外扩、`(m*k) % 8 == 0`、
`maxNq*kpad0 <= 1024` / `nq <= 16 && nq*k <= 1024`），并 `alignas(64)` 化 `out`
（真机 GM 512 B 对齐；驱动的 `std::vector` 只有 16 B ⇒ 不复刻的话 64 B 接缝闸会让**所有**
`k%8!=0` 用例 decline，`v2059` 已在这条上踩过：那份 69 用例门里 `bat = 0`）。

判据：每个 (用例, bn) 上 **REF == B == T** 逐字节；T 列必须 `hit == bn`（每个有效核都真进
`RadiusSmallDirect`）且 `bat > 0`（批循环真执行）；`Σtot8` 必须等于独立算出的逐核窗口和
（AGENTS §9-⑳：只报"全绿"不合格，必须报执行计数）。

## 已知边界（不许当证据用）

  * 只证**语义 + 执行次数**，不证时间。任何 µs 一律 `[UNVERIFIED]`。
  * 本机无 NPU/CANN ⇒ 桩（`shim2dt.h`）无排序模型；`bn` 的拓扑是本机模拟的 `for (bid = 0..bn-1)`。
  * 本门不覆盖 tiling 解析（驱动直接调 `RadiusSmallDirect`）。

用法: python -X utf8 -B build/v2068_gate/gate_v2068.py [-v]
（本文件由 `build/v2068_gate/mk_gate_v2068.py` 从 `build/v2064_gate/gate_v2064.py` 生成）
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
VERBOSE = '-v' in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'build')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

NEW = 'v2069-t10-combo'
OLD = 'v2058-t8-halo2d-ycast'
KNEW = os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp')
KOLD = os.path.join(ROOT, 'ops', 'radius', OLD, 'op_kernel', 'radius.cpp')
for _p in (KNEW, KOLD):
    assert os.path.isfile(_p), _p

#   ===== 复用 v2059 的门禁库（用例构造器 + 排序桩，全部逐字同源，不复制常量）=====
GATE2059 = os.path.join(BUILD, 'v2059_us4_gate', 'gate_v2059.py')
_src = io.open(GATE2059, encoding='utf-8').read().replace('sys.exit(main())', 'GATE_LOADED = True')
G = {'__name__': 'gate_v2059_lib', '__file__': GATE2059}
exec(compile(_src, GATE2059, 'exec'), G)
ab = G['ab']
np = ab.np
mkcase = G['mkcase']
load_vec_cases = G['load_vec_cases']
load_seg_cases = G['load_seg_cases']
SORT_SHIM = G['SORT_SHIM']
#   本脚本自己的用例文件（按 PID 分文件，AGENTS §8.3：共享临时路径会串味）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

#   ===== 插桩（注入点在两包**逐字相同**的两行后面，只读计数）=====
ANCHOR_REM = ('const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);',
              'const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);'
              ' ++g_p_bat; g_p_remsum += (long long)rem;')
ANCHOR_CAST = ('Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);',
               'Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i); g_p_tot += (long long)tot8i;')

PROBE_HEAD = ('\nstatic long long g_p_bat = 0, g_p_remsum = 0, g_p_tot = 0;\n'
              'static long long g_p_hit = 0, g_p_decl = 0;\n')
PROBE_TAIL = ('\n#include <cstdio>\nnamespace { struct V2068Probe { ~V2068Probe() {\n'
              '  std::fprintf(stderr, "PPROBE bat=%lld remsum=%lld totsum=%lld hit=%lld decl=%lld",\n'
              '               g_p_bat, g_p_remsum, g_p_tot, g_p_hit, g_p_decl);\n'
              '  std::fputc(10, stderr); } } g_v2068probe; }\n')

#   ===== 驱动：复刻 `radius()` 入口快路，直接调 `RadiusSmallDirect(..., entryFull = true)` =====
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

#   `out` 必须 64 B 对齐（真机 GM 512 B 对齐；`std::vector<int64_t>` 只有 16 B）。
#   容量按本门最大 `E = m*k = 65600`（`_suite_vec` 的 `fullk64-d3-n1025`）留足。
DECL_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DECL_NEW = ('    alignas(64) static int64_t g_bigbuf[200000];\n'
            '    struct BigArr { int64_t *p; int64_t &operator[](size_t i) { return p[i]; }\n'
            '                    int64_t *data() { return p; } } big;\n'
            '    big.p = g_bigbuf;\n'
            '    if ((size_t)(2 * E + 2 * PAD) > 200000u) { std::fprintf(stderr, "BIGOVF\\n"); std::exit(9); }\n'
            '    for (size_t i = 0; i < (size_t)(2 * E + 2 * PAD); ++i) { big.p[i] = 424242; }')


# =====================================================================
#  UB 布局：从源码里**求值**（不信注释），与本脚本独立算的期望值对账
# =====================================================================
def ub_layout(path):
    txt = io.open(path, encoding='utf-8').read()
    i = txt.index('constexpr uint32_t NB = ')
    j = txt.index('static_assert(uEnd <=', i)
    blk = txt[i:j]
    env = {}
    order = []
    for ln in blk.split('\n'):
        code = ln.split('//')[0].strip()
        m = re.match(r'constexpr\s+uint32_t\s+(\w+)\s*=\s*([^;]+);$', code)
        if not m:
            continue
        name, expr = m.group(1), m.group(2).strip()
        expr = re.sub(r'(\d+)[uU]\b', r'\1', expr)
        val = eval(expr, {'__builtins__': {}}, dict(env))
        env[name] = int(val)
        order.append(name)
    return order, env


def report_layout(paths):
    print('== UB 布局（从源码 `constexpr` 链**求值**，不信注释）==')
    tabs = {}
    for tag, p in paths:
        order, env = ub_layout(p)
        tabs[tag] = env
        print('  [%s] %s' % (tag, os.path.basename(os.path.dirname(os.path.dirname(p)))))
        print('        uEnd = %d B = %.2f KB   (预算 192512 B，余 %d B)'
              % (env['uEnd'], env['uEnd'] / 1024.0, 192512 - env['uEnd']))
        print('        ' + '  '.join('%s=%d' % (n, env[n]) for n in order))
    return tabs


# =====================================================================
#  逐核窗口：复刻入口闸（`qa` 外扩 + 两道容量闸），验 Σnq == m / 无缝不重叠
# =====================================================================
def core_windows(m, k, bn):
    qa = 1 if (k % 8 == 0) else (2 if (k % 4 == 0) else (4 if (k % 2 == 0) else 8))
    kk8 = (k + 7) & ~7
    maxNq = (m + bn - 1) // bn + qa
    kAli = (k % 8 != 0)
    ze = m * k
    rows = []
    for bid in range(bn):
        raw0 = m * bid // bn
        raw1 = m * (bid + 1) // bn
        if raw0 >= raw1:
            rows.append((bid, raw0, raw1, 0, 0, 0, 0, 1))
            continue
        w0 = ((raw0 + qa - 1) // qa) * qa
        w1 = ((raw1 + qa - 1) // qa) * qa
        if w1 > m:
            w1 = m
        nq = w1 - w0
        if kAli:
            ok = 1 if ((ze % 8 == 0) and (maxNq * kk8 <= 1024) and nq * kk8 <= 1024) else 0
        else:
            ok = 1 if (nq <= 16 and nq * k <= 1024) else 0
        rows.append((bid, w0, w1, nq, nq * kk8, kk8, qa, ok))
    return rows, kk8, qa


def check_windows(name, m, k, bn, expect_all_ok):
    rows, kk8, qa = core_windows(m, k, bn)
    act = [r for r in rows if r[3] > 0]
    tot = sum(r[3] for r in act)
    seams = all(act[i][2] == act[i + 1][1] for i in range(len(act) - 1))
    okn = sum(r[7] for r in act)
    maxnq = max([r[3] for r in act], default=0)
    maxtot = max([r[4] for r in act], default=0)
    bad = []
    if tot != m:
        bad.append('Σnq=%d != m=%d' % (tot, m))
    if not seams:
        bad.append('窗口不无缝（相邻核 w1 != 下一核 w0）')
    if act and act[0][1] != 0:
        bad.append('首个有效核 w0=%d != 0' % act[0][1])
    if act and act[-1][2] != m:
        bad.append('末个有效核 w1=%d != m' % act[-1][2])
    if expect_all_ok and okn != len(act):
        bad.append('有核 ok=0（%d/%d）' % (okn, len(act)))
    return dict(name=name, m=m, k=k, bn=bn, nq_max=maxnq, tot8_max=maxtot, kk8=kk8, qa=qa,
                cores=len(act), ok=okn, sumnq=tot, seams=seams, bad=bad,
                totsum=sum(r[4] for r in act))


# =====================================================================
#  US4 段：专打新容量边界的形状（字段同 gate_v2059 的 US4 行）
# =====================================================================
US4A = [
    # ① 判题 c1 真身：`m=75 / k=32 / D=3 / n=448`（`al=448 ⇒ as=512 ⇒ Tb=4`）
    #    bn=20 ⇒ nq=4 = **刚好一整批**（本包主战场）；bn=40 ⇒ nq=2；bn=8 ⇒ nq=10（3 批）
    ('v2068-c1-m75-k32-d3-f32', 448, 75, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 75], (20, 40, 8)),
    # ② 判题 c7 真身：同形状但 **fp16**（`y` 走 `rawYf` = `oRAWH`，与 `tmpB`(oRAW) 不交叠）
    ('v2068-c7-m75-k32-d3-f16', 448, 75, 3, 32, 100.0, 'f16', False, 4,
     [0, 448], [0, 75], (20, 40, 8)),
    # ③ 判题 c8 画像：fp16 · D2 · `bx==1 ∧ by>1` 的 ptr_y（`qa=8` 外扩 ⇒ 每核 nq 差 1）
    ('v2068-c8-m256-k17-f16-byn3', 1024, 256, 2, 17, 100.0, 'f16', False, 4,
     [0, 1024], [0, 85, 170, 256], (20, 40)),
    # ④ `kk8 != kk` ∧ D3 ∧ rem=4：k=17 ⇒ kk8=24（`oPK32`/`oMKP` 支，含逐点裁剪写）
    ('v2068-k17-d3-m64', 1024, 64, 3, 17, 100.0, 'f32', False, 4,
     [0, 1024], [0, 64], (20, 40)),
    # ⑤ **多批**：as=2048（n=2048）⇒ Tb=2 ⇒ m=8 拆成 4 批（每批 2 槽，跨批覆写 `tmpB`）
    ('v2068-k25-n2048-m8', 2048, 8, 3, 25, 100.0, 'f32', False, 4,
     [0, 2048], [0, 8], (1, 20)),
    # ⑥ **`rem = 1` 尾批**：m=5 ⇒ 第 1 批 rem=4、第 2 批 rem=1（走 `batchMask == false` 支）
    ('v2068-k32-m5-n448-rem1', 448, 5, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 5], (1,)),
    # ⑦ `ignSame=1`（`n == m`）：整批 2 道 `PIPE_ALL`，毒化 lane 序号必须带 `q0`
    ('v2068-ign-m256-k32', 256, 256, 2, 32, 100.0, 'f32', True, 4,
     [0, 256], [0, 256], (20, 40)),
    # ⑧ 稀疏 `r=6`（命中 ≪ K）：压实结果只有前几槽非空，尾部 `-1` 必须还在
    ('v2068-sparse-r6-m64', 448, 64, 2, 32, 6.0, 'f32', False, 400,
     [0, 448], [0, 64], (20,)),
    # ⑨ 上下界：n=64（`tvN >= 64` 贴底，as=256 ⇒ Tb=4）与 n=2048（as=2048 ⇒ Tb=2）
    ('v2068-n64-m32-k32', 64, 32, 2, 32, 100.0, 'f32', False, 4,
     [0, 64], [0, 32], (20,)),
    # ⑩ 稠密（`r=100` ⇒ 每查询命中≈全点）：`GatherMask` 写外延 `selv` 顶到 `nvu=448 >> kk8=32`，
    #    这正是"不能直接压到 `cS` 行"的证据（写外延必须由 `tmpB` 的 `as` 槽接住）
    ('v2068-dense-r100-m128', 448, 128, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 128], (20,)),
    # ⑪ 对照：`r = 0` ⇒ `!(a.r > 0)` 闸，**必须 decline**，且 T 仍逐字节 == REF
    ('v2068-ctrl-r0-m64', 448, 64, 2, 32, 0.0, 'f32', False, 4,
     [0, 448], [0, 64], (20,)),
    # ⑫ 对照：k=64 ⇒ kk8=64、bn=1 时 nq=m=64 > 16 ⇒ **必须 decline**（`oO0I/oPK32` 越界保护）
    ('v2068-ctrl-capblock-m64-k64', 1024, 64, 2, 64, 100.0, 'f32', False, 4,
     [0, 1024], [0, 64], (1,)),
]

#   `hit` 的**预期**（1 = T 列每个有效核都进；0 = 必须 decline 的对照组）
EXPECT = {
    # `a.r > 0` 闸 ⇒ 整段 `(-1,-1)`，必须 decline 后仍与 REF 逐字节同
    'v2068-ctrl-r0-m64': 0,
    # `nq = 64 > 16`（`kk8 == kk` 支的父包容量闸）⇒ 必须 decline，否则 `oO0I/oPK32` 越界写
    'v2068-ctrl-capblock-m64-k64': 0,
}


def compose(col):
    """col: 'REF' | 'B' | 'T'。B/T 用同一份入口路驱动，只有内核包不同。"""
    kern = KNET[col]
    core = ab.SIM.extract_core(kern)
    for old, new in (ANCHOR_REM, ANCHOR_CAST):
        if core.count(old) != 1:
            raise SystemExit('%s: 注入点不唯一（%d）%s' % (col, core.count(old), old[:40]))
        core = core.replace(old, new)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new, what in ((DECL_OLD, DECL_NEW, 'out 缓冲声明'),):
        if drv.count(old) != 1:
            raise SystemExit('%s 不是恰好 1 处（%d）' % (what, drv.count(old)))
        drv = drv.replace(old, new)
    if col != 'REF':
        if drv.count(DRV_OLD) != 1:
            raise SystemExit('驱动 1 参调用不是恰好 1 处（%d）' % drv.count(DRV_OLD))
        drv = drv.replace(DRV_OLD, DRV_NEW)
    parts = [
        '// 自动生成，勿手改（build/v2068_gate/gate_v2068.py）  col=%s  pkg=%s' % (col, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        SORT_SHIM, PROBE_HEAD,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if col != 'REF' else '// REF 列：不定义 ⇒ 逐查询标量链',
        core, drv, PROBE_TAIL,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_gate_%s.exe' % col)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % col)
    print('  编译 OK: _gate_%s.exe  (内核 = %s)' % (col, KNET[col].split(os.sep)[-3]))
    return exe


KNET = {'REF': KNEW, 'B': KOLD, 'T': KNEW}


def run_probe(exe, case, name, bn, col='T'):
    o = os.path.join(OUTD, 'job_%s_%s.bin' % (re.sub(r'[^\w.-]', '_', name), col))
    raw, err = ab.run(exe, case, o, bn=bn)
    if raw is None:
        raise SystemExit('跑挂了: %s bn=%d\n%s' % (name, bn, err))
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
    for need in ('bat', 'hit', 'decl', 'totsum'):
        d.setdefault(need, 0)
    return raw, d


def main():
    vec = load_vec_cases()
    seg = load_seg_cases()
    print('=' * 100)
    print('[v2068-us4-fast] `RadiusSmallDirect` 三段流水：三列对拍 + 入口路真执行插桩')
    print('=' * 100)
    for tag, p in (('B=v2058', KOLD), ('T=v2068', KNEW)):
        b = open(p, 'rb').read()
        print('  %s  %8d B  md5=%s' % (tag, len(b), hashlib.md5(b).hexdigest()))
    tabs = report_layout([('B', KOLD), ('T', KNEW)])
    tb, tt = tabs['B'], tabs['T']
    print('  Δ(oO0I)=%+d  Δ(oO1I)=%+d  Δ(oO0)=%+d  Δ(oO1)=%+d  Δ(oMKP)=%+d  Δ(oPK32)=%+d  Δ(oYDC)=%+d'
          % tuple(tt[n] - tb[n] for n in ('oO0I', 'oO1I', 'oO0', 'oO1', 'oMKP', 'oPK32', 'oYDC')))
    print('  Δ(uEnd)=%+d B  ⇒ %.2f KB -> %.2f KB（预算 188 KB，余 %d B）'
          % (tt['uEnd'] - tb['uEnd'], tb['uEnd'] / 1024.0, tt['uEnd'] / 1024.0, 192512 - tt['uEnd']))
    assert set(tt) == set(tb), '两包布局变量名不同'
    assert tt['oO0'] == tb['oO0'], 'oO0 偏移必须与父包逐字节相同'
    assert tt['uEnd'] <= 188 * 1024, 'uEnd 越 188 KB'

    #   ---- 逐核窗口自检（AGENTS §9-⑳：报每核 ok 计数 + Σnq == m）----
    print('')
    print('== 逐核窗口自检（`qa` 外扩 + 两道容量闸；判题拓扑 bn=8/20/40）==')
    wrows = []
    wmap = {}
    for (name, n, m, d, k, r, dt, ign, half, px, py, bns) in US4A:
        for bn in bns:
            exp = 1 if EXPECT.get(name, 1) else 0
            wr = check_windows(name, m, k, bn, exp == 1 and (m * k) % 8 == 0)
            wrows.append(wr)
            wmap[(name, bn)] = wr
            print('  %-34s bn=%-2d k=%-2d kk8=%-2d qa=%d 有效核=%-2d ok=%-2d nq_max=%-2d tot8_max=%-4d '
                  'Σnq=%-4d %s' % (wr['name'], bn, k, wr['kk8'], wr['qa'], wr['cores'], wr['ok'],
                                   wr['nq_max'], wr['tot8_max'], wr['sumnq'],
                                   'OK' if not wr['bad'] else 'BAD ' + ';'.join(wr['bad'])))
    wbad = [w for w in wrows if w['bad']]
    print('  逐核窗口：%d/%d 通过' % (len(wrows) - len(wbad), len(wrows)))

    #   ---- 三列对拍 ----
    print('')
    print('== 三列对拍（REF = 标量链 / B = v2058 / T = v2068；B/T 都走入口快路 entryFull=true）==')
    ex = {'REF': compose('REF'), 'B': compose('B'), 'T': compose('T')}

    jobs = []
    for (name, n, m, d, k, r, dt, ign, same, half) in vec:
        seed = (zlib.crc32(name.encode()) & 0xFFFF) + 7
        _n, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        jobs.append(('vec:' + name, c, 1, None))
    for (name, n, m, d, k, r, dt, ign, half, px, py, bn) in seg:
        c = mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
        for b in sorted({bn, 8}):
            jobs.append(('seg:' + name, c, b, None))
    for (name, n, m, d, k, r, dt, ign, half, px, py, bns) in US4A:
        c = mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
        for b in bns:
            jobs.append((name, c, b, 1 if EXPECT.get(name, 1) else 0))

    bad = []
    npass = 0
    hit_rows = []
    for (name, c, bn, exp) in jobs:
        outs, pr = {}, {}
        for col in ('REF', 'B', 'T'):
            raw, d = run_probe(ex[col], c, name, bn, col)
            outs[col] = raw
            pr[col] = d
        ok = (outs['REF'] == outs['B'] == outs['T'])
        note = ''
        if not ok:
            for a, b in (('REF', 'B'), ('B', 'T'), ('REF', 'T')):
                if outs[a] != outs[b]:
                    ta, tb2 = ab.toks(outs[a]), ab.toks(outs[b])
                    p = next((i for i in range(min(len(ta), len(tb2))) if ta[i] != tb2[i]),
                             min(len(ta), len(tb2)))
                    note += ' %s!=%s@%d' % (a, b, p)
        #   执行证据：T 的 hit / bat 必须 > 0（除对照组）
        ev = 'hit=%d bat=%d totsum=%d' % (pr['T']['hit'], pr['T']['bat'], pr['T']['totsum'])
        evb = 'B:hit=%d' % pr['B']['hit']
        want_hit = (exp is None) or (exp == 1)
        if exp == 0:
            if pr['T']['hit'] != 0 or pr['T']['bat'] != 0:
                ok = False
                note += ' 对照组竟然进臂(T.hit=%d)' % pr['T']['hit']
        elif exp == 1 and pr['T']['hit'] <= 0:
            ok = False
            note += ' T 未进臂(hit=0)'
        elif exp == 1 and pr['T']['bat'] <= 0:
            ok = False
            note += ' T 批循环未执行(bat=0)'
        allcore = (exp == 1) and ((name, bn) in wmap)
        ncore = wmap[(name, bn)]['cores'] if ((name, bn) in wmap) else bn
        nblk = min(int(wmap[(name, bn)]['m']), bn) if ((name, bn) in wmap) else bn
        if allcore and pr['T']['decl'] != nblk - ncore:
            ok = False
            note += ' bn=%d 空核 %d != 启动块 %d-有效核 %d' % (bn, pr['T']['decl'], nblk, ncore)
        if allcore and pr['T']['hit'] != ncore:
            ok = False
            note += ' bn=%d 进臂核数 %d != 有效核 %d' % (bn, pr['T']['hit'], ncore)
        #   交叉核对：函数内 `Cast(o0i, ft, ...)` 的 `tot8` 之和必须等于「逐核窗口」独立算出来的 Σ
        if exp == 1 and (name, bn) in wmap:
            want = wmap[(name, bn)]['totsum']
            if pr['T']['totsum'] != want:
                ok = False
                note += ' T 的 Σtot8=%d != 窗口算 %d' % (pr['T']['totsum'], want)
            if pr['B']['hit'] > 0 and pr['B']['totsum'] != want:
                ok = False
                note += ' B 的 Σtot8=%d != 窗口算 %d' % (pr['B']['totsum'], want)
        if ok:
            npass += 1
        else:
            bad.append((name, bn, note))
        if exp is not None:
            hit_rows.append((name, bn, pr['T']['hit'], pr['B']['hit'], pr['T']['bat'],
                             pr['T']['totsum']))
        if VERBOSE or not ok:
            print('  %-38s bn=%-2d %-5s %s | %s%s' % (name, bn, ok, ev, evb, note))

    print('')
    print('== 执行证据（T = v2068；B = v2058 同一驱动同一用例）==')
    print('  %-38s %-3s %-8s %-8s %-8s %-10s' % ('case', 'bn', 'T.hit', 'B.hit', 'T.bat', 'T.Σtot8'))
    for (name, bn, th, bh, bat, tots) in hit_rows:
        print('  %-38s %-3d %-8d %-8d %-8d %-10d' % (name, bn, th, bh, bat, tots))

    print('')
    print('== 汇总 ==')
    print('  对拍: %d/%d 通过（共 %d 个 (用例,bn) × 3 列）' % (npass, len(jobs), len(jobs)))
    print('  逐核窗口: %d/%d 通过' % (len(wrows) - len(wbad), len(wrows)))
    if bad:
        print('  失败项:')
        for (name, bn, note) in bad:
            print('    %-38s bn=%-2d %s' % (name, bn, note))
    fails = len(bad) + len(wbad)
    print('')
    print('RESULT: %s' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))
    print('  注：本机无 NPU/CANN ⇒ 只证语义与执行次数；任何 µs/收益一律 [UNVERIFIED]。')
    return 0 if fails == 0 else 1


sys.exit(main())
