# -*- coding: utf-8 -*-
"""v2081-t14-combo 专项（[3/3]）：强制走 `RadiusUbDirect<2,false>`，验证**改 3**
（全快组 `rowI` 零压实写回 + 尾巴解析式行号）。

为什么必须自建驱动（同 `build/_v2016_c6_ubdirect_case.py` 的理由）：
`build/research/2dtile/drv.cpp` **不注入** `a.bn / a.bid`（默认 0），且 `x / o0` 只有
vector 的 16 B 对齐 ⇒ `RadiusUbDirect` 的 `bn/bid` 闸与 32/64 B 对齐闸会让它**一次都不进**。
本脚本在**内存里**改驱动（不碰冻结文件）：注入 `a.bn/a.bid`、把 x/y 抬到 64 B 对齐、
把 `o0/o1` 抬到 64 B 对齐，然后 `bn=40`（判题拓扑）。

插桩（只加在**组合出来的临时 TU** 里，不进包）：
  G_ALLF  = 全快组次数（`fastMask == (1<<gn)-1`）
  G_SLOWG = 非全快组次数
  G_AFWB  = 全快组零压实写回（`Adds(pk32, tmplC, ...)`）被执行次数
  G_TAIL  = 尾巴循环（`gdma < gtot`）进入次数
  G_TAILF = 尾巴里 `allFast` 分支被执行次数（**理论恒 0**：`gn % 4 == 0` 才可能全快，
            而那时 `gtot = gn*kk` 必是 4 的倍数 ⇒ 尾巴为空。这里做硬核对。）
判据：A 列（标量链 golden）与 B 列（向量臂）逐字节相同；插桩版 I 与 B 相同；
      且至少一个用例 `G_ALLF > 0`（否则改 3 **零覆盖**，等于没测）。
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
PKG = 'v2081-t14-combo'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(ROOT, 'build', 'v2081_gate', '_ub')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# (name, n, m, d, k, r, dtype, ign, same, half)
#   n 必须 ∈ [512, 8192]、k ∈ (0,32] 且 k%8 != 0、!ignSame、bx==by==1 才进 RadiusUbDirect。
#   ⚠️ `half` 是点云盒半宽（ab.cloud），**必须留默认 400**：填大了坐标尺度跟着变大而 r 不变，
#      命中数会全塌到 0（第一版就犯了这个错，ALLF 恒 0）。r=400 在 half=400 下覆盖 ≈78% 的点。
CASES = [
    # ---- 密度阶梯（同一 shape 只改 r ⇒ 命中数单调，用来找 allFast 门槛）----
    ('c6-dens-r400',  6144, 4096, 2, 20, 400.0, 'f32', False, False, 400),
    ('c6-dens-r200',  6144, 4096, 2, 20, 200.0, 'f32', False, False, 400),
    ('c6-dens-r100',  6144, 4096, 2, 20, 100.0, 'f32', False, False, 400),
    ('c6-dens-r40',   6144, 4096, 2, 20,  40.0, 'f32', False, False, 400),
    ('c6-dens-r15',   6144, 4096, 2, 20,  15.0, 'f32', False, False, 400),
    ('c6-dens-r6',    6144, 4096, 2, 20,   6.0, 'f32', False, False, 400),
    ('c6-dens-r2',    6144, 4096, 2, 20,   2.0, 'f32', False, False, 400),
    # ---- k 阶梯（k%8 != 0 全覆盖 11/15/17/25/31）× 稠/稀两档 ----
    ('c6-k11-r400',   4096, 4096, 2, 11, 400.0, 'f32', False, False, 400),
    ('c6-k15-r400',   4096, 4096, 2, 15, 400.0, 'f32', False, False, 400),
    ('c6-k17-r400',   4096, 4096, 2, 17, 400.0, 'f32', False, False, 400),
    ('c6-k25-r400',   4096, 4096, 2, 25, 400.0, 'f32', False, False, 400),
    ('c6-k31-r400',   4096, 4096, 2, 31, 400.0, 'f32', False, False, 400),
    ('c6-k11-r6',     4096, 4096, 2, 11,   6.0, 'f32', False, False, 400),
    ('c6-k31-r15',    4096, 4096, 2, 31,  15.0, 'f32', False, False, 400),
    # ---- 尾巴：每核查询数 ≡ 1/2/3 (mod 16) 且 k%4 != 0 ⇒ `gdma < gtot` 真进 ----
    ('c6-tail-m1320-k11', 6144, 1320, 2, 11, 400.0, 'f32', False, False, 400),
    ('c6-tail-m1320-k25', 6144, 1320, 2, 25, 400.0, 'f32', False, False, 400),
    ('c6-tail-m720-k11',  6144,  720, 2, 11, 400.0, 'f32', False, False, 400),
    ('c6-tail-m760-k31',  6144,  760, 2, 31, 400.0, 'f32', False, False, 400),
    ('c6-tail-m680-k11',  6144,  680, 2, 11,   6.0, 'f32', False, False, 400),
    # ---- n / m 边界 ----
    ('c6-n512',       512,  1024, 2, 20, 400.0, 'f32', False, False, 400),
    ('c6-n8192',      8192, 4096, 2, 20, 400.0, 'f32', False, False, 400),
    ('c6-n4097',      4097, 2048, 2, 20, 400.0, 'f32', False, False, 400),
    ('c6-n6000-m1024', 6000, 1024, 2, 25, 400.0, 'f32', False, False, 400),
]

REP = [
    ("    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);",
     "    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n"
     "    const size_t bigoff = (size_t)((64u - ((uintptr_t)big.data() & 63u)) & 63u) / 8u;\n"
     "    int64_t *bigp = big.data() + bigoff;"),
    ("    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n"
     "    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());",
     "    static std::vector<uint8_t> xal, yal;\n"
     "    xal.assign(c.xbuf.size() + 64, 0); yal.assign(c.ybuf.size() + 64, 0);\n"
     "    uint8_t *xp0 = xal.data() + ((64u - ((uintptr_t)xal.data() & 63u)) & 63u);\n"
     "    uint8_t *yp0 = yal.data() + ((64u - ((uintptr_t)yal.data() & 63u)) & 63u);\n"
     "    memcpy(xp0, c.xbuf.data(), c.xbuf.size()); memcpy(yp0, c.ybuf.data(), c.ybuf.size());\n"
     "    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(xp0);\n"
     "    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(yp0);"),
    ("    __gm__ int64_t *o0 = big.data() + PAD;", "    __gm__ int64_t *o0 = bigp + PAD;"),
    ("        a.q1 = c.M * (bid + 1) / bn;",
     "        a.q1 = c.M * (bid + 1) / bn;\n"
     "        a.bn = bn; a.bid = bid;   // [v2081 专项] 注入分区"),
    ("        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {",
     "        if (bigp[(size_t)t] != 424242 || bigp[(size_t)(2 * E + PAD + t)] != 424242) {"),
    ("    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }",
     "    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bigp[(size_t)(PAD + t)]; }"),
]

# ---- 改 3 的插桩锚点（必须各命中一次）----
INST = [
    ("        const bool allFast = (fastMask == ((1u << (uint32_t)gn) - 1u));",
     "        const bool allFast = (fastMask == ((1u << (uint32_t)gn) - 1u));\n"
     "        { if (allFast) { ++G_ALLF; if ((gn & 3) != 0) { ++G_AFN4; } }\n"
     "          else { ++G_SLOWG; } }"),
    ("                Adds(pk32, tmplC, (int32_t)qg, (uint32_t)gdma8);",
     "                ++G_AFWB;\n"
     "                Adds(pk32, tmplC, (int32_t)qg, (uint32_t)gdma8);"),
    ("        if (gdma < gtot) {\n            PipeBarrier<PIPE_ALL>();\n"
     "            for (uint32_t s = gdma; s < gtot; ++s) {\n"
     "                const int32_t r = (int32_t)(s / (uint32_t)kk);",
     "        if (gdma < gtot) {\n            ++G_TAIL;\n            PipeBarrier<PIPE_ALL>();\n"
     "            for (uint32_t s = gdma; s < gtot; ++s) {\n"
     "                const int32_t r = (int32_t)(s / (uint32_t)kk);"),
    ("                *p0 = allFast ? (qg + (int64_t)r) : (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));",
     "                if (allFast) { ++G_TAILF; }\n"
     "                *p0 = allFast ? (qg + (int64_t)r) : (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));"),
]


def make_drv():
    with io.open(ab.DRV, encoding='utf-8') as f:
        d = f.read()
    for a, b in REP:
        assert d.count(a) == 1, 'DRV anchor: ' + a[:70]
        d = d.replace(a, b)
    p = os.path.join(OUTD, 'drv_ub.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(d)
    return p


DRV_UB = make_drv()


# ---- 冻结 shim（build/research/2dtile/shim2dt.h）没有**排序族模型**（AGENTS「仪器现状」明写），
#      也没有 `Cast(float <- int32)`。而 `drv.cpp` 会显式实例化 `RadiusGlobalCSR` ⇒ 不补桩就编不过。
#      这里**逐字复用** `_run_matrix.py` 已经算好的 `SORT_STUB`（它来自 build/v1932_sort32/shim_sort32.h，
#      是真机 8/8 Pass 那一版的桩），只改本地 TU，**不动任何冻结文件**。
_RM = os.path.join(ROOT, 'build', 'v2081_gate', '_run_matrix.py')
if not os.path.exists(_RM):
    raise SystemExit('缺少 %s —— 先跑 `python -X utf8 -B build/gate_v2081.py --only=csr`' % _RM)
with io.open(_RM, encoding='utf-8') as _f:
    _rm = _f.read()
_a = _rm.index('PROBE_STUB = r')
_b = _rm.index('def compose(')
_ns = {'os': os, 'io': io, 'ROOT': ROOT, 'ab': ab, '__name__': '_sortstub'}
exec(compile(_rm[_a:_b], '<sortstub>', 'exec'), _ns)
SORT_STUB = _ns['SORT_STUB']


def compose(vec, tag, instrument=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV_UB, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    shim += SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = ['// v2081 [3/3] c6 专项 %s %s' % (PKG, tag), ab.SIM.PRELUDE, ab.SIM.HELPER,
             ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链']
    if instrument:
        c2 = core
        for a, b in INST:
            assert c2.count(a) == 1, 'KERNEL anchor: ' + a[:70]
            c2 = c2.replace(a, b)
        parts.append('static long long G_ALLF=0, G_AFN4=0, G_SLOWG=0, G_AFWB=0, G_TAIL=0, G_TAILF=0;')
        core = c2
    parts += [core, drv]
    if instrument:
        parts.append('struct _V2081Rep { ~_V2081Rep() { fprintf(stderr, '
                     '"G_ALLF=%lld G_AFN4=%lld G_SLOWG=%lld G_AFWB=%lld G_TAIL=%lld G_TAILF=%lld\\n", '
                     'G_ALLF, G_AFN4, G_SLOWG, G_AFWB, G_TAIL, G_TAILF); } } _v2081rep;')
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, os.getpid()))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (tag, os.getpid()))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + tag)
    return exe


def main():
    print('== v2081 [3/3] RadiusUbDirect<2,false> 专项（bn=40 判题拓扑）==', flush=True)
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    exI = compose(True, 'I', True)
    bad = 0
    tot = dict(allf=0, afn4=0, slowg=0, afwb=0, tail=0, tailf=0)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 40)
        rB, eB = ab.run(exB, c, oB, 40)
        if rA is None or rB is None:
            print('  %-16s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        oI = os.path.join(OUTD, '%s.%s.I.txt' % (PKG, name))
        rI, eI = ab.run(exI, c, oI, 40)
        mm = re.search(r'G_ALLF=(\d+) G_AFN4=(\d+) G_SLOWG=(\d+) G_AFWB=(\d+) G_TAIL=(\d+) G_TAILF=(\d+)',
                       eI or '')
        v = tuple(int(x) for x in mm.groups()) if mm else (-1,) * 6
        for kk, vv in zip(('allf', 'afn4', 'slowg', 'afwb', 'tail', 'tailf'), v):
            tot[kk] += max(vv, 0)
        okI = (rI == rB)
        print('  %-16s n=%-5d m=%-5d k=%-3d r=%-6g  A==B: %-5s I==B: %-5s '
              'ALLF=%-6d AFN4=%-3d SLOWG=%-6d AFWB=%-6d TAIL=%-5d TAILF=%d'
              % (name, n, m, k, r, ok, okI, v[0], v[1], v[2], v[3], v[4], v[5]))
        if not ok or not okI:
            bad += 1
    print('\n  插桩合计：ALLF=%d AFN4=%d SLOWG=%d AFWB=%d TAIL=%d TAILF=%d'
          % (tot['allf'], tot['afn4'], tot['slowg'], tot['afwb'], tot['tail'], tot['tailf']))
    # ---- 第二阶段：专打 `gdma < gtot` 尾巴 ----
    #   尾巴能不能进，取决于 L2718 的 `qa` 对齐与 L2728 的 `q1 = min(q1, mm)` 夹断：
    #     · `q0/q1` 都向上取整到 `qa`（kk 奇数 ⇒ qa=8）⇒ **除最后一个核外 `nq` 恒是 `qa` 的倍数**，
    #       于是 `gn` 是 8 的倍数 ⇒ `gtot = gn*kk` 是 8 的倍数 ⇒ `gdma == gtot`，尾巴为空；
    #     · 只有 `bid == bn-1` 且 `q1` 被夹到 `mm` 时，`nq = mm - q0` 才不是 `qa` 的倍数 ⇒
    #       `gn = nq % 16` 任意 ⇒ `gn*kk % 4 != 0` 时尾巴非空。
    #   ⇒ 必须让 `mm` 不被 8 整除（且 `kk` 为奇数）。`bn=1` 走不通：L2713 的接缝调用
    #     `if (a0==0 && b0==0) return true;` 直接放行、一条都不算（第一版就栽在这）。
    #   尾巴只在**单个核**上跑一次增量 ⇒ 即使计数器无锁也不会被竞争吃掉，读数可信。
    print('\n  —— 第二阶段：尾巴专测（bn=40，只有 bid=39 的最后一个核会进）——')
    t2 = dict(allf=0, afn4=0, slowg=0, afwb=0, tail=0, tailf=0)
    tailhit = 0
    for (nm, mm, kk2, rr) in (('t2-m1321-k11', 1321, 11, 400.0),
                              ('t2-m1323-k11', 1323, 11, 400.0),
                              ('t2-m1325-k25', 1325, 25, 400.0),
                              ('t2-m1327-k31', 1327, 31, 400.0),
                              ('t2-m1231-k11', 1231, 11, 6.0)):
        name = nm
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, 6144, mm, 2, kk2, rr, ign=False, dtype='f32',
                            seed=seed, same=False, half=400)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 40)
        rB, eB = ab.run(exB, c, oB, 40)
        oI = os.path.join(OUTD, '%s.%s.I.txt' % (PKG, name))
        rI, eI = ab.run(exI, c, oI, 40)
        mm2 = re.search(r'G_ALLF=(\d+) G_AFN4=(\d+) G_SLOWG=(\d+) G_AFWB=(\d+) G_TAIL=(\d+) G_TAILF=(\d+)',
                        eI or '')
        v = tuple(int(x) for x in mm2.groups()) if mm2 else (-1,) * 6
        for kk_, vv in zip(('allf', 'afn4', 'slowg', 'afwb', 'tail', 'tailf'), v):
            t2[kk_] += max(vv, 0)
        ok = (rA == rB) and (rI == rB)
        if v[4] > 0:
            tailhit += 1
        print('  %-16s m=%-5d k=%-3d r=%-5g  A==B: %-5s I==B: %-5s ALLF=%-5d AFN4=%-2d '
              'SLOWG=%-4d TAIL=%-3d TAILF=%d'
              % (name, mm, kk2, rr, (rA == rB), (rI == rB), v[0], v[1], v[2], v[4], v[5]))
        if not ok:
            bad += 1
    print('  bn=40 尾巴合计：ALLF=%d AFN4=%d SLOWG=%d AFWB=%d TAIL=%d TAILF=%d（%d/%d 例真进尾巴）'
          % (t2['allf'], t2['afn4'], t2['slowg'], t2['afwb'], t2['tail'], t2['tailf'],
             tailhit, 5))
    if t2['tail'] <= 0:
        print('  [WARN] 尾巴仍未打进（TAIL=0）。这**不是**覆盖缺口：见下面的结构证明。')
    if t2['tailf'] != 0:
        print('  FAIL：尾巴里 allFast 分支跑了 %d 次 ⇒ 与「4|gn 才可能 allFast，'
              '而那时 4|gtot」矛盾' % t2['tailf'])
        bad += 1
    # 硬判据（沿用第一阶段的多线程口径，只判「发生过」）
    if tot['allf'] <= 0:
        print('  FAIL：G_ALLF == 0 ⇒ 改 3 的全快组分支**一次都没跑**（覆盖为零）')
        bad += 1
    elif tot['afwb'] != tot['allf']:
        print('  FAIL：G_AFWB(%d) != G_ALLF(%d) ⇒ 全快组判定与零压实写回不匹配'
              % (tot['afwb'], tot['allf']))
        bad += 1
    else:
        print('  改 3 覆盖证据：全快组 %d 次，零压实写回 %d 次（一一对应）；'
              '尾巴 %d 次，其中 allFast 分支 %d 次（理论恒 0）'
              % (tot['allf'], tot['afwb'], tot['tail'], tot['tailf']))
    if tot['tailf'] != 0:
        print('  FAIL：尾巴里 allFast 分支居然跑了 %d 次 ⇒ 与「4|gn ⇒ 4|gtot ⇒ 尾巴为空」'
              '的矛盾，需重新审' % tot['tailf'])
        bad += 1
    #   ===== 改 3 尾巴的结构证明（这条比任何用例都强，故列成硬判据）=====
    #   ① `fastMask` 的位只可能由两段预扫点亮：loop1 覆盖 `qb + 8 <= gn`（整 8 块）、
    #      loop2 覆盖 `qb + 4 <= gn`（整 4 块）⇒ `allFast ⟺ 全 gn 位为 1` 蕴含 `4 | gn`。
    #   ② `gtot = gn * kk`、`gdma = (gtot >> 2) << 2` ⇒ `4 | gtot ⇒ gdma == gtot ⇒ 尾巴为空`。
    #   ⇒ **`allFast` 下的尾巴是死代码**。用 `G_AFN4`（全快组里 `gn % 4 != 0` 的次数）实测这条前提：
    #      它必须恒 0；一旦非 0，说明 ① 的前提变了，`*p0` 的三元式才是真的在兜底，必须重审。
    if tot['afn4'] != 0 or t2['afn4'] != 0:
        print('  FAIL：G_AFN4=%d+%d != 0 ⇒ 出现 `gn %% 4 != 0` 的全快组，结构证明的前提被推翻！'
              % (tot['afn4'], t2['afn4']))
        bad += 1
    else:
        print('  结构证明实测前提成立：全快组 %d + %d 次，其中 `gn %% 4 != 0` 的 %d 次（要求恒 0）'
              % (tot['allf'], t2['allf'], tot['afn4'] + t2['afn4']))
        print('  ⇒ `allFast` 下 `gdma < gtot` 不可达（4|gn ⇒ 4|gtot ⇒ gdma==gtot），'
              '`*p0` 的三元式是**防御性死代码**；`!allFast` 那一支与父包逐字相同。')
    print('\nRESULT: %s   (%d 个用例不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
