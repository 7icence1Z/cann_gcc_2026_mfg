# =====================================================================
# [v2061] c6 排序快路门禁：`Sort32` + 两级 `MrgSort` 取代 `GatherMask(512)`
#
#   三列对拍（同一份用例、同一个驱动、同一个 shim，**只切一个开关**）：
#     G  列 = 不定义 `RADIUS_HAVE_VEC` ⇒ 出厂逐查询标量链（本仓唯一的本地 golden）
#     B  列 = 定义 `RADIUS_HAVE_VEC`  ⇒ 生产路径（c6 走新排序快路）
#     B0 列 = 同上，但把 `radius.cpp` 里的 `int32_t sortOK = 1;` **在 TU 文本里**改成
#             `int32_t sortOK = 0;` ⇒ 强制走 fail-closed 的 v2058 `GatherMask` 快路
#   判据：G == B == B0 逐字节相同（三列同解）＋ 排序桩 `viol == 0`
#         ＋ 机制证据 `sort32(B) > sort32(B0) > 0`（新快路真的执行了，不是被门挡掉）
#         ＋ 负向门用例 `sort32 == 0`（臂压根不进）
#
#   ⚠️ 为什么必须自己拼驱动：`build/research/2dtile/drv.cpp` **从不设置 `a.bn`/`a.bid`**，
#     而 `RadiusUbDirect` 的第一道门就是 `bid_u < bn_u`（fail-closed）⇒ 用原驱动这臂
#     一次都不会进（AGENTS §0.5 ⑳/§8.5 那一类"证据等于零"）。本脚本把 bn/bid 注入进去，
#     并把 `x`/`y`/`o0` 对齐到 32 B / 64 B（臂的另两道 fail-closed 门）。
#   ⚠️ `shim2dt.h` 没有排序模型（AGENTS「仪器现状」）⇒ 从 `build/v1932_sort32/shim_sort32.h`
#     逐字摘入排序桩（与 `build/v2056_gate/test_v2056.py` 同一段拼接手法），
#     `MrgSortSrcList` 的 4 参构造只在**本地桩文本**上补，不碰内核、不碰冻结文件。
#
#   用法： python -B build\v2061_c6_gate\gate_v2061.py [用例名子串 ...]
# =====================================================================
import importlib.util
import io
import os
import re
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2061-c6-sort32'
PARENT = 'v2058-t8-halo2d-ycast'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())   # AGENTS §8.3 并发不串味
REF = ab.REF

# =====================================================================
# 排序桩（逐字摘自 build/v1932_sort32/shim_sort32.h）
# =====================================================================
_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')          # 尾部那段 Cast 重载 shim2dt 已有，不能重复引入
# `shim2dt.h` 只有 half↔float 的 Cast；排序标定与 `negJ` 表要 `Cast(float←int32)`
_CAST2 = '\n'.join([
    '// [v2032] 补一条 `Cast(float←int32)`（shim2dt 只有 half↔float；逐字抄 v1932 尾段）',
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
SORT_STUB = (
    '\n// ---- [v2061] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）+ 它依赖的 UB 偏移 helper ----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _CAST2 + _s32[_i:_j] + '\n}\n')

# 真机 `MrgSortSrcList` 带 4 参构造；本仓桩只有聚合初始化 ⇒ 本地补一层等价适配
_S1 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n};')
_S2 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n'
       '    inline MrgSortSrcList() {}\n'
       '    inline MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, '
       'LocalTensor<T> c, LocalTensor<T> d) : src0(a), src1(b), src2(c), src3(d) {}\n};')
if SORT_STUB.count(_S1) != 1:
    raise SystemExit('MrgSortSrcList 锚点命中 %d 次（要求 1）' % SORT_STUB.count(_S1))
