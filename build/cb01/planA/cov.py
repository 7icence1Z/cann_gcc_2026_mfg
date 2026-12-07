# -*- coding: utf-8 -*-
"""`v1300-us4plana` 的 **进臂路由 + 新路真实执行次数** 报告（新建脚本，不是常设门禁）。

## 为什么必须有这一个脚本
`v1231-idrow` 七道门全绿，但它那条新机制在本地 37 个用例里**只真跑了 2 个**
⇒ "全绿"等于"旧路自比旧路"（AGENTS 纪律 ⑳ / §8.5）。本脚本回答四件事，全部**问内核**：

  ① **8 个判题格各进哪条臂**（cells / segvec / gridscan / vecgate / rangeblocked / 标量链）。
  ② **新机制（全局下标表 `Adds(ixi, …)`，改动 2）在每个用例里真的执行了几次**
     —— 计的是**指令执行次数**，不是"门条件为真"的次数：`Adds` 只在 `dlt != 0` 时才发，
        探针打在 `Adds` 那一行**后面**，所以 rowOK 真而 `dlt == 0` 的块不会虚增。
  ③ **每个查询是否真的走进 4 槽向量写**（`nhx >= 8`）还是退回标量（`0 < nhx < 8` / 零命中）。
  ④ **判题拓扑 `bn=40` 下每核**的进臂与执行情况 + `Σnq == m` 校验。

## 做法
在内存里给内核打探针（`fprintf(stderr, "[V1300COV] …")`），只落在 `build/cb01/planA/_cov/`
的临时 TU 里；**`ops/` 里的包一个字节都不动**。编译用与门禁**完全相同**的 shim + driver
（`build/research/2dtile/{shim2dt.h,drv.cpp}`）。

## 两趟（与 `build/v1231_cov.py` 同一条理由）
`bs` 的最后一条是 `(reinterpret_cast<uint64_t>(a.o0) & 31u) == 0`，而本地驱动的 `o0` 来自
`std::vector<int64_t>`（只保证 16 B 对齐）⇒ `raw` 趟有一半概率把 `bs` 打成假，那是**仿真器假象**。
判题机的 `out` 是 `aclrtMalloc` 出来的、恒 512 B 对齐 ⇒ **`aln` 趟才是判题机代用**。

## 用法
    python -B build\\cb01\\planA\\cov.py [包名，默认 v1300-us4plana]
退出码 0 = 报告生成成功（覆盖度报告，不判 PASS/FAIL）。
"""
import ast
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1300-us4plana'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, '_cov')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PFX = '[V1300COV]'

PC_DEFS = (
    '#define PC_FMT_ARM   "' + PFX + ' arm %s v=%ld\\n"\n'
    '#define PC_FMT_CHUNK "' + PFX + ' chunk q0=%d q1=%d bs=%d burst=%d seg=%d ign=%d'
    ' segGate=%d k=%ld ntab=%u nq=%ld wok=%d aln=%d nslot=%ld\\n"\n'
    '#define PC_FMT_ADDS  "' + PFX + ' adds q0=%d q1=%d dlt=%d ixg=%d ntab=%u\\n"\n'
    '#define PC_FMT_NHX   "' + PFX + ' nhx q0=%d q1=%d nhx=%ld nh=%ld cntq=%ld\\n"\n'
)

MACROS = '''
static inline void HRP(const char *tag, long v) {
    std::fprintf(stderr, PC_FMT_ARM, tag, v);
}
'''

# ================================================================ 探针锚点
ARMS = [
    ('cells-try',
     '    if (a.bx == 1 && a.by == 1 && armWorth &&\n'
     '        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '    { HRP("arm-cellstry", (long)(int)armWorth); }\n'
     '    if (a.bx == 1 && a.by == 1 && armWorth &&\n'
     '        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('segvec',
     '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        { HRP("arm-segvec", 0); }\n'
     '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('grid32',
     '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '            { HRP("arm-grid32", 0); }\n'
     '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('vecgate32',
     '        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;',
     '        { HRP("arm-vecgate32", 0); }\n'
     '        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;'),
    ('grid16',
     '            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '            { HRP("arm-grid16", 0); }\n'
     '            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('vecgate16',
     '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;',
     '        { HRP("arm-vecgate16", 0); }\n'
     '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;'),
    ('rblk',
     '        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n        return;',
     '        { HRP("arm-rblk", 0); }\n'
     '        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n        return;'),
]

