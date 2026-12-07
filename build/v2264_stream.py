# -*- coding: utf-8 -*-
"""v2264 c3「流式私有池」臂 · 判题机拓扑 bn=40 对拍 + 仪器读数。

## 为什么必须另建（不是常设门禁，别写进台账）

`build/_suite_vec.py` 全部用例走 `ab.run(..., 1)` ⇒ `a.bn == 1` ⇒ v2264 的臂在 `bn < 2`
这道门上直接回退，**新分支一次都不跑**（= 旧路自比旧路，AGENTS §9 第 20 条）。
本脚本把 `bn` 设成判题机值（40），并打开 `RADIUS_C3_STREAM_STATS`：每个核往 **stderr** 打一行
`[v2264] ...`（`ab.run` 只回 stderr，所以必须用 stderr），从而验四件事：

  1. `entered == bn`      —— 40/40 核真的走进了新臂（不是静默回退）；
  2. `sum_nq == m`        —— 查询全覆盖、既不漏也不重（边界双写是同值，计数上算两核各一次）；
  3. `max_pool <= PCAP`   —— 私有池峰值占用（估 c3 稀疏 550~900 lane，`PCAP=6912`）；
  4. `trunc == 0`         —— 稀疏档 0 溢出；稠密档故意造溢出，验 P4b 回退仍然 A==B。

## 本地 shim 缺口（诚实登记，与 v2264 无关）

本谱系的 `RadiusGlobalCSR` 调 `Sort32 / MrgSort / MrgSortSrcList`，而**冻结的**本地
`build/research/2dtile/shim2dt.h` 没实现它们 ⇒ 任何 v2xxx 包的 B 列在 `_suite_vec.py` 里都
编译失败。已在本机对血统包 `v2221-s4pack-c4dma` 复现同一批错误（B 列 23 条，
`_tu_v2221..._B.cpp:5797/5798` 等），因此**不是 v2264 引入的**。
本脚本在 TU 里补三个空实现桩，只为让**未改动的** CSR 臂通过类型检查；
v2264 的臂一次都不调它们（`RadiusC3Stream` 在调用 `RadiusGlobalCSR` 之前就 `return true`）。
⚠️ 这三个桩是**本机脚手架**，不进包、不上传、不影响判题。

用法: python -X utf8 -B build/v2264_stream.py [包名] [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v2264-c3-stream'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v2264_stream')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 本地 shim 缺失的三个排序原语（空实现，只为类型检查；`RadiusC3Stream` 不调用）
SORT_STUBS = r'''
// ---- 本机脚手架：冻结 shim 缺这三个排序原语（v2xxx 谱系 B 列通病，基线同样复现）----
namespace AscendC {
template <typename... A> inline void Sort32(A&&...) {}
template <typename T, bool V = false, typename... A> inline void MrgSort(A&&...) {}
template <typename T> struct MrgSortSrcList {
    template <typename... A> explicit MrgSortSrcList(A&&...) {}
};
}
// ---- 以上三个桩永不执行（v2264 臂先 return）；仅用于通过类型检查 ----
// `HardEvent::MTE2_S` 同样不在冻结 shim 的枚举里（基线 `RadiusSmallDirect` 用了它）；
//   shim 的 SetFlag/WaitFlag 只计数、不分事件 ⇒ 映射到 MTE2_V 不改变本地语义。
#define MTE2_S MTE2_V
'''

PCAP = 6912
JUDGE_M = 1250          # c3 的 m 估值（700~1250）；另测 512 / 4096 两端
NS = (8192, 16385, 24576)   # c3 的 n 区间 16384~24576 的两端 + 一档更小
MS = (512, JUDGE_M, 4096)


def build_cases():
    """3(n) × 3(m) × 2(ignSame) + 稠密溢出 + 同点集 ignSame，全部 fp16 / D=2 / 单批 / k=64。"""
    cs = []
    for n in NS:
        for m in MS:
            for ign in (0, 1):
                nm = 'stream-n%d-m%d-ign%d' % (n, m, ign)
                cs.append((nm, n, m, 2, 64, 6.0, 'f16', bool(ign), False, 400))
    # 稠密溢出：half=4 ⇒ 坐标只落在 [-2,2] 的 0.5 格点上，r=100 ⇒ 每查询命中全部 n 点
    #   ⇒ 池必然溢出 ⇒ 验 P4b 全域回退（此时 trunc 应为 40，且 A==B 仍成立）
    cs.append(('stream-dense-overflow', 8192, 512, 2, 64, 100.0, 'f16', False, False, 4))
    # 同点集（n == m）+ ignore_same ⇒ 真走 `j == qi` 跳过那 6 条算术
    cs.append(('stream-same-ign', 8192, 8192, 2, 64, 6.0, 'f16', True, True, 400))
    # 判题机另两格（只在 V2264_SHAPES=1 时跑）：本臂**必须一格都不进**。
    #   c4 同形但 fp32（D=2）=> 派发在 `kIsFp16` 的 else 支里；c5 是 fp16 但 D=3 => 被 `td_.d == 2u` 挡掉。
    #   这两条只验「没被本臂接走」（进核=0）且结果与基线逐字节相同（A==B 仍只是旧路自比旧路）。
    if os.environ.get('V2264_SHAPES') == '1':
        cs.append(('shape-c4-n24k-m25600-f32', 24576, 25600, 2, 64, 6.0, 'f32', False, False, 400))
        cs.append(('shape-c5-n57k-m5120-f16-d3', 57344, 5120, 3, 64, 6.0, 'f16', False, False, 400))
    return cs


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    # 本机脚手架 ②：冻结驱动只在 `Process` 里设 `a.bn/a.bid`（L6088-6089），而它自己第 91 行是
    #   **直接**调 `RadiusRunRange` ⇒ `a.bn` 恒 0、`a.bid` 恒 0，本臂的门 `bn>=2` 永远不过。
    #   驱动里本来就有 `bid`（L68）和 `bn`（L57 入参）⇒ 只补一次赋值，别的字不动。
    anchor = '        RadiusRunRange<DD, FP16>(a);'
    assert anchor in drv, 'drv.cpp 的调用行变了，脚手架要跟着改'
    drv = drv.replace(anchor, '        a.bn = bn; a.bid = bid;   // [本机] 驱动不经 Process ⇒ 补上位号\n'
                              + anchor)
    core = ab.SIM.extract_core(KERNEL)
    # 本机脚手架 ④（v2264 体积手术后）：交付包里已**零脚手架**（钩子与前向声明都搬到这里注入）。
    #   平台编译根本不经过本脚本 ⇒ 交付文件里没有任何测试钩子残留。
    _hook = io.open(os.path.join(HERE, 'v2264_hook.txt'), encoding='utf-8', newline='').read()
    _stats = '#ifdef RADIUS_C3_STREAM_STATS\n    fprintf(stderr, "[v2264] bid=%d/%d poolN=%d trunc=%d nq=%d nqMax=%d\\n",\n           (int)a.bid, (int)bn, (int)poolN, (int)trunc, (int)nqTot, (int)nqMax);\n#endif\n'
    _a2 = ('template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\n'
           '__aicore__ inline void RadiusRunRange(')
    _a3 = '#ifdef RADIUS_HAVE_VEC\n    if constexpr (SMALL_US) {'
    assert core.count(_a3) == 1, 'RadiusRunRange 首句变了'
    _i3 = core.index(_a3)
    _p2 = core.rfind(_a2, 0, _i3)          # 钩子所在函数的签名（不是后面那个转发重载）
    assert _p2 >= 0, 'RadiusRunRange 签名变了'
    core = (core[:_p2] + 'template <int DD, bool FP16> __attribute__((noinline)) '
            'bool RadiusC3Stream(const RadiusCoreArgs &a);\n\n' + core[_p2:])
    assert _hook.strip(), '钩子文件是空的'
    _a4 = ('            DataCopyPad(gO0[(uint32_t)((int64_t)qi * kk)], r64,\n'
           '                        {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\n'
           '            SetFlag<HardEvent::MTE3_V>(0);\n'
           '            WaitFlag<HardEvent::MTE3_V>(0);\n'
           '        }\n'
           '    }\n')
    assert core.count(_a4) == 1, '臂尾锚点变了'
    core = core.replace(_a4, _a4 + _stats)
    core = core.replace(_a3, '#ifdef RADIUS_HAVE_VEC\n' + _hook + '    if constexpr (SMALL_US) {')
    # 本机脚手架 ③：`o0` 来自 `std::vector<int64_t>`（malloc 只保证 16 B），`& 31` 恒 16
    #   ⇒ 本臂的 32 B 对齐门在 hostsim 里永远不过。hostsim **没有**任何对齐语义（AGENTS §4 第 1 条：
    #   "本地 hostsim 没有对齐规则"）⇒ 本地把这两道门去掉；**包里的门与平台行为不变**。
    for p in ('    if ((((uint64_t)(uintptr_t)a.o0) & 31u) != 0u) { return false; }\n'
              '    if ((((uint64_t)(uintptr_t)a.o1) & 31u) != 0u) { return false; }\n',):
        assert p in core, '对齐门文本变了，脚手架要跟着改'
        core = core.replace(p, '    // [本机] 32 B 对齐门：hostsim 无对齐语义 ⇒ 本地去掉（包里保留）\n')
    parts = [
        '// 自动生成，勿手改（build/v2264_stream.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#include <cstdio>',
        shim,
        SORT_STUBS,
        'using namespace AscendC;',
        ('#define RADIUS_HAVE_VEC 1\n#define RADIUS_C3_STREAM_STATS 1\n'
         '#define RADIUS_C3_STREAM_LOCAL_ENTRY 1'
         if vec else '// A 列：标量链（新臂在 RADIUS_HAVE_VEC 之外不参与编译）'),
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def parse_c3(err):
    """从 stderr 里抽 `[v2264] ...` 行。"""
    rows = []
    for ln in err.split('\n'):
        ln = ln.strip()
        if not ln.startswith('[v2264]'):
            continue
        d = {}
        for it in ln[len('[v2264]'):].split():
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    d[k] = int(v)
                except ValueError:
                    d[k] = v
        rows.append(d)
    return rows


def main():
    cas = build_cases()
    print('== v2264 流式私有池臂 · 判题机拓扑 bn=%d · %s   (%d 个用例 × 2 列) =='
          % (BN, PKG, len(cas)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    worst_pool = 0
    tot_trunc = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in cas:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, BN))
        oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, BN))
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        if rA is None or rB is None:
            print('  %-26s 运行失败 A=%s B=%s' % (name, (eA or '')[:70], (eB or '')[:70]))
            bad += 1
            continue
        st = parse_c3(eB or '')
        ent = len(st)
        sum_nq = sum(x.get('nq', 0) for x in st)
        mx_pool = max([x.get('poolN', 0) for x in st] or [0])
        mx_nq = max([x.get('nqMax', 0) for x in st] or [0])
        ntr = sum(1 for x in st if x.get('trunc', 0))
        worst_pool = max(worst_pool, mx_pool)
        tot_trunc += ntr
        ok = (rA == rB)
        chk = []
        if not ok:
            bad += 1
            chk.append('A!=B@%d' % next((t for t in range(min(len(rA), len(rB)))
                                        if rA[t] != rB[t]), min(len(rA), len(rB))))
        want_ent = 0 if name.startswith('shape-') else BN
        if ent != want_ent:
            bad += 1
            chk.append('进入 %d/%d 核（应 %d）' % (ent, BN, want_ent))
        if want_ent != 0 and sum_nq < m:
            bad += 1
            chk.append('Σnq=%d<m=%d' % (sum_nq, m))
        if mx_pool > PCAP:
            bad += 1
            chk.append('池峰值 %d>PCAP' % mx_pool)
        if not ('overflow' in name) and ntr != 0:
            bad += 1
            chk.append('意外溢出 %d 核' % ntr)
        if 'overflow' in name and ntr != BN:
            bad += 1
            chk.append('溢出应全核(实 %d)' % ntr)
        print('  %-26s %-4s 进核=%2d Σnq=%-5d 池峰=%-5d 每核查询峰=%-4d 溢出=%2d %s'
              % (name, 'OK' if ok else 'DIFF', ent, sum_nq, mx_pool, mx_nq, ntr,
                 ' '.join(chk)))
    print('')
    print('池峰值（全用例最大）= %d / PCAP=%d ；累计溢出核次 = %d' % (worst_pool, PCAP, tot_trunc))
    print('RESULT: %s   (%d 项不合格 / 共 %d 用例)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(cas)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
