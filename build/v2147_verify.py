# -*- coding: utf-8 -*-
"""v2147-c6-ub2d 收尾验收：静态红线 + 三向逐字节对拍 + c6 专项矩阵。

三列（与 build/v2136_verify.py 同口径，这里另起一列 B0 隔离「本包 vs 父包」）：
  A  = 本包内核，**不定义** `RADIUS_HAVE_VEC` ⇒ 逐查询标量链（出厂金标）
  B0 = **父包** `v2136-c2-thin-unlock`，定义 `RADIUS_HAVE_VEC` ⇒ 现网向量臂
  B  = **本包**，定义 `RADIUS_HAVE_VEC` ⇒ 唯一变量（`RadiusC6Ub2DGrid`）

判据：A/B0/B 落盘**逐字节相同**（三向），`bn=1` 与 `bn=40` 各一遍（AGENTS 第 ⑳ 条）。

用法：
  python -B build\\v2147_verify.py [static|suite|matrix|all] [--full]
  --full：c6 矩阵走完整笛卡尔（慢）；默认是收敛网格（见 MATRIX 注释）。
"""
import ast
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)

import importlib.util


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cc = _load(os.path.join(HERE, '_v2147_cc.py'), 'v2147_cc')
v36 = cc.v36
ab = cc.ab
numpy = ab.np

PKG = 'v2147-c6-ub2d'
PARENT = 'v2136-c2-thin-unlock'
OURS = os.path.join(ROOT, 'ops', 'radius', PKG)
PARD = os.path.join(ROOT, 'ops', 'radius', PARENT)
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
OUTD = cc.OUTD

AND_BLK = '''
namespace AscendC {
// 本地 shim 没有 `And`（真实 CANN 有：uint8/int16 逐元素按位与）。**只加在本地 TU**，
// 不进包；语义按官方文档：calCount = 元素个数（uint8 ⇒ 字节数）。
template <typename T>
inline void And(LocalTensor<T> dst, const LocalTensor<T>& s0, const LocalTensor<T>& s1, int32_t calCount) {
    for (int32_t i = 0; i < calCount; ++i) {
        dst.SetValue((uint32_t)i, (T)(s0.GetValue((uint32_t)i) & s1.GetValue((uint32_t)i)));
    }
}
}
'''


def local_align_bypass(tu):
    """AGENTS ⑳：本地驱动的 `x` 缓冲来自 `std::vector`（16 B 对齐）、`o0/o1` 来自
    `vector<int64_t>`（16 B 对齐），而判题机是 tensor 指针（512 B 对齐）⇒
    **新臂的两道对齐闸在本地恒拒，整段一次不跑**（实测 `st=0 / q=0 / 命中 0/40`）。
    这里**只在本地 TU 里**把 `RadiusC6Ub2DGrid` 的这两道闸改成恒过（shim 本来就不查对齐），
    包内源码一字不改。"""
    i0 = tu.index('__aicore__ inline bool RadiusC6Ub2DGrid(')
    i1 = tu.index('__aicore__ inline void RadiusRunRange(')
    seg = tu[i0:i1]
    a = '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }'
    b = ('    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||\n'
         '        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }')
    assert seg.count(a) == 1 and seg.count(b) == 1, (seg.count(a), seg.count(b))
    seg = seg.replace(a, '    // [本地 TU 旁路] (a.x & 31) 闸')
    seg = seg.replace(b, '    // [本地 TU 旁路] (a.o0|a.o1 & 63) 闸')
    return tu[:i0] + seg + tu[i1:]


def compose(col):
    """col: 'A'(标量金标) / 'B0'(父包) / 'B'(本包+插桩)。"""
    if col == 'A':
        tu = cc.build_tu(os.path.join(OURS, 'op_kernel/radius.cpp'), stat=False)
        k = '\n#define RADIUS_HAVE_VEC 1\n'
        assert tu.count(k) == 1
        tu = tu.replace(k, '\n// A 列：标量链（不定义 RADIUS_HAVE_VEC）\n')
    elif col == 'B0':
        tu = cc.build_tu(os.path.join(PARD, 'op_kernel/radius.cpp'), stat=False)
    else:
        tu = cc.build_tu(os.path.join(OURS, 'op_kernel/radius.cpp'), stat=True)
        tu = local_align_bypass(tu)
    k2 = '\nusing namespace AscendC;\n'
    assert tu.count(k2) >= 1
    tu = tu.replace(k2, AND_BLK + k2, 1)
    return cc.compile_tu(tu, col)


