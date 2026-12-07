# -*- coding: utf-8 -*-
"""[v2064-us4-bd8-cap2k] µs 四格 `cap 20 → 8` 的**唯一**本地判据：三列对拍 + 入口路真执行插桩。

## 本包改了哪两件事（同一件事的两半，不能拆）

  ① `op_host/radius.cpp`：µs 四格 `cap = 20 → 8`（`wide_axis` 为真的 ms 四格一个字节不动）；
  ② `op_kernel/radius.cpp`：`RadiusSmallDirect` 的每核槽容量 `1024 → 2048`
     （`nq <= 16` → `nq <= 64`、`tot8 <= 1024` → `tot8 <= 2048`）+ UB 布局同步 + 入口快路两道闸。

为什么②不可省：`bn = 8 ⇒ nq = ceil(m/8)`，c8 的 `m` 可达 512 ⇒ `nq = 64`、`k = 32 ⇒ tot8 = 2048`
⇒ 只改①会让 c8 在 §5 那道闸口**静默退回** `Process()` 慢路，收益归零（而 c1/c7 `m = 75 ⇒ nq = 10` 照样进）。

## 三列（`SMALL_US = true` = 判题机 µs 四格真身）

  REF = 不定义 `RADIUS_HAVE_VEC`          ⇒ 逐查询标量链（语义参照）
  B   = v2058 内核 + 入口路驱动            ⇒ **父包**在这一格的真实行为
  T   = v2064 内核 + 入口路驱动            ⇒ 本包

B/T 两列的驱动**逐字相同**：都复刻 `radius()` 入口快路（`entryFull = true`、`qa` 外扩对齐、
`(m*k) % 8 == 0`、`maxNq*kpad0 <= 2048`），并 `alignas(64)` 化 `out`（真机 GM 512 B 对齐；
驱动的 `std::vector` 只有 16 B ⇒ 不复刻的话 64 B 接缝闸会让**所有** `k%8!=0` 用例 decline，
`v2059` 已在这条上踩过：那份 69 用例门里 `bat = 0`）。

判据：每个 (用例, bn) 上 **REF == B == T** 逐字节；T 列必须 `hit > 0`（真进 `RadiusSmallDirect`）
且 `bat > 0`（批循环真执行）——"全绿但没跑"不算（AGENTS §9-⑳）。

## 用例矩阵

  * VEC 29 条（`build/_suite_vec.py` 逐字抽取，`bx=by=1`）× bn=1；
  * SEG 13 条（`build/_suite_seg.py`，含 px/py、空批、`r=0`、顶满 K、`ign+same`）× 各自 bn + bn=8；
  * **US4 25 条**（本脚本自造，专打新容量的边界）× bn ∈ {8, 20, 40}：
    `m ∈ {75, 240, 256, 320, 512}`（⇒ `nq = ceil(m/8) ∈ {10, 30, 32, 40, 64}`）、
    `k ∈ {8, 9, 17, 25, 32, 64}`（⇒ `kk8 ∈ {8, 16, 24, 32, 64}`、`tot8 = nq*kk8` 覆盖
    `192 … 2048` 全档，含**贴顶 2048** 与**越界 4096**（后者必须 decline）、
    c1/c7 画像 `m = 75`、c8 画像 `fp16 / by>1`、`ign+same`、`r=0`、稀疏 `r=6`。

## 已知边界（不许当证据用）

  * 只证**语义 + 执行次数**，不证时间。任何 µs 一律 `[UNVERIFIED]`。
  * 本机无 NPU/CANN ⇒ 桩（`shim2dt.h`）无排序模型；`bn=8/20/40` 的**拓扑**是本机模拟的
    `for (bid = 0..bn-1)`，不是真机 8 核并发（真机的跨核 32 B 写冲突由 64 B 接缝闸保证，见 §5）。
  * 驱动直接调 `RadiusSmallDirect`，**不经过** `radius()` 的 tiling 解析；`tvBx/tvBy/tvN/...`
    的取值由本脚本按 `RadiusCoreArgs` 复刻（与入口闸同式）。

用法: python -X utf8 -B build/v2064_gate/gate_v2064.py [-v]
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

NEW = 'v2064-us4-bd8-cap2k'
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
PROBE_TAIL = ('\n#include <cstdio>\nnamespace { struct V2064Probe { ~V2064Probe() {\n'
              '  std::fprintf(stderr, "PPROBE bat=%lld remsum=%lld totsum=%lld hit=%lld decl=%lld",\n'
              '               g_p_bat, g_p_remsum, g_p_tot, g_p_hit, g_p_decl);\n'
              '  std::fputc(10, stderr); } } g_v2064probe; }\n')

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
              const bool capOK = kAli ? (((ze & 7LL) == 0LL) && (maxNq * kp0 <= 2048LL))
                                      : ((w1 - w0) <= 64LL && (w1 - w0) * c.K <= 2048LL);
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
            ok = 1 if ((ze % 8 == 0) and (maxNq * kk8 <= 2048) and nq * kk8 <= 2048) else 0
        else:
            ok = 1 if (nq <= 64 and nq * k <= 2048) else 0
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
    # ① `kk8 == kk` 支的三档：nq = 32 / 40 / 64（旧闸 16 全部进不去，新闸全进）
    ('v2064-m256-k32-nq32', 1024, 256, 2, 32, 100.0, 'f32', False, 4,
     [0, 1024], [0, 256], (8, 20, 40)),
    ('v2064-m320-k32-nq40', 1024, 320, 2, 32, 100.0, 'f32', False, 4,
     [0, 1024], [0, 320], (8, 20, 40)),
    # ② **贴顶**：m=512 · k=32 ⇒ nq=64、tot8=2048（`oO0I/oO0/cS/qv` 全部刚好写满）
    ('v2064-m512-k32-nq64-tot8-2048', 2048, 512, 2, 32, 100.0, 'f32', False, 4,
     [0, 2048], [0, 512], (8, 20, 40)),
    # ③ 同一形状 fp16（c8 画像：fp16 · D2 · bx==1 ∧ by>1）
    ('v2064-m512-k32-f16-byn3', 1024, 512, 2, 32, 100.0, 'f16', False, 4,
     [0, 1024], [0, 170, 341, 512], (8, 40)),
    # ④ `kk8 != kk` 支：k=17 ⇒ kk8=24、nq=64 ⇒ tot8=1536（`oPK32`/`oMKP` 的 2048 容量用上）
    ('v2064-m512-k17-nq64-tot8-1536', 1024, 512, 2, 17, 100.0, 'f32', False, 4,
     [0, 1024], [0, 512], (8, 20, 40)),
    # ⑤ `kk8 != kk` 支的 D3：nq*D = 64*3 = 192 <= YN=384（批量 y-DMA 仍命中）
    ('v2064-m512-k17-d3-nq64', 2048, 512, 3, 17, 100.0, 'f32', False, 4,
     [0, 2048], [0, 512], (8, 40)),
    # ⑥ k=9 ⇒ kk8=16、nq=64 ⇒ tot8=1024；k=8 ⇒ kk8=8、D3 ⇒ nq*D=192
    ('v2064-m512-k9-nq64', 512, 512, 2, 9, 100.0, 'f32', False, 4,
     [0, 512], [0, 512], (8, 40)),
    ('v2064-m512-k8-d3-nq64', 1024, 512, 3, 8, 100.0, 'f32', False, 4,
     [0, 1024], [0, 512], (8, 40)),
    # ⑦ `qa = 8` 的窗口外扩：m=240 · k=25（奇数）⇒ 每核 nq ∈ {24,32}，合计仍 = 240
    ('v2064-m240-k25-qa8', 1024, 240, 2, 25, 100.0, 'f32', False, 4,
     [0, 1024], [0, 240], (8, 20, 40)),
    # ⑧ 判题 c1（fp32 D3 m=75）/ c7（fp16 D3 m=75）画像：nq = 9~10（新旧闸都进）
    ('v2064-c1-m75-k32-d3', 448, 75, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 75], (8, 20, 40)),
    ('v2064-c7-m75-k17-d3-f16', 448, 75, 3, 17, 100.0, 'f16', False, 4,
     [0, 448], [0, 75], (8, 20, 40)),
    # ⑨ **越界对照**：m=512 · k=64 ⇒ tot8 = 64*64 = 4096 > 2048 ⇒ 必须 decline（hit=0）
    ('v2064-capblock-m512-k64', 1024, 512, 2, 64, 100.0, 'f32', False, 4,
     [0, 1024], [0, 512], (8,)),
    # ⑩ `ign + same`（n == m）：`j == i` 是全局号，nq=64 下毒化 lane 序号必须带 `q0`
    ('v2064-ign-same-m512', 512, 512, 2, 32, 100.0, 'f32', True, 4,
     [0, 512], [0, 512], (8, 40)),
    # ⑪ `r = 0`：整段 `(-1,-1)`；`a.r > 0` 闸 ⇒ 必须 decline 且 T 仍 == REF
    ('v2064-r0-m512-k17', 448, 512, 2, 17, 0.0, 'f32', False, 4,
     [0, 448], [0, 512], (8,)),
    # ⑫ 稀疏 `r=6`（命中 ≪ K）：nq=64 的压实结果只有前几槽非空
    ('v2064-sparse-m512-k32', 2048, 512, 2, 32, 6.0, 'f32', False, 400,
     [0, 2048], [0, 512], (8,)),
    # ⑬ 下界 / 上界：n=64（入口 `tvN >= 64` 贴底）与 n=2048（贴顶）
    ('v2064-n64-m128-k32', 64, 128, 2, 32, 100.0, 'f32', False, 4,
     [0, 64], [0, 128], (8,)),
    ('v2064-n2048-m512-k32', 2048, 512, 2, 32, 100.0, 'f32', False, 4,
     [0, 2048], [0, 512], (8,)),
]

#   `hit` 的**预期**（1 = T 列每个有效核都进；0 = 必须 decline 的对照组）
EXPECT = {
    # `tot8 = 64*64 = 4096 > 2048` ⇒ 新闸必须挡住（否则 `oO0I/oPK32` 越界写）
    'v2064-capblock-m512-k64': 0,
    # `a.r > 0` 闸 ⇒ 整段 `(-1,-1)`，必须 decline 后仍与 REF 逐字节同
    'v2064-r0-m512-k17': 0,
    # ⚠️ c7 画像这条 **m=75 ∧ k=17 ⇒ m*k = 1275，`1275 % 8 = 3`** ⇒ 入口快路的
    #   `(m*k) % 8 == 0`（o1 行首 64 B 接缝）不成立 ⇒ 整核 decline。这是**既有**约束，
    #   与 cap 无关（`cap=20` 时代同样 decline）⇒ 用它当"新闸没放宽语义"的对照。
    'v2064-c7-m75-k17-d3-f16': 0,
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
        '// 自动生成，勿手改（build/v2064_gate/gate_v2064.py）  col=%s  pkg=%s' % (col, col),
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
    print('[v2064-us4-bd8-cap2k] µs 四格 `cap 20 → 8`：三列对拍 + 入口路真执行插桩')
    print('=' * 100)
    for tag, p in (('B=v2058', KOLD), ('T=v2064', KNEW)):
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
    print('== 三列对拍（REF = 标量链 / B = v2058 / T = v2064；B/T 都走入口快路 entryFull=true）==')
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
        if bn == 8 and exp == 1 and pr['T']['decl'] > 0:
            ok = False
            note += ' bn=8 有核 decline(decl=%d)' % pr['T']['decl']
        if bn == 8 and exp == 1 and pr['T']['hit'] != bn:
            ok = False
            note += ' bn=8 进臂核数 %d != bn %d' % (pr['T']['hit'], bn)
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
        if exp is not None and bn == 8:
            hit_rows.append((name, bn, pr['T']['hit'], pr['B']['hit'], pr['T']['bat'],
                             pr['T']['totsum']))
        if VERBOSE or not ok:
            print('  %-38s bn=%-2d %-5s %s | %s%s' % (name, bn, ok, ev, evb, note))

    print('')
    print('== bn=8 执行证据（T = v2064；B = v2058 同一驱动同一用例）==')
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
    print('  注：本机无 NPU/CANN ⇒ 只证语义与执行次数；`t0(8) ≈ 4.116 µs` 是'
          '`t0(1)=3.547 / t0(20)=5.090` 的线性外推 [UNVERIFIED]。')
    return 0 if fails == 0 else 1


sys.exit(main())