SORT_STUB = SORT_STUB.replace(_S1, _S2)
# 本包的 CSR 臂（血统 v2056）用的是真机 6 参重载 `MrgSort<T,false>(dst, srcList, cnt, snum, validBit, rep)`
# ⇒ 本地桩补一层转 `MrgSort4Info` 的等价适配（只改拼进 TU 的桩文本）
_M6 = """
template <typename T, bool isExhaustedSuspension = false>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = true;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = 0u; }
}
"""
_t = SORT_STUB.rstrip('\n')
if not _t.endswith('}'):
    raise SystemExit('SORT_STUB 尾部不是命名空间闭合')
SORT_STUB = _t[:-1] + _M6 + '}\n'

# =====================================================================
# 驱动：drv.cpp 文本 + 5 处定点补丁（bn/bid 注入、32 B/64 B 对齐、SORT 计数输出）
# =====================================================================
with io.open(ab.DRV, encoding='utf-8', newline='') as _f:
    DRV = _f.read()

_PATCH = [
    # (1) 输出缓冲 64 B 对齐（`a.o0 & 63` 是臂的 fail-closed 门）；canary 跟着移到 qb 上
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 16), 424242);\n'
     '    int64_t *qb = reinterpret_cast<int64_t *>(\n'
     '        (reinterpret_cast<uintptr_t>(big.data()) + 63u) & ~(uintptr_t)63u);\n'
     '    for (int64_t t = 0; t < 2 * E + 2 * PAD; ++t) { qb[t] = 424242; }'),
    ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
     '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());',
     '    std::vector<uint8_t> xal(c.xbuf.size() + 32u), yal(c.ybuf.size() + 32u);\n'
     '    const size_t xo = (size_t)((32u - (reinterpret_cast<uintptr_t>(xal.data()) & 31u)) & 31u);\n'
     '    const size_t yo = (size_t)((32u - (reinterpret_cast<uintptr_t>(yal.data()) & 31u)) & 31u);\n'
     '    std::memcpy(xal.data() + xo, c.xbuf.data(), c.xbuf.size());\n'
     '    std::memcpy(yal.data() + yo, c.ybuf.data(), c.ybuf.size());\n'
     '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(xal.data() + xo);\n'
     '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(yal.data() + yo);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;', '    __gm__ int64_t *o0 = qb + PAD;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (qb[(size_t)t] != 424242 || qb[(size_t)(2 * E + PAD + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = qb[(size_t)(PAD + t)]; }'),
    # (2) 核心：把 bn/bid 注入 `RadiusCoreArgs`（臂的分区依据 `bid/bn` 的唯一来源）
    ('        a.q0 = c.M * bid / bn;',
     '        a.bn = bn; a.bid = bid;\n        a.q0 = c.M * bid / bn;'),
    # (3) 排序桩计数器：清零 + 落盘（唯一能证明"新快路真跑了"的仪器）
    ('    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;',
     '    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;\n'
     '    AscendC::g_n_sort32 = 0; AscendC::g_n_mrgsort = 0; AscendC::g_viol = 0;'),
    ('    fprintf(stderr, "ST3 cmp=',
     '    fprintf(stderr, "SORTM sort32=%lld mrgsort=%lld viol=%lld\\n",\n'
     '            (long long)AscendC::g_n_sort32, (long long)AscendC::g_n_mrgsort,\n'
     '            (long long)AscendC::g_viol);\n    fprintf(stderr, "ST3 cmp='),
]
for _old, _new in _PATCH:
    if DRV.count(_old) != 1:
        raise SystemExit('drv.cpp 锚点命中 %d 次（要求 1）：%r' % (DRV.count(_old), _old[:60]))
    DRV = DRV.replace(_old, _new, 1)

SORT_OK_ANCHOR = '    int32_t  sortOK = 1;'