A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
P_ROWOK = (A_ROWOK + '\n'
           '            { std::fprintf(stderr, PC_FMT_CHUNK, (int)a.q0, (int)a.q1, (int)bs,'
           ' (int)sk.burst, (int)a.seg, (int)a.ignSame, (int)segGate, (long)a.k, (unsigned)ntab,'
           ' (long)nq, (int)wOK, (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long)nslot); }')

A_ADDS = 'Adds(ixi, ixi, dlt, (int32_t)ntab);'
P_ADDS = (A_ADDS + '\n'
          '                        { std::fprintf(stderr, PC_FMT_ADDS, (int)a.q0, (int)a.q1,'
          ' (int)dlt, (int)ixbias, (unsigned)ntab); }')

A_NHX = '                            const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'
P_NHX = (A_NHX + '\n'
         '                            { std::fprintf(stderr, PC_FMT_NHX, (int)a.q0, (int)a.q1,'
         ' (long)nhx, (long)nh, (long)cntq); }')

# B 趟：把驱动的 `o0` 强推到 32 B 对齐（判题机 `aclrtMalloc` 代用）。只改临时副本。
DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')


def instrument(core):
    for name, anchor, repl in [('rowOK', A_ROWOK, P_ROWOK),
                               ('adds', A_ADDS, P_ADDS),
                               ('nhx', A_NHX, P_NHX)]:
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）：内核结构与预期不符，拒绝出报告。'
                             % (name, n))
        core = core.replace(anchor, repl)
    for name, anchor, repl in ARMS:
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('进臂锚点 `%s` 命中 %d 次（应为 1）。' % (name, n))
        core = core.replace(anchor, repl)
    return core


def compose(align):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if align:
        if drv.count(DRV_PAD_OLD) != 1:
            raise SystemExit('驱动的 PAD 那两行变了，B 趟的对齐补丁对不上：请核对 drv.cpp。')
        drv = drv.replace(DRV_PAD_OLD, DRV_PAD_NEW)
    core = instrument(ab.SIM.extract_core(KERNEL))
    parts = [
        '// 自动生成，勿手改（build/cb01/planA/cov.py）  %s  探针版（只用于覆盖度报告）%s'
        % (PKG, '  [B 趟：o0 强推 32 B 对齐]' if align else ''),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', PC_DEFS, MACROS,
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tag = 'aln' if align else 'raw'
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败（%s 趟）' % tag)
    return exe


# ================================================================ 用例
def caselist(path):
    """从冻结的门禁脚本里把 `CASES = [...]` 抽出来（AST 字面量，不执行那个脚本）。"""
    with io.open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read(), filename=path)
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id == 'CASES':
                return ast.literal_eval(node.value)
    raise SystemExit('在 %s 里找不到 CASES = [...]' % path)


CELLS_SUITE = caselist(os.path.join(ROOT, 'build', '_suite_cells.py'))
VEC_SUITE = caselist(os.path.join(ROOT, 'build', '_suite_vec.py'))


def by_name(cases, name):
    for c in cases:
        if c[0] == name:
            return c
    raise SystemExit('用例集里没有 %s' % name)