# ---------------------------------------------------------------- 1. 静态红线
def parse_cores(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            kv = {}
            for it in ln[5:].split():
                if '=' in it:
                    a, b = it.split('=', 1)
                    kv[a] = int(b)
            d[kv.get('bid', len(d))] = kv
    return d


FORBID = [
    (r'Muls\s*<\s*int32_t', 'Muls<int32_t>'),
    (r'Duplicate\s*<\s*int64_t', 'Duplicate<int64_t>'),
    (r'(?<![A-Za-z_])Select\s*\(', 'Select('),
    (r'CAST_FLOOR', 'CAST_FLOOR'),
    (r'And\s*<\s*int32_t', 'And<int32_t>'),
    (r'PRINTF|getenv', 'PRINTF/getenv'),
]


def strip_comments(s):
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    return '\n'.join(l.split('//')[0] for l in s.split('\n'))


def stage_static():
    bad = []
    print('==' * 40)
    print('[1] 静态红线')
    tot = 0
    for f in FILES:
        p = os.path.join(OURS, f)
        if not os.path.isfile(p):
            bad.append('缺文件 %s' % f)
            continue
        raw = io.open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        print('  %-32s %8d B   CRLF=%d' % (f, len(raw), crlf))
        if crlf:
            bad.append('CRLF %s = %d' % (f, crlf))
    print('  合计 %d B（上限 390000）' % tot)
    if tot >= 390000:
        bad.append('总字节 %d >= 390000' % tot)

    host = io.open(os.path.join(OURS, 'op_host/radius.cpp'), encoding='utf-8').read()
    if 'currentWorkspace[0] = 0;' not in host:
        bad.append('workspace[0] != 0')
    else:
        print('  workspace[0] = 0  OK')

    ours = io.open(os.path.join(OURS, 'op_kernel/radius.cpp'), encoding='utf-8').read()
    par = io.open(os.path.join(PARD, 'op_kernel/radius.cpp'), encoding='utf-8').read()

    def iset(s, pat):
        return sorted(set(re.findall(pat, s)))

    no_ours = re.findall(r'__attribute__\(\(noinline\)\)\s*bool\s+(\w+)', ours)
    no_par = re.findall(r'__attribute__\(\(noinline\)\)\s*bool\s+(\w+)', par)
    print('  noinline = %d（父包 %d） %s' % (len(no_ours), len(no_par), no_ours))
    if len(no_ours) != 5 or no_ours != no_par:
        bad.append('noinline 变了 %s vs %s' % (no_ours, no_par))

    so = re.findall(r'\w*[Ss]yncAll', strip_comments(ours))
    sp = re.findall(r'\w*[Ss]yncAll', strip_comments(par))
    print('  SyncAll/syncAll 出现 = %d（父包 %d）' % (len(so), len(sp)))
    if so != sp:
        bad.append('SyncAll 变了 %s vs %s' % (len(so), len(sp)))

    for pat, name in FORBID:
        co = len(re.findall(pat, strip_comments(ours)))
        cp = len(re.findall(pat, strip_comments(par)))
        if co > cp:
            bad.append('禁式 %s：本包 %d > 父包 %d' % (name, co, cp))
        print('  %-22s 本包 %d / 父包 %d' % (name, co, cp))

    uf = re.findall(r'(?<![A-Za-z_])\(float\)\s*\(\s*\(?\s*(uint32_t|uint64_t|unsigned)', strip_comments(ours))
    ufp = re.findall(r'(?<![A-Za-z_])\(float\)\s*\(\s*\(?\s*(uint32_t|uint64_t|unsigned)', strip_comments(par))
    print('  (float)(unsigned...) 本包 %d / 父包 %d' % (len(uf), len(ufp)))
    if len(uf) > len(ufp):
        bad.append('(float)(uint..) 强转新增 %d' % (len(uf) - len(ufp)))

    # UB 布局：新臂里的偏移常量必须都是 32 的正数倍，且 uEnd <= 188 KB
    seg = ours[ours.index('RadiusC6Ub2DGrid'):]
    seg = seg[:seg.index('template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>')]
    lay = re.findall(r'const int32_t (u[A-Z]\w*)\s*=\s*(\d+);', seg)
    print('  UB 布局：', ' '.join('%s=%s' % kv for kv in lay))
    if not lay:
        bad.append('没解析到 UB 布局')
    for n, v in lay:
        if int(v) % 32:
            bad.append('UB 偏移 %s=%s 不是 32 的倍数' % (n, v))
    if 'static_assert(uEnd <= 188 * 1024' not in seg:
        bad.append('缺 uEnd 预算 static_assert')

    # 屏障：每个 CompareScalar 之后到下一个 Gather/GatherMask 之间必须有 PipeBarrier
    for m in re.finditer(r'CompareScalar\s*\(', seg):
        tail = seg[m.end():m.end() + 900]
        nxt = re.search(r'(GatherMask|Gather)\s*\(', tail)
        if nxt and 'PipeBarrier' not in tail[:nxt.start()]:
            bad.append('CompareScalar 与 Gather 之间缺 PipeBarrier @%d' % m.start())

    # 32 B 写基址：把新臂里所有向量写的 dst 打出来（人工账，见 NOTES §3）
    dsts = set(re.findall(r'(?:GatherMask|Gather|Duplicate|Adds|CompareScalar|Cast)\s*\(\s*([A-Za-z_]\w*)', seg))
    print('  向量写/读 dst 集合：', sorted(dsts))
    print('  [1] %s' % ('OK' if not bad else 'FAIL'))
    return bad


# ---------------------------------------------------------------- 2. 常规套件
def suite_cases():
    src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read()
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'CASES':
            return ast.literal_eval(node.value)
    raise SystemExit('没找到 _suite_vec.py 的 CASES')


def mk(name, n, m, d, k, r, dt='f32', ign=False, same=False, half=400, seed=None,
       gx=None, gy=None):
    if seed is None:
        seed = (__import__('zlib').crc32(name.encode('utf-8')) & 0xFFFF) + 7
    if gx is None:
        _n, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                           same=same, half=half)
        return c
    px, py = [0, n], [0, m]
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)