def compose(vec, tag, kernel=KERNEL, sortok=None):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    # 排序桩两个向量列都要（B0 列不调 Sort32，但驱动的计数器行要能编过）
    shim += SORT_STUB
    core = ab.SIM.extract_core(kernel)
    if os.environ.get('V2061_DBG'):
        # 仅调试：把标定结果与每批 fast 掩码喊出来（`V2061_DBG=1 python -B ... `）
        _o = '                fastMask |= (fm << (uint32_t)qb);'
        if core.count(_o) == 1:
            core = core.replace(_o, _o + '\n                fprintf(stderr, "DBG qb=%d fm=%llu pbase=%u kk=%d\\n",'
                                       ' (int)qb, (unsigned long long)fm, pbase, (int)kk32);')
        _o2 = '        PipeBarrier<PIPE_V>();\n    }\n\n    // 4. 逐组'
        if core.count(_o2) == 1:
            core = core.replace(_o2, '        fprintf(stderr, "DBG cal pbase=%u sortOK=%d\\n", pbase, (int)sortOK);\n'
                                     + _o2)
        _o3 = '    Gather(rJ, mdI, o8u, pbase, (uint32_t)kpad);'
        if core.count(_o3) == 1:
            core = core.replace(_o3, '    { static int _dbgn = 0; if (_dbgn < 2) { ++_dbgn;\n'
                                     '      for (int32_t _z = 0; _z < 10; ++_z) { fprintf(stderr,'
                                     ' "DBGZ kk=%d z=%d sc=%.9g id=%d\\n", (int)kk32, (int)_z,\n'
                                     '        (double)mdst.GetValue(2u * (uint32_t)_z),'
                                     ' mdI.GetValue(2u * (uint32_t)_z + 1u)); } } }\n' + _o3)
    if sortok == 0:
        if core.count(SORT_OK_ANCHOR) != 1:
            raise SystemExit('sortOK 锚点命中 %d 次（要求 1）' % core.count(SORT_OK_ANCHOR))
        core = core.replace(SORT_OK_ANCHOR, '    int32_t  sortOK = 0;   // ← 门禁改的：强制 fail-closed')
    parts = [
        '// 自动生成，勿手改（build/v2061_c6_gate/gate_v2061.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// G 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',
        core, DRV,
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
    print('  编译 OK: %s.exe  (%s)' % (tag, os.path.basename(kernel)))
    return exe


# =====================================================================
# 用例：c6 形状类 = D=2 ∧ fp32 ∧ 严格单批 ∧ !ignSame ∧ n∈[512,8192] ∧ k∈[1,32]
#   arm=1 ⇒ 期望 `RadiusUbDirect` 真进门（`sort32(B) > sort32(B0)`）
#   arm=0 ⇒ 期望连门都不进（`sort32 == 0`，负向门）
# =====================================================================
CASES = [
    # ---- ① 正向：k%8!=0 且 n 在 c6 分箱内（bn=1，快）----
    #   ⚠️ `m` 一律取 8 的倍数：`RadiusUbDirect` 的 o1 对齐门要求 `(m*k)*8 % 64 == 0`
    #      ⇔ `m*k % 8 == 0`；本包 k%8!=0 ⇒ **m 必须是 8 的倍数，否则整条臂连门都不进**
    #      （v2058 血统就有的前置条件，不是本包引入；`neg-emod8` 专门测它）。
    ('c6-n512-k7',      512,   32, 2,  7,   6.0, 400,  1, 1),
    ('c6-n512-k1',      512,   32, 2,  1,   6.0, 400,  1, 1),
    ('c6-n513-k15',     513,   32, 2, 15,   6.0, 400,  1, 1),
    ('c6-n1024-k31',   1024,  128, 2, 31,   6.0, 400,  1, 1),
    ('c6-n2048-k3',    2048,  128, 2,  3,   6.0, 400,  1, 1),
    ('c6-n4097-k31',   4097,   32, 2, 31,   6.0, 400,  1, 1),
    ('c6-n8192-k7',    8192,  128, 2,  7,   6.0, 400,  1, 1),
    ('c6-n8191-k31',   8191,   32, 2, 31,   6.0, 400,  1, 1),
    ('c6-dense-k7',    4097,  128, 2,  7,   2.0, 400,  1, 1),   # AGENTS §0.0：r=2.0 稠密是第一变量
    ('c6-sat-k7',      1024,  128, 2,  7, 100.0,   4,  1, 1),   # 顶满 K（每查询都填满 ⇒ 空槽为 0）
    ('c6-mid-k15',     4097,  128, 2, 15,   0.5, 400,  1, 1),
    # ---- ② 40 核（判题拓扑 bn=40）；m·k >= 65536 = host `wide_axis` 下 c6 的真实形态 ----
    ('c6-40c-n8192-k31', 8192, 4096, 2, 31, 6.0, 400, 40, 1),   # m*k = 126  976
    ('c6-40c-n4097-k31', 4097, 2112, 2, 31, 6.0, 400, 40, 1),   # m*k =  65  472 ≈ 门限下沿
    ('c6-40c-n1024-k7',  1024,  512, 2,  7, 6.0, 400, 40, 1),
    ('c6-40c-sat-k7',    2048,  512, 2,  7, 100.0, 4, 40, 1),
    # ---- ③ 负向门：臂必须不进门（`sort32 == 0`）----
    ('neg-emod8',        4097,   33, 2,  7,   6.0, 400,  1, 0),  # m*k%8!=0 ⇒ o1 未 64 B 对齐
    ('neg-k8',         4097,   32, 2,  8,   6.0, 400,  1, 0),   # k%8==0
    ('neg-k16',        1024,   32, 2, 16,   6.0, 400,  1, 0),
    ('neg-k32',        1024,   32, 2, 32,   6.0, 400,  1, 0),
    ('neg-k33',        1024,   32, 2, 33,   6.0, 400,  1, 0),   # k>32
    ('neg-n16384',    16384,   32, 2,  7,   6.0, 400,  1, 0),   # n>8192
    ('neg-r0',         4097,   32, 2,  7,   0.0, 400,  1, 0),   # r=0
    ('neg-40c-m40',    4097,   40, 2,  1,   6.0, 400, 40, 0),   # (m/bn)*k = 1 <= 7
]


def bnd_cases():
    """d2 == r2 **恰好**（必须命中，与 `CMPMODE::LE` 一致）与两侧各 1 ulp 的边界用例。

    键构造链是 `clamp(1e30*(d2-r2),0,1)`：`d2 == r2` 必须给 0（命中），
    `d2 = nextafter(r2,+inf)` 必须给正数（未命中）。这是 `GatherMask(CMPMODE::LE)` 与
    `Sort32` 键之间**唯一**可能分叉的地方 ⇒ 必须单列。
    """
    out = []
    n, m, k, r = 1024, 32, 7, 2.0
    rng = np.random.default_rng(20261201)
    gx = (rng.integers(-400, 401, size=(n, 2)) * np.float32(0.5)).astype(np.float32)
    gy = (rng.integers(-400, 401, size=(m, 2)) * np.float32(0.5)).astype(np.float32)
    gx[0] = np.float32(0.0)
    gy[0] = np.array([np.float32(r), np.float32(0.0)], np.float32)              # d2 == r2 ⇒ 命中
    gy[1] = np.array([np.float32(2.0000002), np.float32(0.0)], np.float32)      # 刚出界 ⇒ 未命中
    gy[2] = np.array([np.float32(1.9999998), np.float32(0.0)], np.float32)      # 刚在界内 ⇒ 命中
    c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
    out.append(('bnd-d2eqr2', c, n, m, 2, k, r, 1, 1))
    # 同一份点集、r 缩到刚好把 `d2 == r2` 那一族全排除（负对照）
    gx2 = gx.copy()
    gx2[0] = np.float32(0.0)
    c2 = REF._mk_case(gx2, gy, 1.9, k, [0, n], [0, m], ignore_same=False, dtype='f32')
    out.append(('bnd-r19', c2, n, m, 2, k, 1.9, 1, 1))
    return out


def main():
    if len(sys.argv) > 1:      # 调试用：只跑名称含给定子串的用例
        global CASES
        CASES = [c for c in CASES if any(t in c[0] for t in sys.argv[1:])]
        print('  [筛选] %d 个用例: %s' % (len(CASES), ', '.join(c[0] for c in CASES)))

    exeG = compose(False, 'G')
    exeB = compose(True, 'B')
    exe0 = compose(True, 'B0', sortok=0)

    items = [ab.case_of(nm, n, m, d, k, r, half=half) + (n, m, d, k, r, bn, arm)
             for (nm, n, m, d, k, r, half, bn, arm) in CASES]
    for (nm, c, n, m, d, k, r, bn, arm) in bnd_cases():
        items.append((nm, c, n, m, d, k, r, bn, arm))

    bad = 0
    print()
    print('  %-20s %6s %5s %2s %3s %6s %3s | %-6s %-6s | %s'
          % ('用例', 'n', 'm', 'd', 'k', 'r', 'bn', 'G==B', 'G==B0', 'sort32 B / B0  判定'))
    print('  ' + '-' * 104)
    for (nm, c, n, m, d, k, r, bn, arm) in items:
        res = {}
        for tag, exe in (('G', exeG), ('B', exeB), ('B0', exe0)):
            fo = os.path.join(OUTD, '_%s_%s.txt' % (nm, tag))
            raw, err = ab.run(exe, c, fo, bn)
            res[tag] = (raw, err)
        if any(res[t][0] is None for t in ('G', 'B', 'B0')):
            bad += 1
            for t in ('G', 'B', 'B0'):
                if res[t][0] is None:
                    print('  %-20s  %s 列崩溃：%s' % (nm, t, res[t][1][:160].replace('\n', ' | ')))
            continue
        eqGB = (res['G'][0] == res['B'][0])
        eqG0 = (res['G'][0] == res['B0'][0])
        canary = any('CANARY' in res[t][1] for t in ('G', 'B', 'B0'))
        cnt = {}
        for t in ('B', 'B0'):
            mm = re.search(r'SORTM sort32=(\d+) mrgsort=(\d+) viol=(\d+)', res[t][1])
            cnt[t] = (int(mm.group(1)), int(mm.group(2)), int(mm.group(3))) if mm else None
        sB, mB, vB = cnt['B']
        s0, m0, v0 = cnt['B0']
        note = []
        if not eqGB:
            note.append('G!=B')
        if not eqG0:
            note.append('G!=B0')
        if canary:
            note.append('越界写')
        if vB != 0 or v0 != 0:
            note.append('桩违规 %d/%d' % (vB, v0))
        if arm == 1:
            if not (sB > s0 > 0):
                note.append('快路没跑(sort32 B=%d B0=%d)' % (sB, s0))
            if mB != 5 * sB:
                note.append('MrgSort/Sort32 比 %d/%d' % (mB, sB))
        else:
            if sB != 0:
                note.append('负向门失效(sort32=%d)' % sB)
        ok = not note
        if not ok:
            bad += 1
        print('  %-20s %6d %5d %2d %3d %6.2f %3d | %-6s %-6s | %6d/%-6d %s'
              % (nm, n, m, d, k, r, bn, str(eqGB), str(eqG0), sB, s0,
                 'PASS' if ok else 'FAIL ' + ';'.join(note)))
    print()
    if bad == 0:
        print('RESULT: PASS  (%d 个用例：G == B == B0 逐字节相同 + 排序桩零违规 + 快路执行计数非零)'
              % len(items))
    else:
        print('RESULT: FAIL  (%d/%d 用例不通过)' % (bad, len(items)))
    print()
    print('GATE %s ON %s' % ('PASSED' if bad == 0 else 'FAILED', PKG))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
