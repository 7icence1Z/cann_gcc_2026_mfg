# -*- coding: utf-8 -*-
"""v1931 专项门禁 —— 补两个"常设五门零覆盖"的洞。

## 为什么要有这个脚本（它存在的唯一理由）

常设五门（`_suite_vec` 29 / `_suite_cells` 8 / `_suite_seg` 13 / `v1032_pc … 40` 8 / `_prefire_check`）
只做 **A 列 vs B 列逐字节对拍**，没有一格：

1. **拿 `tools/radius_ref.py` 的 golden 比过**（`build/mprobe_ab.py` L53-59 明写多批不比 golden）；
2. **证明"新臂真的跑了"**（AGENTS §9-⑳ 与 §9 末尾两个实例：七门全绿而新分支触发次数 = 0）；
3. 覆盖 **`FP16 ∧ seg ∧ bx > 1`**（`build/HIDDEN_CASES_PLAYBOOK.md` §2.4 盲点 **B6**，也是最贵的一类）；
4. 覆盖 **c3 形状在判题拓扑 `bn=40`** 上的**执行路径**（c3 是 v1931 任务 1 的靶格）。

本脚本逐条补上，并对每一行都给出**可判真假**的断言。

## 两道断言

**① 语义**：`A 列（标量链，不定义 RADIUS_HAVE_VEC） == B 列（向量臂）`，且 **B 列 == golden**。
   - 多批（`bx>1`）用哪一格 golden？`probe_cells.py` 实测反解：把标量链输出与 71 格逐一比对，
     9 个边角用例（含单点批 / 空批 / `by>bx` 钳末批 / `ign-same` / 未对齐批起点）的**交集**只剩两格
     `wrap-attr-global-scan-beyondclamp` / `wrap-attr-global-scan-beyondfull` ⇒ 多批 golden 取前者。
   - 单批（`!seg`）取 `full-none-global-scan`（题面口径的全量扫 + 首 K 扫描序）。

**② 路径**：在 B 列源码里**内存注入**执行计数器（**不落盘、不改包内文件**），退出时打到 stderr：
   `segvec` / `segvecf16`（`RadiusRunSegVec` 进入次数）、`scalarq`（`RadiusScanQuery` 调用次数，= 掉进标量链的查询数）、
   `vghalf`（`RadiusVecGateScanHalf` 进入次数）、`grid` / `gridf16`（`RadiusGridScan` 进入次数）、
   `tabadds`（新造表 `Adds` 执行次数 ⇒ 证明 `v719` 形态的倍增真跑了）、`small`（`RadiusSmallDirect`）。
   断言：fp16 多批用例必须 `segvecf16>0 ∧ scalarq==0 ∧ vghalf==0`；c3 形状必须 `gridf16>0 ∧ scalarq==0`。

## 用法

    python -X utf8 -B build\\v1931_c3hidden\\test_v1931.py [包名，默认 v1931-c3-and-hidden]

判据：`RESULT: PASS`；任何一条断言失败都会打印期望/实际并以退出码 1 结束。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1931-c3-and-hidden'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_run_%s' % PKG)
os.makedirs(OUTD, exist_ok=True)
# 同 _suite_vec/_suite_seg：ab2dt 的用例文件是单一共享路径 ⇒ 按 PID 分文件，免并发串味
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CELL_SEG = 'wrap-attr-global-scan-beyondclamp'   # 多批口径（probe_cells.py 九用例交集，见文件头）
CELL_ONE = 'full-none-global-scan'               # 单批口径

# ---------------------------------------------------------------- 插桩（只在内存里）
DECL = '''
static long long g_c_segvec, g_c_segvecf16, g_c_scalarq, g_c_vghalf,
                  g_c_grid, g_c_gridf16, g_c_tabadds, g_c_small;
'''

REPORT = '''
struct V1931PathReporter {
    ~V1931PathReporter() {
        fprintf(stderr, "PATHS segvec=%lld segvecf16=%lld scalarq=%lld vghalf=%lld "
                        "grid=%lld gridf16=%lld tabadds=%lld small=%lld\\n",
                g_c_segvec, g_c_segvecf16, g_c_scalarq, g_c_vghalf,
                g_c_grid, g_c_gridf16, g_c_tabadds, g_c_small);
    }
};
static V1931PathReporter g_v1931_path_rep;
'''

# (锚点, 注入代码, 模式)：'before' = 紧插在锚点**之前**；'body' = 插在锚点之后最近的 `{` 之后
PATCHES = [
    ('    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);',
     '    ++g_c_segvec; if (FP16) { ++g_c_segvecf16; }', 'before'),
    ('        RadiusScanQuery<DD, FP16>(i, xb, xe, yb,', '        ++g_c_scalarq;', 'before'),
    ('__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,',
     '    ++g_c_vghalf;', 'body'),
    ('__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,',
     '    ++g_c_grid; if (FP16) { ++g_c_gridf16; }', 'body'),
    ('__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,',
     '    ++g_c_small;', 'body'),
    ('                Adds(ixi[L], ixi, (int32_t)(L * (uint32_t)st), (int32_t)m8);',
     '                ++g_c_tabadds;', 'before'),
]


def _inject(src, anchor, code, mode):
    n = src.count(anchor)
    assert n == 1, '插桩锚点不唯一: %r x%d' % (anchor, n)
    i = src.index(anchor)
    if mode != 'before':
        i = src.index('{', i + len(anchor)) + 1
    return src[:i] + '\n' + code + '\n' + src[i:]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if vec:
        for (anchor, code, mode) in PATCHES:
            core = _inject(core, anchor, code, mode)
    parts = [
        '// 自动生成，勿手改（build/v1931_c3hidden/test_v1931.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不定义 RADIUS_HAVE_VEC）',
        DECL if vec else '',
        core, drv,
        REPORT if vec else '',
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    s = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def parse_paths(err):
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('PATHS '):
            for it in ln[len('PATHS '):].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


# name, n, m, d, k, r, dtype, ign, half, px, py, golden_cell, invariants
#   invariants：dict 名 -> 'gt0' | 'eq0'（对 B 列计数器）
SEG = 'segvecf16'      # fp16 多批新臂
GRIDF16 = 'gridf16'

CASES = [
    # ---------- 任务 2 靶心：FP16 ∧ seg ∧ bx > 1（B6）----------
    ('f16-seg-b2-dense', 1025, 33, 2, 8, 2.0, 'f16', False, 4,
     [0, 512, 1025], [0, 17, 33],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0', small='eq0')),
    ('f16-seg-b3-d3-dense', 4097, 65, 3, 16, 2.0, 'f16', False, 4,
     [0, 1024, 2600, 4097], [0, 20, 41, 65],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-b2-k64-sparse', 20480, 28, 2, 64, 6.0, 'f16', False, 400,
     [0, 10240, 20480], [0, 14, 28],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-single-pt-batch', 4097, 33, 2, 8, 6.0, 'f16', False, 400,
     [0, 1, 4097], [0, 16, 33],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-empty-batch', 4097, 33, 2, 8, 6.0, 'f16', False, 400,
     [0, 0, 4097, 4097], [0, 16, 33],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-clamp-by4', 4097, 97, 3, 32, 6.0, 'f16', False, 400,
     [0, 2048, 4097], [0, 25, 48, 73, 97],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-ign-same', 2048, 2048, 2, 16, 6.0, 'f16', True, 400,
     [0, 1024, 2048], [0, 1024, 2048],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    ('f16-seg-b3-unaligned', 4097, 64, 3, 32, 2.0, 'f16', False, 4,
     [0, 1000, 2593, 4097], [0, 21, 43, 64],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    # k=32 / k=64 两档（B6 的判题形状是 K≥64 那一类，但也顺手把 k=32 钉住）
    ('f16-seg-b2-k32', 4097, 41, 2, 32, 1.0, 'f16', False, 4,
     [0, 2048, 4097], [0, 20, 41],
     dict(segvecf16='gt0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    # ---------- 回归对照：fp32 多批仍走原来那条（任务 2 不得弄坏它）----------
    ('f32-seg-b2-dense', 1025, 33, 2, 8, 2.0, 'f32', False, 4,
     [0, 512, 1025], [0, 17, 33],
     dict(segvec='gt0', segvecf16='eq0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    # ---------- 任务 1 靶格 c3：FP16 ∧ D=2 ∧ K≥64 ∧ !seg（n=16384、m≈1500、判题 blockDim=40）----------
    ('c3-shape-n16384-m1500-k64', 16384, 1500, 2, 64, 6.0, 'f16', False, 400,
     [0, 16384], [0, 1500],
     dict(gridf16='gt0', segvec='eq0', segvecf16='eq0', scalarq='eq0', vghalf='eq0', tabadds='gt0')),
    # ---------- c3 的对照：同形状但稀疏/稠密极端，确认造表与扫描都活着 ----------
    ('c3-shape-dense', 16384, 300, 2, 64, 100.0, 'f16', False, 4,
     [0, 16384], [0, 300],
     dict(gridf16='gt0', scalarq='eq0', tabadds='gt0')),
]


def main():
    print('== v1931 专项门禁：%s   (%d 个用例 × 2 列；多批 golden=%s / 单批 golden=%s) =='
          % (PKG, len(CASES), CELL_SEG, CELL_ONE))

    # ---- 静态断言：先证明"要测的那两处改动确实在这个文件里"（否则后面全是空跑）----
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    stat = [
        ('旧 64 位两项并写造表已删除', 'for (; e + 1u < ntab; e += 2u)' not in src),
        ('v719 形态的 Adds 倍增在包内（1 处）',
         src.count('Adds(ixi[L], ixi, (int32_t)(L * (uint32_t)st), (int32_t)m8);') == 1),
        ('倍增长度下取整（m8 = m & ~7，不越槽）',
         src.count('const uint32_t m8 = (uint32_t)(m & ~7u);') == 1),
        ('上取整 c8 形态只剩 RadiusSmallDirect 那一处',
         src.count('const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);') == 1),
        ('fp16 msk=7/15 分支在包内', src.count('const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7)') == 1),
        ('旧名 RadiusRunSegVecF32 已无调用点', 'RadiusRunSegVecF32<' not in src),
        ('fp16 多批路由条件在包内', src.count('if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256)') == 1),
    ]
    ok_static = True
    for (what, good) in stat:
        print('  [静态] %-34s %s' % (what, 'OK' if good else 'MISSING'))
        ok_static &= bool(good)
    if not ok_static:
        print('\nRESULT: FAIL   (静态断言失败)')
        return 1

    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    ngroups = 0
    for (name, n, m, d, k, r, dt, ign, half, px, py, inv) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = ab.np.random.default_rng(seed)
        gx = ab.cloud(rng, n, d, half)
        gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
        c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)
        cell = CELL_SEG if (len(px) > 2 or len(py) > 2) else CELL_ONE
        # 判题拓扑：ms 三格 blockDim=40；µs 四格 20 —— 两种都跑，互相印证路径与分区无关
        bns = [1] + ([40] if m >= 40 else [m])
        for bn in sorted(set(bns)):
            ngroups += 1
            oA = os.path.join(OUTD, '%s.%s.bn%d.A.txt' % (PKG, name, bn))
            oB = os.path.join(OUTD, '%s.%s.bn%d.B.txt' % (PKG, name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            tag = '%-26s bn=%-2d' % (name, bn)
            if rA is None or rB is None:
                print('  %s A/B 运行失败 A=%s B=%s' % (tag, eA, eB))
                bad += 1
                continue
            cnt = parse_paths(eB)
            msg = []
            good = True
            if rA != rB:
                lim = min(len(rA), len(rB))
                p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                msg.append('A!=B@%d' % p)
                good = False
            # golden 对拍（B 列；load_out 给的就是 (2, m*k)）
            g = ab.REF.golden(c, cell)
            got = ab.REF.load_out(oB)
            if got.shape != g.shape or not bool((got == g).all()):
                nd = int((got != g).sum()) if got.shape == g.shape else -1
                msg.append('golden 差 %d 槽' % nd)
                good = False
            # 路径断言
            for (key, want) in inv.items():
                v = cnt.get(key, -1)
                if (want == 'gt0' and not v > 0) or (want == 'eq0' and v != 0):
                    msg.append('%s=%d 应%s' % (key, v, '>0' if want == 'gt0' else '==0'))
                    good = False
            print('  %s %-5s segvec=%d/%d scalarq=%d vghalf=%d grid=%d/%d tabadds=%d %s'
                  % (tag, 'OK' if good else 'FAIL', cnt.get('segvec', -1), cnt.get('segvecf16', -1),
                     cnt.get('scalarq', -1), cnt.get('vghalf', -1), cnt.get('grid', -1),
                     cnt.get('gridf16', -1), cnt.get('tabadds', -1),
                     '' if good else ('  <<< ' + '; '.join(msg))))
            if not good:
                bad += 1
    print('')
    print('  （segvec=向量臂进入次数 / 后者是其中 fp16 的次数；scalarq=掉进标量链的查询数）')
    print('RESULT: %s   (%d 条断言组不一致 / 共 %d 组)'
          % ('PASS' if bad == 0 else 'FAIL', bad, ngroups))
    return 0 if bad == 0 else 1


sys.exit(main())