# 8 个判题格的代表 fixture（形状普查口径见 AGENTS §0.3；n/m 未知的格取已知下界量级）。
# c4/c5 直接借用 `_suite_cells` 里已有的 c4like/c5like（它们就是为这两格造的），
# 其余六格自造。r=6.0 与现成 fixture 同密度（判题数据是稀疏的，命中率 10~20%）。
CELLS = [
    ('c1', 'c1-d3-f32-m75k32', 4097, 75, 3, 32, 6.0, 'f32', 1, 1, False, False, 400,
     'D3 / fp32 / 单批 / TP1 m*k=2400'),
    ('c2', 'c2-f32-bx3-m20', 4097, 20, 2, 16, 6.0, 'f32', 3, 1, False, False, 400,
     'fp32 / 多批 bx>1 / m=20（判题 blockDim=20）'),
    ('c3', 'c3-f16-k64-single', 4097, 75, 2, 64, 6.0, 'f16', 1, 1, False, False, 400,
     'fp16 / K>=64 / 单批'),
    ('c4', 'cells-c4like-k64', 0, 0, 0, 0, 0.0, '-', 0, 0, False, False, 0,
     'fp32 / D2 / K>=64 / 单批（直接借 _suite_cells 的 c4like）'),
    ('c5', 'cells-c5like-f16-k64', 0, 0, 0, 0, 0.0, '-', 0, 0, False, False, 0,
     'fp16 / D3 / K>=64 / 单批（直接借 _suite_cells 的 c5like）'),
    ('c6', 'c6-f32-d2-k16-n4k', 4097, 520, 2, 16, 6.0, 'f32', 1, 1, False, False, 400,
     'fp32 / 单批 / n<8192 / k<64 / D2 ⇒ NB=512 档'),
    ('c7', 'c7-f16-d2-m75k32', 4097, 75, 2, 32, 6.0, 'f16', 1, 1, False, False, 400,
     'fp16 / D2 / 单批 / TP1'),
    ('c8', 'c8-f16-d3-by2-m20', 4097, 20, 3, 16, 6.0, 'f16', 1, 2, False, False, 400,
     'fp16 / D3 / 多批 bx=1 by>1 / m=20'),
]


def cell_tuple(row):
    """把 CELLS 的一行变成 case_of 的关键字参数（c4/c5 去现成用例集里取）。"""
    (lbl, nm, n, m, d, k, r, dt, bx, by, ign, same, half, why) = row
    if n == 0:
        c = by_name(CELLS_SUITE, nm)
        _nm, n, m, d, k, r, dt, ign, same, half = c
        bx = by = 1
    return dict(name=nm, n=n, m=m, d=d, k=k, r=r, dt=dt, bx=bx, by=by,
                ign=ign, same=same, half=half)


def run_one(exe, kw, tag, bn):
    seed = ((zlib.crc32(kw['name'].encode('utf-8')) & 0xFFFF) + 7) & 0xFFFF
    _nm, c = ab.case_of(kw['name'], kw['n'], kw['m'], kw['d'], kw['k'], kw['r'],
                        ign=kw['ign'], dtype=kw['dt'], seed=seed, same=kw['same'],
                        half=kw['half'], bx=kw['bx'], by=kw['by'])
    out = os.path.join(OUTD, '%s.%s.%s.bn%d.txt' % (PKG, tag, kw['name'], bn))
    raw, err = ab.run(exe, c, out, bn)
    return parse(err)


def parse(err):
    d = dict(arms=[], chunk=[], adds=[], nhx=[])
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        body = ln[len(PFX):].strip()
        head = body.split(' ', 1)[0]
        kv = {}
        for it in body.split():
            if '=' in it:
                k, v = it.split('=', 1)
                kv[k] = int(v)
        if head == 'arm':
            d['arms'].append(body.split()[1])
        elif head == 'chunk':
            d['chunk'].append(kv)
        elif head == 'adds':
            d['adds'].append(kv)
        elif head == 'nhx':
            d['nhx'].append(kv)
    return d


def summarize(d):
    ch = d['chunk']
    nhx = [x['nhx'] for x in d['nhx']]
    return dict(
        arms=d['arms'],
        nchunk=len(ch),
        rok=sum(1 for x in ch if x['bs'] and x['burst'] and not x['seg'] and not x['ign']
                and not x['segGate'] and 0 < x['k'] <= 256 and x['k'] % 4 == 0 and x['ntab'] >= 8),
        nq=len(nhx),
        nvec=sum(1 for v in nhx if v >= 8),
        nfb=sum(1 for v in nhx if 0 < v < 8),
        nzero=sum(1 for v in nhx if v <= 0),
        nadds=len(d['adds']),
        cores=sorted({(x['q0'], x['q1']) for x in ch}),
        adds_per_core=d['adds'],
        vec_per_core=d['nhx'],
    )


