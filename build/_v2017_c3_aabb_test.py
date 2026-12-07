# -*- coding: utf-8 -*-
"""v2017-c3-aabb 专项：证明「块级 AABB 预筛」在三种点集形态下都①真跑②不错。

为什么必须自建驱动（本地五门对该机制的实际覆盖率 = 0，AGENTS §20）：
  * `build/research/2dtile/drv.cpp` 的 `x/y/o0/o1` 只有 16 B 对齐，而 `RadiusC3Tile4` 门 2 要求
    **32 B** 对齐 ⇒ 不抬对齐，c3 臂一次都不进（`g_v2017_tiles` 会恒 0，全部用例都成了空转）。
  * `ab2dt.case_of` 的 `cloud()` 是**随机顺序**的 0.5 格点云（域 [-200,200]）⇒ 每个 2048 点块的 AABB
    ≈ 全定义域 ⇒ 跳过率恒 0（正是 `v357-boxskip` 的读数）。必须另造**空间局部**点集才能让机制真跑。
  * 五门全部 `bn=1`；本机制的价值与跳块率强相关 ⇒ 必须 `bn=40`（判题拓扑）。

四列对拍：
  A = 标量链（`RADIUS_HAVE_VEC` 未定义）＝ 父包 golden 路径
  B = 向量臂（新机制生效，`V2017_NO_BAIL` 未定义）
  I = B + 插桩（`-DV2017_C3AABB_PROBE`）
  J = B + 插桩 + `-DV2017_NO_BAIL`（强制关断闸失效 ⇒ 专门打「0 跳过但机制在跑」这条最危险的路径）

用例：
  (a) 空间局部 · 行主序 128×128 0.5 格点，n=16384、m=520、k=16、r=1.0、fp16
      ⇒ 每块 = 16 行（y 带宽 8.0）⇒ 查询只与所在带相交 ⇒ 期望 skip/scan ≈ 7/8；
  (a2) 同点集、**列主序**（每块 = 16 列 ⇒ x 方向的 4 个跳过分支才被真打）+ fp32 实例化；
  (b) 均匀随机顺序（`ab2dt.case_of` 原样）⇒ 跳过率 ≈ 0 ⇒ 关断闸回退；J 列则强制走「0 跳过」分支；
  (c1) n=4097：64×64 行主序 + 第 4097 个点钉在 `y[0]` 上 ⇒ 末块 `nvu=1`（`al=64`）必须被
       AABB 正确覆盖，否则 query0 的唯一命中会漏（且 `G_POISON` 会亮）；
  (c2) n=16383：128×128 少一点 ⇒ 末块 `nvu=2047`（`nvu8=2048=al`，只走标量 7 字尾修复）。

判据（全部为硬断言）：
  ① A==B（逐字节）；I==B（插桩不改语义）；J==B（`V2017_NO_BAIL` 不改语义）；
  ② 局部点集：`G_TILES>0`、`G_BAIL==0`、`skip/scan >= 0.5`、`G_POISON==0`；
  ③ 恒等式 `G_GATH == G_SCAN - G_SKIP`（少发的 GatherMask 次数 == 跳过的对数）；
  ④ 均匀点集：`G_BAIL >= 1`（B 列）且 J 列 `G_SKIP == 0` 仍逐字节相同。

用法：python -X utf8 -B build/_v2017_c3_aabb_test.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v2017-c3-aabb'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
np = ab.np
REF = ab.REF
OUTD = os.path.join(HERE, 'research', '2dtile', '_v2017c3aabb'); os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---------------------------------------------------------------------------
# 驱动补丁（只在内存里改，冻结文件一字不动）：x/y 抬到 64 B、输出大缓冲 64 B 对齐
#   —— 与 build/_v2016_c6_ubdirect_case.py 的 REP 逐字相同（同一套已验证的对齐抬升）
# ---------------------------------------------------------------------------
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
 ("        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {",
  "        if (bigp[(size_t)t] != 424242 || bigp[(size_t)(2 * E + PAD + t)] != 424242) {"),
 ("    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }",
  "    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bigp[(size_t)(PAD + t)]; }"),
]


def make_drv():
    with io.open(ab.DRV, encoding='utf-8') as f:
        d = f.read()
    for a, b in REP:
        assert d.count(a) == 1, a[:60]
        d = d.replace(a, b)
    p = os.path.join(OUTD, 'drv_aabb.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(d)
    return p


DRV_AABB = make_drv()


def compose(vec, tag, defs=(), kernel=None):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV_AABB, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel or KERNEL)
    parts = ['// v2017 c3 AABB 专项 %s %s' % (PKG, tag), ab.SIM.PRELUDE, ab.SIM.HELPER,
             ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链', core, drv]
    if any('V2017_C3AABB_PROBE' in d for d in defs):
        parts.append('struct _V2017Rep { ~_V2017Rep() { fprintf(stderr, '
                     '"STAT tiles=%lld scan=%lld skip=%lld full=%lld gath=%lld poison=%lld '
                     'gate=%lld bail=%lld\\n", g_v2017_tiles, g_v2017_scan, g_v2017_skip, '
                     'g_v2017_full, g_v2017_gath, g_v2017_poison, g_v2017_gate, g_v2017_bail); } } '
                     '_v2017rep;')
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + ['-D' + d for d in defs] + ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + tag)
    return exe


# ---------------------------------------------------------------------------
# 点集构造
# ---------------------------------------------------------------------------
def local_pts(n, cols, order):
    """`cols × cols` 的 0.5 格点，按 `order` 展平 ⇒ 每 2048 块是一条带（行/列）。"""
    assert cols * cols == n, (n, cols)
    g = (np.arange(cols) * 0.5).astype(np.float32)
    if order == 'row':
        yy, xx = np.meshgrid(g, g, indexing='ij')
        pts = np.stack([xx.ravel(), yy.ravel()], axis=1)
    elif order == 'col':
        yy, xx = np.meshgrid(g, g, indexing='ij')      # (cols,cols)：y 行、x 列
        pts = np.stack([xx.T.ravel(), yy.T.ravel()], axis=1)   # 转置 ⇒ 列主序
    else:
        raise ValueError(order)
    return np.ascontiguousarray(pts, dtype=np.float32)


def mk_local(name, n_pts, cols, order, extra_at, m, k, r, dtype, half_q):
    rng = np.random.default_rng((abs(hash(name)) % 100000) + 11)
    gx = local_pts(n_pts, cols, order)
    if extra_at is not None:
        gx = np.vstack([gx, extra_at.reshape(1, 2).astype(np.float32)])
    gy = ab.cloud(rng, m, 2, half=half_q)
    if extra_at is not None:
        gy[0] = extra_at
    c = REF._mk_case(gx, gy, r, k, [0, gx.shape[0]], [0, m], ignore_same=False, dtype=dtype)
    return (name, c)


def mk_uniform(name, n, m, k, r, dtype, seed):
    _nm, c = ab.case_of(name, n, m, 2, k, r, dtype=dtype, seed=seed)
    return (name, c)


def rep(tag, case, bn, exe):
    out = os.path.join(OUTD, '%s.%s.%s.txt' % (PKG, case[0], tag))
    raw, err = ab.run(exe, case[1], out, bn)
    st = {}
    for kk, vv in re.findall(r'(\w+)=(-?\d+)', err or ''):
        st[kk] = int(vv)
    return raw, st, err


def main():
    exA = compose(False, 'A')
    exP = compose(True, 'P', (), os.path.join(ROOT, 'ops', 'radius', 'v2016-c6-fasttail',
                                              'op_kernel', 'radius.cpp'))
    exB = compose(True, 'B')
    exI = compose(True, 'I', ('V2017_C3AABB_PROBE',))
    exJ = compose(True, 'J', ('V2017_C3AABB_PROBE', 'V2017_NO_BAIL'))
    print('== %s · 块级 AABB 预筛专项（bn=40 = 判题拓扑）==' % PKG)

    tail1 = np.array([0.0, 0.0], dtype=np.float32)   # 占位，下面用 gy[0] 覆盖
    CASES = [
        # (name, kind, params)
        mk_local('a-row128-n16384-m520-k16-r1-f16', 16384, 128, 'row', None, 520, 16, 1.0, 'f16', 128),
        mk_local('a2-col128-n16384-m520-k16-r1-f32', 16384, 128, 'col', None, 520, 16, 1.0, 'f32', 128),
        mk_uniform('b-uniform-n16384-m520-k16-r1-f16', 16384, 520, 16, 1.0, 'f16', 909),
    ]
    # (c1) 64×64 行主序 4096 点 + 第 4097 点钉在 y[0]（用 (0,0) 起点的格点 ⇒ 先造后钉）
    rng = np.random.default_rng(4242)
    gx64 = local_pts(4096, 64, 'row')
    gy = ab.cloud(rng, 520, 2, half=64)
    pin = np.array([gy[0][0], gy[0][1]], dtype=np.float32)
    gx64 = np.vstack([gx64, pin.reshape(1, 2)])
    assert gx64.shape[0] == 4097
    CASES.append(('c1-tail1-n4097-m520-k16-r1-f16',
                  REF._mk_case(gx64, gy, 1.0, 16, [0, 4097], [0, 520],
                               ignore_same=False, dtype='f16')))
    gx83 = local_pts(16384, 128, 'row')[:16383]
    rng2 = np.random.default_rng(4343)
    gy2 = ab.cloud(rng2, 520, 2, half=128)
    CASES.append(('c2-tail2047-n16383-m520-k16-r1-f16',
                  REF._mk_case(gx83, gy2, 1.0, 16, [0, 16383], [0, 520],
                               ignore_same=False, dtype='f16')))

    bad = 0
    rows = []
    for case in CASES:
        name = case[0]
        rA, sA, eA = rep('A', case, 40, exA)
        rP, sP, eP = rep('P', case, 40, exP)
        rB, sB, eB = rep('B', case, 40, exB)
        rI, sI, eI = rep('I', case, 40, exI)
        rJ, sJ, eJ = rep('J', case, 40, exJ)
        local = name[0] in 'ac'
        ok = []
        if rA is None or rB is None or rI is None or rJ is None or rP is None:
            print('  %-36s 运行失败 A=%s P=%s B=%s I=%s J=%s'
                  % (name, eA[:40], eP[:40], eB[:40], eI[:40], eJ[:40]))
            bad += 1
            continue
        ok.append(('A==B', rA == rB))
        ok.append(('P==B', rP == rB))
        ok.append(('I==B', rI == rB))
        ok.append(('J==B', rJ == rB))
        tiles, scan, skip = sI.get('tiles', -1), sI.get('scan', -1), sI.get('skip', -1)
        gath, pois = sI.get('gath', -1), sI.get('poison', -1)
        bail, gate = sI.get('bail', -1), sI.get('gate', -1)
        full = sI.get('full', -1)
        ok.append(('inv', gath == scan - skip))
        ok.append(('poison0', pois == 0))
        if local:
            ok.append(('ran', tiles > 0))
            ok.append(('nobail', bail == 0))
            ok.append(('skip>=.5', scan > 0 and skip * 2 >= scan))
        else:
            ok.append(('bailed', bail >= 1 and sJ.get('bail', -1) == 0))
            ok.append(('J-skip0', sJ.get('skip', -1) == 0))
        allok = all(v for _k, v in ok)
        if not allok:
            bad += 1
        rate = (100.0 * skip / scan) if scan else 0.0
        rows.append((name, allok, tiles, scan, skip, rate, full, gath, pois, bail, gate,
                     sJ.get('skip', -1), sJ.get('scan', -1), sP.get('vec', -1), sB.get('vec', -1)))
        vP, vB = sP.get('vec', -1), sB.get('vec', -1)
        dv = (100.0 * (vB - vP) / vP) if vP else 0.0
        print('  %-36s %s  A==B:%d P==B:%d I==B:%d J==B:%d  tiles=%-4d skip/scan=%d/%d (%.1f%%) '
              'full=%-4d gath=%-5d poison=%d bail=%d(J:%d) Jskip=%d/%d  vec %d->%d (%+.1f%%)'
              % (name, 'OK ' if allok else 'BAD', rA == rB, rP == rB, rI == rB, rJ == rB, tiles,
                 skip, scan, rate, full, gath, pois, bail, sJ.get('bail', -1),
                 sJ.get('skip', -1), sJ.get('scan', -1), vP, vB, dv))
        if not allok:
            print('       失败项：' + ' '.join('%s=%d' % (k, v) for k, v in ok if not v))
    print('')
    print('%-36s %s %8s %8s %8s %7s %6s %7s %7s %5s %8s'
          % ('用例', '判定', 'tiles', 'scan', 'skip', 'skip%', 'full', 'gath', 'poison', 'bail',
             'vec P→B'))
    for r in rows:
        vP, vB = r[13], r[14]
        dv = (100.0 * (vB - vP) / vP) if vP else 0.0
        print('%-36s %-3s %8d %8d %8d %6.1f%% %6d %7d %7d %5d  %d→%d %+.1f%%'
              % (r[0], 'OK' if r[1] else 'BAD', r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9],
                 vP, vB, dv))
    print('\nRESULT: %s   (%d 个用例不合格 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
