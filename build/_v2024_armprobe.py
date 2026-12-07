# -*- coding: utf-8 -*-
"""臂进入探针 + 闸门逐条追踪：c6 到底进哪条臂、`RadiusUbDirect` 又被哪一道闸挡回？

## 为什么必须做

`RadiusUbDirect`（c6 的 UB 驻留直扫臂）入口闸里有这一行（v2024 L3735-3736，v2014 同一行）：

    //   本臂只接 c6 的 `k % 8 != 0` 档（`k % 8 == 0` 一定走 `Process()` 快路、窗口连续）。
    if ((kk & 7) == 0) { return false; }

而 `FACTS.md` 三处独立记录 c6 = `k = 16`（§52 表 / L5812 / L4422）⇒ `16 % 8 == 0`
⇒ **c6 会被这一行挡掉，v2016 改写的那段 fasttail 根本不在 c6 的执行路径上**。
若成立，则「c6 256.105 → 287.036 由 v2016 fasttail 造成」这条归因是**错的**。

## 做法

① 在每个臂的函数体最前面插计数器（只看"调用次数"，**不是**耗时）；
② 把 `RadiusUbDirect` 体内每条 `return false/true` 编号，读出**第一道拒绝闸**；
③ `bn` 显式设成判题机值 40，并注入 `a.bn/a.bid`（否则本臂 fail-closed；
   `build/_suite_vec.py` / `build/v1032_pc.py` 的 drv **都不注入** ⇒ 那两道门对本臂零覆盖）。

用法: python -X utf8 -B build/_v2024_armprobe.py [包名] [bn]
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
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v2024-c2direct-clean'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v2024_audit', '_armprobe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ARMS = [
    ('RadiusSmallDirect', 'SMALL'),
    ('RadiusQueryCells', 'CELLS'),
    ('RadiusUbDirect', 'UD'),
    ('RadiusRunSegVec', 'SEGVEC'),
    ('RadiusC3Tile4', 'C3T4'),
    ('RadiusGridScan', 'GRID'),
    ('RadiusVecGateScan', 'VGS'),
    ('RadiusScanQuery', 'SCANQ'),
]

CASES = [
    # c6 文档形状（v1540-c6frame NOTES §②：m=52 028 / k=16 / D=2 / fp32 / 单批 / n∈[4097,8192]）
    #   ⚠️ m 必须按 52 028 来：`RadiusC3Tile4` 的进臂闸含 `nq/kk >= 8`，而 c6 每核 nq = 52028/40 ≈ 1301
    #   ⇒ 只有大 m 才会让 C3Tile4 与 GridScan 的**真实竞争关系**显出来（m=1200 时每核 30 条 ⇒ 假象）。
    ('c6-doc-m52028-k16', 6000, 52028, 2, 16, 6.0, 'f32', False, False, 400),
    ('c6-k20-m52028',     6000, 52028, 2, 20, 6.0, 'f32', False, False, 400),   # k%8!=0 对照
    ('c6-k16-m52032',     6000, 52032, 2, 16, 6.0, 'f32', False, False, 400),   # m*k%8==0 对齐对照
]


def find_body(lines, name):
    """返回 (签名末行 idx, 函数体末行 idx)，找不到返回 None。"""
    for i, l in enumerate(lines):
        if re.search(r'\b%s\s*\(' % name, l) and not l.rstrip().endswith(';') \
           and not l.lstrip().startswith(('if', 'return', '//')):
            depth, j, started = 0, i, False
            while j < len(lines):
                depth += lines[j].count('(') - lines[j].count(')')
                if depth > 0:
                    started = True
                if started and depth <= 0:
                    break
                j += 1
            if j >= len(lines) or not lines[j].rstrip().endswith('{'):
                continue
            d2 = 0
            for k in range(j, len(lines)):
                d2 += lines[k].count('{') - lines[k].count('}')
                if d2 == 0 and k > j:
                    return j, k
            return j, len(lines) - 1
    return None


def instrument(core):
    lines = core.split('\n')
    hits = {}
    # ① 各臂入口计数
    for fn, tag in ARMS:
        sp = find_body(lines, fn)
        if sp is None:
            continue
        j = sp[0]
        lines.insert(j + 1, '    ++G_ARM_%s;' % tag)
        hits[tag] = hits.get(tag, 0) + 1
    # ② UbDirect 的闸后计数 + 逐条 return 编号
    nmap = []
    sp = find_body(lines, 'RadiusUbDirect')
    for k in range(sp[0] + 1, sp[1] + 1):
        l = lines[k]
        if '(kk & 7) == 0' in l:
            l = l + ' ++G_UD_BODY;'
            hits['UD_BODY'] = hits.get('UD_BODY', 0) + 1
        for val in ('false', 'true'):
            pat = 'return %s;' % val
            while pat in l:
                idx = len(nmap)
                nmap.append((idx, val, l.strip()[:110]))
                l = l.replace(pat, 'return (++G_UD_R%d, %s);' % (idx, val), 1)
        lines[k] = l
    print('   插桩命中：%r ; UbDirect return 点 %d 个' % (hits, len(nmap)))
    for idx, val, txt in nmap:
        print('     R%-2d %-5s %s' % (idx, val, txt))
    return '\n'.join(lines), nmap


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    anchor = '        a.q1 = c.M * (bid + 1) / bn;'
    assert drv.count(anchor) == 1, drv.count(anchor)
    drv = drv.replace(anchor, anchor + '\n        a.bn = bn; a.bid = bid;')
    # `RadiusUbDirect` 的 C1 对齐闸要求 `o0/o1` 64 B 对齐；drv 原来用 `big.data() + PAD`，
    # `std::vector<long long>` 只保证 16 B ⇒ 本臂在本地恒被 R3 挡回（正是探针第一轮看到的）。
    # 这里把 PAD 改成"运行期算出的对齐垫"，其余 canary / 拷回逻辑跟着用 PADX。
    for old, new in [
        ('std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
         'std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 16), 424242);'),
        ('__gm__ int64_t *o0 = big.data() + PAD;',
         'int64_t PADX = PAD + ((int64_t)((64u - (((uint64_t)big.data()) & 63u)) & 63u) / 8);\n'
         '    __gm__ int64_t *o0 = big.data() + PADX;'),
        ('big[(size_t)(2 * E + PAD + t)]', 'big[(size_t)(2 * E + PADX + t)]'),
        ('out[(size_t)t] = big[(size_t)(PAD + t)]', 'out[(size_t)t] = big[(size_t)(PADX + t)]'),
    ]:
        n = drv.count(old)
        assert n >= 1, ('drv 锚点缺失', old[:60], n)
        drv = drv.replace(old, new)
    core, nmap = instrument(ab.SIM.extract_core(KERNEL))
    decls = ['static long long G_ARM_%s = 0;' % t for _f, t in ARMS]
    decls += ['static long long G_UD_BODY = 0;']
    decls += ['static long long G_UD_R%d = 0;' % i for i in range(len(nmap))]
    fmt = ' '.join(t + '=%lld' for _f, t in ARMS) + ' UD_BODY=%lld'
    args = ', '.join('G_ARM_' + t for _f, t in ARMS) + ', G_UD_BODY'
    for i in range(len(nmap)):
        fmt += ' R%d=%%lld' % i
        args += ', G_UD_R%d' % i
    rep = ('struct _Rep { ~_Rep() { fprintf(stderr, "ARMS ' + fmt + '\\n", ' + args +
           '); } } _rep;')
    parts = ['// armprobe  %s  bn=%d' % (PKG, BN),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '\n'.join(decls), rep, core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '')[-4000:] + (p.stderr or '')[-4000:])
        raise SystemExit('编译失败: %s' % PKG)
    print('  编译 OK: %s.exe' % PKG)
    return exe


def main():
    print('== 臂进入探针 · %s · bn=%d ==' % (PKG, BN))
    exe = compose()
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        o = os.path.join(OUTD, '%s.%s.txt' % (PKG, name))
        rb, err = ab.run(exe, c, o, BN)
        mm = re.search(r'ARMS (.*)', err or '')
        print('  %-15s n=%-5d m=%-5d k=%-3d | %s'
              % (name, n, m, k, (mm.group(1) if mm else '(无计数: %s)' % (err or '')[-200:])))
    return 0


sys.exit(main())