def armline(arms):
    if not arms:
        return '（无臂 ⇒ 标量链）'
    seen, out = set(), []
    for a in arms:
        if a not in seen:
            seen.add(a)
            out.append(a)
    return '+'.join(out)


def main():
    print('== 进臂路由 + 新路执行次数报告：%s ==' % PKG)
    print('   内核 %s  (%d B)' % (os.path.relpath(KERNEL, ROOT), os.path.getsize(KERNEL)))
    exe_a = compose(False)
    exe_b = compose(True)
    print('   探针版编译 OK（A 趟 = 门禁同款驱动 / B 趟 = o0 强推 32 B 对齐 = 判题机代用）')
    print('   探针：arm×7（cells-try/segvec/grid32/vecgate32/grid16/vecgate16/rblk）'
          ' + chunk-rowOK + Adds(ixi) 执行 + 每查询 nhx')

    kws = {row[0]: cell_tuple(row) for row in CELLS}

    # ---------------- ① 8 个判题格（bn=1，A/B 两趟）
    print('')
    print('== ① 8 个判题格的代表 fixture（bn=1）==')
    hdr = ('  %-3s %-24s %-34s %5s %5s %6s %5s %5s %5s %5s'
           % ('格', '用例', '进臂', 'chunk', 'rowOK', '查询', 'vec', '退回', '零命中', 'Adds'))
    print(hdr)
    res = {}
    for row in CELLS:
        lbl = row[0]
        kw = kws[lbl]
        A = summarize(run_one(exe_a, kw, 'raw', 1))
        B = summarize(run_one(exe_b, kw, 'aln', 1))
        res[lbl] = (kw, A, B)
        s = B
        print('  %-3s %-24s %-34s %5d %5d %6d %5d %5d %5d %5d'
              % (lbl, kw['name'], armline(s['arms']), s['nchunk'], s['rok'], s['nq'],
                 s['nvec'], s['nfb'], s['nzero'], s['nadds']))
        print('      依据：%s' % row[13])
        if (A['rok'], A['nadds'], A['nvec']) != (B['rok'], B['nadds'], B['nvec']):
            print('      ⚠️ raw 趟差（本地 o0 对齐假象）：rowOK %d→%d / Adds %d→%d / vec %d→%d'
                  % (A['rok'], B['rok'], A['nadds'], B['nadds'], A['nvec'], B['nvec']))

    # ---------------- ② 两个常设内核门禁用例集（bn=1，B 趟）
    print('')
    print('== ② 常设门禁用例集（bn=1，B 趟 = 判题机代用）==')
    for suite, cs in (('_suite_vec.py', VEC_SUITE), ('_suite_cells.py', CELLS_SUITE)):
        print('  --- %s：%d 个用例' % (suite, len(cs)))
        tot = hit = 0
        for (name, n, m, d, k, r, dt, ign, same, half) in cs:
            kw = dict(name=name, n=n, m=m, d=d, k=k, r=r, dt=dt, bx=1, by=1,
                      ign=ign, same=same, half=half)
            s = summarize(run_one(exe_b, kw, 'aln', 1))
            tot += 1
            if s['nadds'] or s['nvec']:
                hit += 1
            print('    %-24s %-30s rowOK=%-3d 查询=%-4d vec=%-4d 退回=%-3d 零命中=%-4d Adds=%-4d'
                  % (name, armline(s['arms']), s['rok'], s['nq'], s['nvec'],
                     s['nfb'], s['nzero'], s['nadds']))
        print('    ⇒ 有新机制执行的用例 %d / %d' % (hit, tot))

    # ---------------- ③ bn=40（判题拓扑）每核
    print('')
    print('== ③ 判题拓扑 bn=40：每核进臂 / 执行 / Σnq == m ==')
    for row in CELLS:
        lbl = row[0]
        kw = kws[lbl]
        s = summarize(run_one(exe_b, kw, 'aln40', 40))
        m = kw['m']
        qsum = sum(q1 - q0 for (q0, q1) in s['cores'])
        adds = {}
        for x in s['adds_per_core']:
            adds[(x['q0'], x['q1'])] = adds.get((x['q0'], x['q1']), 0) + 1
        vec = {}
        for x in s['vec_per_core']:
            if x['nhx'] >= 8:
                vec[(x['q0'], x['q1'])] = vec.get((x['q0'], x['q1']), 0) + 1
        ncore = len(s['cores'])
        if not s['nchunk']:
            print('  %-3s %-24s %-26s 不进 RadiusGridScan ⇒ 本节不适用（cells 臂 / 段压实臂的内部）'
                  % (lbl, kw['name'], armline(s['arms'])))
            continue
        print('  %-3s %-24s %-26s 活动核=%-3d/40  Σnq=%-6d m=%-6d  %s'
              % (lbl, kw['name'], armline(s['arms']), ncore, qsum, m,
                 'OK' if qsum == m else '❌ 不等'))
        print('      rowOK chunk=%d 查询=%d vec=%d 退回=%d 零命中=%d Adds=%d'
              % (s['rok'], s['nq'], s['nvec'], s['nfb'], s['nzero'], s['nadds']))
        print('      每核 Adds 次数: %s'
              % ', '.join('%d:%d' % (i, adds[k]) for i, k in enumerate(sorted(adds))))
        miss = [i for i, k in enumerate(sorted(adds)) if k not in vec]
        print('      Adds 覆盖的核 %d/%d；其中 vec(nhx>=8) 也非零的核 %d/%d%s'
              % (len(adds), ncore, len(adds) - len(miss), len(adds),
                 '' if not miss else ('  ← 只有退回/零命中：核 %s'
                                      % ','.join(str(i) for i in miss))))

    # ---------------- ④ 自造稠密 fixture：把新路压到 100% 查询覆盖（bn=1 与 bn=40）
    print('')
    print('== ④ 自造稠密 fixture（r=2.0 / half=4，与 `_suite_vec` 的 dense-* 同口径）==')
    print('   目的：现成门禁用例在判题密度下 `nhx>=8` 几乎从不成立（见 ②：vec 只在 dense-* 非零）')
    print('   ⇒ 必须自己把新路压满，否则「全绿」仍等于「旧路自比旧路」。')
    print('  %-22s %-26s %6s %5s %5s %6s %5s %5s %5s'
          % ('稠密用例', '进臂', 'bn', 'chunk', 'rowOK', '查询', 'vec', '退回', 'Adds'))
    DENSE = [
        ('d-c1-d3-f32-k32', 4097, 75, 3, 32, 'f32', 1, 1),
        ('d-c1-d3-f32-k8-n8k', 8193, 20, 3, 8, 'f32', 1, 1),
        ('d-c3-f16-d2-k64', 4097, 75, 2, 64, 'f16', 1, 1),
        ('d-c3b-f16-d3-k64-n257', 257, 75, 3, 64, 'f16', 1, 1),
        ('d-c6-f32-d2-k16-m520', 4097, 520, 2, 16, 'f32', 1, 1),
        ('d-c7-f16-d2-k32', 4097, 75, 2, 32, 'f16', 1, 1),
        ('d-k256-d3-f32', 1025, 75, 3, 256, 'f32', 1, 1),
        ('d-fullk-k8-d2', 1025, 1025, 2, 8, 'f32', 1, 1),
    ]
    for (nm, n, m, d, k, dt, bx, by) in DENSE:
        r, same = 2.0, False
        if nm.startswith('d-fullk'):
            r, same = 100.0, True
        kw = dict(name=nm, n=n, m=m, d=d, k=k, r=r, dt=dt, bx=bx, by=by,
                  ign=False, same=same, half=4)
        for bn in (1, 40):
            s = summarize(run_one(exe_b, kw, 'aln', bn))
            print('  %-22s %-26s %6d %5d %5d %6d %5d %5d %5d'
                  % (nm, armline(s['arms']), bn, s['nchunk'], s['rok'], s['nq'],
                     s['nvec'], s['nfb'], s['nadds']))
    print('')
    print('')
    print('说明：`raw` 趟的 `bs=0` 是本地 `o0` 只 16 B 对齐造成的**仿真器假象**，判题机 `out` 恒 512 B 对齐。')
    print('      `rowOK` 只是写端向量化门，不是正确性门；它为假的查询/块仍走 v940 原路，')
    print('      逐字节对拍结论（五道门）不受影响。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