def run3(exes, case, tag, bn):
    o = {}
    for col in ('A', 'B0', 'B'):
        out = os.path.join(OUTD, 'v2147.%s.%s.bn%d.txt' % (tag, col, bn))
        raw, err = ab.run(exes[col], case, out, bn)
        if raw is None:
            return None, '%s 运行失败: %s' % (col, (err or '')[-400:]), None
        o[col] = raw
        o[col + '_err'] = err
    return o, None, None


def first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return None if len(a) == len(b) else n


def stage_suite(exes):
    bad = []
    print('==' * 40)
    cases = suite_cases()
    print('[2] 常规套件 %d 用例 × 三列 × (bn=1, bn=40)' % len(cases))
    nrun = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        c = mk(name, n, m, d, k, r, dt=dt, ign=ign, same=same, half=half)
        for bn in (1, 40):
            o, e, _ = run3(exes, c, name, bn)
            nrun += 1
            if o is None:
                bad.append('%s bn=%d %s' % (name, bn, e))
                print('  %-22s bn=%-2d 运行失败  %s' % (name, bn, (e or '')[:90]))
                continue
            d1 = first_diff(o['A'], o['B'])
            d0 = first_diff(o['A'], o['B0'])
            ok = (d1 is None) and (d0 is None)
            if not ok:
                bad.append('%s bn=%d A/B diff@%s A/B0 diff@%s' % (name, bn, d1, d0))
            print('  %-22s bn=%-2d A==B:%-5s A==B0:%-5s  bytes=%d%s'
                  % (name, bn, d1 is None, d0 is None, len(o['A']),
                     '' if ok else '   差异 @%s/%s' % (d1, d0)))
    print('  [2] 跑了 %d 组，%s' % (nrun, 'OK' if not bad else 'FAIL %d' % len(bad)))
    return bad


# ---------------------------------------------------------------- 3. c6 矩阵
NS = [512, 1024, 4096, 8192]
KS = [1, 2, 3, 5, 7]
RS = [0.1, 0.126, 2.0]
MS = [1024, 21846]


