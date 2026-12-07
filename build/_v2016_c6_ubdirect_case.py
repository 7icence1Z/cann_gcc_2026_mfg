# -*- coding: utf-8 -*-
"""v2016-c6-fasttail 专项：强打 `RadiusUbDirect` 的阶梯 / 全域收口 / 稀疏兜底。

为什么必须自建驱动：`build/research/2dtile/drv.cpp` 不注入 `a.bn/a.bid`（默认 0）且
`x/o0` 只有 vector 的 16 B 对齐 ⇒ `RadiusUbDirect` 的 `bn/bid` 闸与 32/64 B 对齐闸
会让它 **一次都不进**（本地五门对该臂零覆盖，AGENTS §20）。本脚本在**内存里**改驱动
（不碰冻结文件）：注入 `a.bn/a.bid`、把 x/y/o0/o1 抬到 64 B 对齐，然后 `bn=40`（判题拓扑）。

用例（全部 fp32、D=2、单批、!ignSame、k=20 ⇒ `k%8!=0` ⇒ 结构上进 `RadiusUbDirect`）：
  ① n=6144, m=400, r=15 ⇒ 每查询全域期望命中 ≈27（<20 的约 10%）⇒ 绝大多数走阶梯，
    同时覆盖 `rsvdCnt>=kk` 收口与 `rsvdCnt<kk` 稀疏兜底；
  ② n=6144, m=400, r=6  ⇒ 期望命中 ≈4 ⇒ 全部落稀疏兜底（整行 -1 + 逐命中写回）；
  ③ n=4097, m=400, r=15 ⇒ alN=4608 档 + 末组 `gn=10`（Tb=8 批 + 残留 2 条未覆盖路）。
判据：A 列（标量链 golden）与 B 列（向量臂）逐字节相同；插桩版另报 G_UD_FULL / G_UD_SPARSE。
"""
import importlib.util, io, os, re, subprocess, sys, zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v2016-c6-fasttail'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, 'research', '2dtile', '_v2016c6'); os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('c6-ub-n6144-d2-k20-r15', 6144, 400, 2, 20, 15.0, 'f32', False, False, 400),
    ('c6-ub-n6144-d2-k20-r6',  6144, 400, 2, 20,  6.0, 'f32', False, False, 400),
    ('c6-ub-n4097-d2-k20-r15', 4097, 400, 2, 20, 15.0, 'f32', False, False, 400),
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
 ("        a.q1 = c.M * (bid + 1) / bn;", "        a.q1 = c.M * (bid + 1) / bn;\n        a.bn = bn; a.bid = bid;   // [v2016 专项] 注入分区"),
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
    p = os.path.join(OUTD, 'drv_ub.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(d)
    return p

DRV_UB = make_drv()

def compose(vec, tag, instrument=False):
    with io.open(ab.SHIM, encoding='utf-8') as f: shim = f.read()
    with io.open(DRV_UB, encoding='utf-8') as f: drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = ['// v2016 c6 专项 %s %s' % (PKG, tag), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链']
    if instrument:
        c2 = core.replace('            if (rsvdCnt >= kk32) {',
                          '            if (rsvdCnt >= kk32) { ++G_UD_FULL;', 1)
        c2 = c2.replace('                const int32_t nh = (rsvdCnt > kk32) ? kk32 : rsvdCnt;',
                        '                ++G_UD_SPARSE;\n                const int32_t nh = (rsvdCnt > kk32) ? kk32 : rsvdCnt;', 1)
        assert c2 != core and c2.count('G_UD_FULL') == 1
        parts.append('static long long G_UD_FULL = 0, G_UD_SPARSE = 0;')
        core = c2
    parts += [core, drv]
    if instrument:
        parts.append('struct _V2016Rep { ~_V2016Rep() { fprintf(stderr, "G_UD_FULL=%lld '
                     'G_UD_SPARSE=%lld\\n", G_UD_FULL, G_UD_SPARSE); } } _v2016rep;')
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f: f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or '')); raise SystemExit('编译失败 ' + tag)
    return exe

def main():
    exA = compose(False, 'A'); exB = compose(True, 'B'); exI = compose(True, 'I', True)
    print('== v2016 c6 专项（RadiusUbDirect，bn=40 判题拓扑） ==')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 40); rB, eB = ab.run(exB, c, oB, 40)
        if rA is None or rB is None:
            print('  %-24s 运行失败 A=%s B=%s' % (name, eA, eB)); bad += 1; continue
        ok = (rA == rB)
        oI = os.path.join(OUTD, '%s.%s.I.txt' % (PKG, name))
        rI, eI = ab.run(exI, c, oI, 40)
        mm = re.search(r'G_UD_FULL=(\d+) G_UD_SPARSE=(\d+)', eI or '')
        gfull = int(mm.group(1)) if mm else -1
        gsp = int(mm.group(2)) if mm else -1
        print('  %-24s A==B: %-5s  I==B: %-5s  G_UD_FULL=%-5d G_UD_SPARSE=%-5d' %
              (name, ok, (rI == rB), gfull, gsp))
        if not ok or rI != rB: bad += 1
    print('\nRESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1

sys.exit(main())