def matrix_cases(full):
    """m=1024 走全笛卡尔；m=21846（判题量级）默认只走 k=5 + 两条定点行。
    收敛理由：hostsim 是逐 lane 的 C++ 循环，21846 条查询 × 40 核一组约数秒~十几秒，
    全笛卡尔 120 组跑不完；--full 可以跑完整网格。"""
    out = []
    for n in NS:
        for m in MS:
            for k in KS:
                for r in RS:
                    if m == 21846 and not full and k != 5:
                        continue
                    out.append(('ub2d-n%d-m%d-k%d-r%s' % (n, m, k, r),
                                dict(n=n, m=m, k=k, r=r, half=400 if r < 1.0 else 4)))
    if not full:
        # 两条定点行：判题量级 × 最稀疏（k=1 / k=7）
        for k in (1, 7):
            out.append(('ub2d-n8192-m21846-k%d-r0.1' % k,
                        dict(n=8192, m=21846, k=k, r=0.1, half=400)))
    # r=0：整段空槽（题面契约）
    out.append(('ub2d-r0-n8192-m1024-k5', dict(n=8192, m=1024, k=5, r=0.0, half=400)))
    # 极端聚团：90% 点挤在 y 的一小段 ⇒ 健康闸应挡下（fail-closed ⇒ 退回父臂）
    out.append(('ub2d-clust-n8192-m1024-k5', dict(n=8192, m=1024, k=5, r=0.1, half=400,
                                                 cluster=True)))
    return out


def stage_matrix(exes, full):
    bad = []
    hits = {}
    print('==' * 40)
    mcs = matrix_cases(full)
    print('[3] c6 专项矩阵 %d 组（bn=40, D=2, fp32, !seg, ign=0）' % len(mcs))
    for name, p in mcs:
        n, m, k, r = p['n'], p['m'], p['k'], p['r']
        if p.get('cluster'):
            rng = numpy.random.default_rng(12345)
            gx = ab.cloud(rng, n, 2, 400)
            gx[:, 1] = (gx[:, 1] * numpy.float32(0.002)).astype(numpy.float32)
            gy = ab.cloud(rng, m, 2, 400)
            c = mk(name, n, m, 2, k, r, gx=gx, gy=gy)
        else:
            c = mk(name, n, m, 2, k, r, half=p['half'])
        o, e, _ = run3(exes, c, name, 40)
        if o is None:
            bad.append('%s %s' % (name, e))
            print('  %-28s 运行失败 %s' % (name, (e or '')[:100]))
            continue
        d1 = first_diff(o['A'], o['B'])
        d0 = first_diff(o['A'], o['B0'])
        cores = parse_cores(o['B_err'])
        ncore = len(cores)
        served = [b for b, kv in cores.items() if kv.get('st', 0) == 6]
        gys = sorted(set(kv.get('gy', 0) for kv in cores.values()))
        sc = sum(kv.get('sc', 0) for kv in cores.values())
        q = sum(kv.get('arm', 0) for kv in cores.values())
        gal = sum(kv.get('q0', 0) == kv.get('q1', 0) for kv in cores.values())
        rat = (1.0 - sc / float(n * q)) if q else 0.0
        ok = (d1 is None) and (d0 is None)
        if not ok:
            bad.append('%s A/B diff@%s A/B0 diff@%s' % (name, d1, d0))
        spanq = sum(kv.get('q1', 0) - kv.get('q0', 0) for kv in cores.values())
        if not ok or served:
            pass
        print('  %-28s A==B:%-5s A==B0:%-5s 核=%2d 命中=%2d gy=%-8s st=%-12s q=%-6d 压缩=%.1f%%'
              % (name, d1 is None, d0 is None, ncore, len(served), gys,
                 sorted(set(kv.get('st', 0) for kv in cores.values())), q, 100.0 * rat))
        hits[name] = len(served)
    tot = sum(hits.values())
    print('  合计命中核次 = %d / (%d 组 × 40)' % (tot, len(mcs)))
    print('  [3] %s' % ('OK' if not bad else 'FAIL %d' % len(bad)))
    return bad


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    stage = argv[0] if argv else 'all'
    full = '--full' in sys.argv
    os.makedirs(OUTD, exist_ok=True)
    bad = []
    if stage in ('static', 'all'):
        bad += stage_static()
    exes = None
    if stage in ('suite', 'matrix', 'all'):
        print('==' * 40)
        print('[0] 三列编译')
        exes = {}
        for col in ('A', 'B0', 'B'):
            e = compose(col)
            if e is None:
                print('  列 %s 编译失败' % col)
                return 1
            exes[col] = e
            print('  列 %-2s OK  %s  %d B' % (col, os.path.basename(e), os.path.getsize(e)))
    if stage in ('suite', 'all'):
        bad += stage_suite(exes)
    if stage in ('matrix', 'all'):
        bad += stage_matrix(exes, full)
    print('')
    if bad:
        print('RESULT: FAIL  (%d 项)' % len(bad))
        for b in bad[:40]:
            print('  - ' + str(b))
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
