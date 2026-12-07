# -*- coding: utf-8 -*-
"""`v1450-rowseg` 的 **`rowOK` 覆盖率 + 逐命中条数** 报告（新建脚本，**不是**常设门禁）。

## 回答哪三个问题

  ① **覆盖**：c2（`bx>1`，fp32）/ c8（`bx==1 ∧ by>1`，fp16）上 `rowOK` 为真的 chunk 数与
     「被 `rowOK` 覆盖的查询数 / 总查询数」。父包（门里带 `(!a.seg)`）= 0。
  ② **负对照**：把 `(!a.seg)` **加回去**（同一份内核源码，只在内存里改回父包那一行）⇒ 覆盖率必须回 0。
     这条是本包"是这一项在起作用"的唯一证据。
  ③ **逐命中的价**：`rowOK` 假 ⇒ 每命中一次 `RadiusPut2`（burst 时 = 2 次 UB `SetValue`）；
     `rowOK` 真 ⇒ 8 槽一组（`Adds`+`Cast`+`Duplicate`+`Cast`）一次吃掉 8 条
     ⇒ 报「被向量写消掉的槽数 / 仍逐槽标量写的槽数」。

## 为什么必须问内核（不能从参数静态推）
`rowOK` 是**运行期**门（`bs` 依赖 UB 容量 / 所有权 / 32 B 对齐 / 每核查询区间）
⇒ 本脚本把内核源码在内存里打 4 处 `fprintf` 探针，用**与门禁完全相同**的
shim + driver（`build/research/2dtile/{shim2dt.h,drv.cpp}`）编可执行，逐用例跑。
**`ops/` 里的包一个字节不动**：临时 TU / exe / 输出全在本目录 `_attempt/cov/`。

## 两趟（仪器陷阱 #1：`bs` 里那条 `o0 & 31`）
A 趟 = 门禁同款驱动（本地 `std::vector` 只保证 16 B 对齐 ⇒ `aln` 由 malloc 决定，**不是**真门）；
B 趟 = 把驱动的 `o0` 强推到 32 B（判题机 `aclrtMalloc` 恒 512 B 的代用）⇒ **结论只认 B 趟**。

## 用法
    python -B build\\cb01\\rowseg\\cov.py            # gate=on（本包）+ gate=seg（负对照=父包）
    python -B build\\cb01\\rowseg\\cov.py --only=on
退出码 0 = 报告生成成功（覆盖度/条数报告，不判 PASS/FAIL）。报告同时写 `cov_report.txt`（UTF-8/LF）。
"""
import ast
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_attempt', 'cov')
REPORT = os.path.join(HERE, 'cov_report.txt')

PKG = 'v1450-rowseg'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
import numpy as np  # noqa: E402

ab.CASE = os.path.join(OUTD, '_case.txt')

PFX = '[ROWSEG]'
WSLOT = 4096
LOG = []


def log(s=''):
    line = str(s)
    LOG.append(line)
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.encode('ascii', 'replace').decode('ascii'))


# ---------------------------------------------------------------- 探针锚点（全部要求命中 1 次）
A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
A_NHX = 'const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'
A_M4 = 'const int64_t m4 = ((nhx - done) / 8) * 8;'
A_OLD = '}   // ← rowOK == false 的老路到此为止'

S_ON = 'sk.burst && (!a.ignSame) && (!segGate)'                     # 本包 v1450
S_SEG = 'sk.burst && (!a.seg) && (!a.ignSame) && (!segGate)'        # 父包 v1231-idrow / 负对照

P_ROWOK = (A_ROWOK + '\n'
           '            { std::fprintf(stderr, "' + PFX + ' chunk bs=%d burst=%d seg=%d ign=%d'
           ' segGate=%d k=%lld ntab=%u nb=%lld nq=%lld wok=%d aln=%d nslot=%lld'
           ' qs0=%lld qs1=%lld qbase=%lld sbase=%lld\\n", (int)bs,'
           ' (int)sk.burst, (int)a.seg, (int)a.ignSame, (int)segGate, (long long)a.k, (unsigned)ntab,'
           ' (long long)NB, (long long)nq, (int)wOK,'
           ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long long)nslot,'
           ' (long long)qs0, (long long)qs1, (long long)qbase, (long long)sbase); }')
P_NHX = (A_NHX + '\n'
         '                            { std::fprintf(stderr, "' + PFX + ' nhx nh=%lld nhx=%lld\\n",'
         ' (long long)nh, (long long)nhx); }')
P_M4 = (A_M4 + '\n'
        '                                        { std::fprintf(stderr, "' + PFX +
        ' m4 nhx=%lld hd=%lld m4=%lld\\n", (long long)nhx, (long long)h1, (long long)m4); }')
P_OLD = ('                        { std::fprintf(stderr, "' + PFX + ' old nh=%lld burst=%d\\n",'
         ' (long long)nh, (int)sk.burst); }\n' + A_OLD)

DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')


def instrument(core, gate):
    if gate == 'seg':
        n = core.count(S_ON)
        if n != 1:
            raise SystemExit('锚点 S_ON 命中 %d 次（应为 1）' % n)
        core = core.replace(S_ON, S_SEG)
    else:
        n = core.count(S_ON)
        if n != 1:
            raise SystemExit('锚点 S_ON 命中 %d 次（应为 1）' % n)
        if core.count(S_SEG) != 0:
            raise SystemExit('gate=on 时内核里不该出现 `(!a.seg)` 那项')
    for name, anchor, repl in (('rowOK', A_ROWOK, P_ROWOK), ('nhx', A_NHX, P_NHX),
                               ('m4', A_M4, P_M4), ('old', A_OLD, P_OLD)):
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）：内核结构与预期不符' % (name, n))
        core = core.replace(anchor, repl)
    return core


def compose(gate, align):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if align:
        if drv.count(DRV_PAD_OLD) != 1:
            raise SystemExit('驱动的 PAD 那两行变了，B 趟对齐补丁对不上：请核对 drv.cpp')
        drv = drv.replace(DRV_PAD_OLD, DRV_PAD_NEW)
    core = instrument(ab.SIM.extract_core(KERNEL), gate)
    parts = [
        '// 自动生成，勿手改（build/cb01/rowseg/cov.py）  %s gate=%s%s  探针版'
        % (PKG, gate, '  [B 趟 o0 强推 32 B]' if align else ''),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tag = '%s_%s' % ('aln' if align else 'raw', gate)
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败（gate=%s align=%s）' % (gate, align))
    return exe


# ---------------------------------------------------------------- 用例
def cloud(rng, cnt, d, half, step=0.5):
    return (rng.integers(-half, half + 1, size=(cnt, d)) * step).astype(np.float32)


def mk(name, n, m, d, k, r, half=12, bx=1, by=1, px=None, py=None, ign=False,
       dtype='f32', seed=1, tailhit=False):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d, half)
    gy = cloud(rng, m, d, half)
    if tailhit:
        gx = gx.copy()
        gx[n - 1] = gy[0]
    if px is None:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
    if py is None:
        py = [int(round(m * i / by)) for i in range(by + 1)]
    c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


def fixtures():
    """§6 的逐格 fixture。名字前缀 = 判题格号，便于直接对表。"""
    L = []
    R = (0.0, 0.1, 0.126, 2.0)
    # ---- c2：m=20 / n=448 / k=32 / D=2 / fp32 / BX>1 ----
    for r in R:
        for ig in (0, 1):
            L.append(mk('c2-r%.3f-ig%d' % (r, ig), 448, 20, 2, 32, r, bx=2, by=1, ign=bool(ig),
                        seed=2100 + int(r * 1000) + 7 * ig))
    L.append(mk('c2-uneq-bx2', 448, 20, 2, 32, 2.0, px=[0, 96, 448], seed=2201))
    L.append(mk('c2-emptybat-bx3', 448, 20, 2, 32, 2.0, bx=3, by=2, px=[0, 0, 200, 448], seed=2202))
    L.append(mk('c2-bx2by2', 448, 20, 2, 32, 2.0, bx=2, by=2, seed=2203))
    L.append(mk('c2-h37', 448, 20, 2, 32, 2.0, half=6, bx=2, seed=2204))       # 判题档 h≈37
    # ---- c8：同 c2 但 fp16、且 bx==1 ∧ by>1 ----
    for r in R:
        for ig in (0, 1):
            L.append(mk('c8-r%.3f-ig%d' % (r, ig), 448, 20, 2, 32, r, bx=1, by=2, ign=bool(ig),
                        dtype='f16', seed=2300 + int(r * 1000) + 7 * ig))
    L.append(mk('c8-uneq-by3', 448, 20, 2, 32, 2.0, dtype='f16', py=[0, 3, 11, 20], seed=2401))
    L.append(mk('c8-emptybat-by3', 448, 20, 2, 32, 2.0, dtype='f16', py=[0, 0, 10, 20], seed=2402))
    L.append(mk('c8-clamp-by4', 448, 20, 2, 32, 2.0, dtype='f16', py=[0, 5, 10, 15, 20], seed=2403))
    L.append(mk('c8-h37', 448, 20, 2, 32, 2.0, half=6, dtype='f16', by=2, seed=2404))
    # ---- c1 / c7：单批回归（m=75 / n=448 / k=32 / D=3）----
    for r in R:
        for ig in (0, 1):
            L.append(mk('c1-r%.3f-ig%d' % (r, ig), 448, 75, 3, 32, r, ign=bool(ig),
                        seed=3100 + int(r * 1000) + 7 * ig))
            L.append(mk('c7-r%.3f-ig%d' % (r, ig), 448, 75, 3, 32, r, dtype='f16', ign=bool(ig),
                        seed=3300 + int(r * 1000) + 7 * ig))
    # c1/c7 的稠密档：必须让 8 槽向量写真跑（`nhx >= 16`），才谈得上"与父包逐项相同"
    L.append(mk('c1-dense', 448, 75, 3, 32, 100.0, half=4, seed=3501))
    L.append(mk('c7-dense', 448, 75, 3, 32, 100.0, half=4, dtype='f16', seed=3502))
    # ---- k 的档（32 B 对齐边界 + 被 a.k 门挡的两档）----
    for k in (4, 8, 256):
        L.append(mk('c2-k%d' % k, 448, 20, 2, k, 2.0, bx=2, seed=2500 + k))
        L.append(mk('c8-k%d' % k, 448, 20, 2, k, 2.0, by=2, dtype='f16', seed=2600 + k))
    for k in (2, 258):
        L.append(mk('c2-k%d' % k, 448, 20, 2, k, 2.0, bx=2, seed=2700 + k))
        L.append(mk('c8-k%d' % k, 448, 20, 2, k, 2.0, by=2, dtype='f16', seed=2800 + k))
    # ---- 密度（half 扫：dense/mid/sparse）----
    for hf in (4, 40, 400):
        L.append(mk('c2-half%d' % hf, 448, 20, 2, 32, 2.0, half=hf, bx=2, seed=2900 + hf))
        L.append(mk('c8-half%d' % hf, 448, 20, 2, 32, 2.0, half=hf, by=2, dtype='f16',
                    seed=2950 + hf))
    # ---- 尾块命中（毒头机制）----
    L.append(mk('c2-tailhit', 448, 20, 2, 32, 2.0, bx=2, tailhit=True, seed=2999))
    return L


def suite_cases():
    """冻结门禁里的 37 条（`ast` 只读常量表，不执行那两个脚本）。"""
    out = []
    for suite in ('_suite_vec.py', '_suite_cells.py'):
        p = os.path.join(ROOT, 'build', suite)
        with io.open(p, encoding='utf-8') as f:
            tree = ast.parse(f.read(), filename=p)
        got = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                t = node.targets[0]
                if isinstance(t, ast.Name) and t.id == 'CASES':
                    got = ast.literal_eval(node.value)
        if got is None:
            raise SystemExit('在 %s 里找不到 CASES' % p)
        for (name, n, m, d, k, r, dt, ign, same, half) in got:
            seed = (__import__('zlib').crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            out.append((name, c))
    return out


# ---------------------------------------------------------------- 判据
def blocker(ch, gate):
    """按内核 `rowOK` 的书写顺序给出**第一条**为假的项。"""
    if not ch['wok']:
        return 'burst/wOK'
    if ch['nslot'] > WSLOT:
        return 'burst/nslot'
    if ch['aln'] != 0:
        return 'burst/aln'
    if not (ch['bs'] and ch['burst']):
        return 'burst/own'
    if gate == 'seg' and ch['seg']:
        return 'seg'
    if ch['ign']:
        return 'ignSame'
    if ch['segGate']:
        return 'segGate'
    if not (ch['k'] > 0 and ch['k'] <= 256 and ch['k'] % 4 == 0):
        return 'k'
    if ch['ntab'] < 8:
        return 'ntab'
    return ''


def parse(err):
    chunks, nhx, m4, old = [], [], [], []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        w = ln[len(PFX):].strip().split()
        if not w:
            continue
        kind, rest = w[0], w[1:]
        d = {}
        for it in rest:
            if '=' not in it:
                continue
            a, b = it.split('=', 1)
            d[a] = int(b)
        {'chunk': chunks, 'nhx': nhx, 'm4': m4, 'old': old}[kind].append(d)
    return chunks, nhx, m4, old


def one(exe, name, c, tag, gate, bn):
    out = os.path.join(OUTD, '%s.%s.bn%d.txt' % (name, tag, bn))
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        return dict(crash=err[:200])
    chunks, nhx, m4, old = parse(err)
    d = dict(crash='', nchunk=len(chunks), nq=0, cov=0, blk='未进 RadiusGridScan',
             nslot_bad=set(), hits_old=0, hits_nhx=0, hits_vec=0, hits_scalar=0,
             nvec_q=len(m4), nfb_q=0, nzero_q=0, seg=0, chunks=chunks)
    if chunks:
        for ch in chunks:
            d['nq'] += ch['nq']
            d['nslot_bad'].add((ch['nslot'] * 8) % 32)
            d['seg'] = ch['seg']
            if blocker(ch, gate) == '':
                d['cov'] += ch['nq']
        rok = [ch for ch in chunks if blocker(ch, gate) == '']
        d['blk'] = (blocker(chunks[0], gate) if not rok
                    else ('-' if len(rok) == len(chunks) else '部分 chunk'))
    d['hits_old'] = sum(o['nh'] for o in old)
    d['hits_nhx'] = sum(x['nhx'] for x in nhx)
    d['hits_vec'] = sum(x['m4'] for x in m4)
    d['hits_scalar'] = d['hits_nhx'] - d['hits_vec']
    d['nfb_q'] = sum(1 for x in nhx if 0 < x['nhx'] < 16)
    d['nzero_q'] = sum(1 for x in nhx if x['nhx'] <= 0)
    return d


def run_all(exe, cases, gate, bn):
    res = {}
    for nm, c in cases:
        res[nm] = one(exe, nm, c, 'g' + gate, gate, bn)
    return res


def tbl_cell(R, names, g, bn):
    log('  %-18s %5s %6s %6s %6s %6s %8s %8s %6s'
        % ('用例', 'chunk', '覆盖q', '总q', '覆盖%', 'Σnq==m', 'vec槽', '标量槽', 'nslot8%32'))
    for nm in names:
        d = R[nm]
        if d['crash']:
            log('  %-18s CRASH %s' % (nm, d['crash']))
            continue
        cov = (100.0 * d['cov'] / d['nq']) if d['nq'] else 0.0
        log('  %-18s %5d %6d %6d %5.0f%% %6s %8d %8d %6s'
            % (nm, d['nchunk'], d['cov'], d['nq'], cov,
               'OK' if d['nq'] == int(_M.get(nm, d['nq'])) else '**%d**' % _M.get(nm),
               d['hits_vec'], d['hits_scalar'],
               ','.join(str(x) for x in sorted(d['nslot_bad'])) or '-'))


_M = {}


def main():
    os.makedirs(OUTD, exist_ok=True)
    only = None
    for a in sys.argv[1:]:
        if a.startswith('--only='):
            only = a.split('=', 1)[1]
    gates = [only] if only else ['on', 'seg']
    fx = fixtures()
    for nm, c in fx:
        _M[nm] = int(c.ptr_y[-1])
    names = [nm for nm, _ in fx]

    log('== rowOK 覆盖率 / 逐命中条数报告：%s ==' % PKG)
    log('   内核 %s（%d B）  md5 见 NOTES.md §1' % (os.path.relpath(KERNEL, ROOT),
                                                os.path.getsize(KERNEL)))
    exes = {}
    for g in gates:
        exes[(g, False)] = compose(g, False)
        exes[(g, True)] = compose(g, True)
        log('   探针版编译 OK：gate=%s（A 趟原样 / B 趟 o0 强推 32 B）' % g)

    allres = {}
    for g in gates:
        for bn in (20, 1):
            for aln in (True, False):
                allres[(g, aln, bn)] = run_all(exes[(g, aln)], fx, g, bn)

    for g in gates:
        for aln in (True, False):
            R = allres[(g, aln, 20)]
            log('')
            log('== gate=%s  bn=20  %s ==' % (g, 'B 趟（o0 强推 32 B = 判题机代用）' if aln else
                                              'A 趟（门禁同款驱动）'))
            tbl_cell(R, names, g, 20)
            tot = sum(R[nm]['nq'] for nm in names)
            bad = [(nm, R[nm]['nq'], _M[nm]) for nm in names
                   if R[nm]['nchunk'] and R[nm]['nq'] != _M[nm]]
            log('  Σnq = %d；Σnq==m 不一致 %d 处%s' % (tot, len(bad),
                                                    '' if not bad else ' ⇒ ' + str(bad[:4])))
            for nm, a, b in bad:
                log('    %s：m=%d 但内核规划了 %d 个 chunk-查询 ⇒ 逐 chunk：' % (nm, b, a))
                for ch in R[nm]['chunks']:
                    log('      qs0=%-4d qs1=%-4d qbase=%-4d nq=%d sbase=%-6d seg=%d'
                        % (ch.get('qs0', -1), ch.get('qs1', -1), ch.get('qbase', -1),
                           ch['nq'], ch.get('sbase', -1), ch['seg']))

    # ---- 逐格汇总（§6 那张表）
    log('')
    log('=' * 110)
    log('== §6 逐格汇总（B 趟 / bn=20）：每格 coverage = 被 rowOK 覆盖的查询 / 该格全部 fixture 的查询')
    log('=' * 110)
    log('  %-4s %-5s %6s %7s %7s %7s %8s %8s %6s %6s'
        % ('格', 'gate', 'chunk', '覆盖q', '总q', '覆盖%', 'vec槽', '标量槽', '8槽组q', 'seg'))
    for g in gates:
        R = allres[(g, True, 20)]
        for cell in ('c2', 'c8', 'c1', 'c7'):
            sub = [nm for nm in names if nm.startswith(cell + '-')]
            ch = sum(R[nm]['nchunk'] for nm in sub)
            cov = sum(R[nm]['cov'] for nm in sub)
            nq = sum(R[nm]['nq'] for nm in sub)
            hv = sum(R[nm]['hits_vec'] for nm in sub)
            hs = sum(R[nm]['hits_scalar'] for nm in sub)
            ho = sum(R[nm]['hits_old'] for nm in sub)
            nv = sum(R[nm]['nvec_q'] for nm in sub)
            seg = set(R[nm]['seg'] for nm in sub)
            log('  %-4s %-5s %6d %7d %7d %6.0f%% %8d %8d %6d %6s'
                % (cell, g, ch, cov, nq, (100.0 * cov / nq) if nq else 0.0, hv, hs, nv,
                   ','.join(str(x) for x in sorted(seg))))
        log('        （c2/c8 的 `旧路命中` = gate=%s 时仍走逐命中链的命中数：%d / %d）'
            % (g, sum(R[nm]['hits_old'] for nm in names if nm.startswith('c2-')),
               sum(R[nm]['hits_old'] for nm in names if nm.startswith('c8-'))))

    # ---- 冻结门禁 37 条：与父包逐项相同（criterion 4）
    sx = suite_cases()
    log('')
    log('=' * 110)
    log('== 冻结门禁 37 条（`_suite_vec` 29 + `_suite_cells` 8）× gate=on / gate=seg：')
    log('   rowOK 覆盖与逐命中条数必须**逐项相同**（= 与父包 v1231-idrow 相同）')
    log('=' * 110)
    for bn in (1, 20):
        Sa = run_all(exes[('on', True)], sx, 'on', bn)
        Sb = run_all(exes[('seg', True)], sx, 'seg', bn)
        diff = []
        for nm, _ in sx:
            ka = (Sa[nm]['nchunk'], Sa[nm]['cov'], Sa[nm]['hits_old'], Sa[nm]['hits_vec'],
                  Sa[nm]['hits_scalar'])
            kb = (Sb[nm]['nchunk'], Sb[nm]['cov'], Sb[nm]['hits_old'], Sb[nm]['hits_vec'],
                  Sb[nm]['hits_scalar'])
            if ka != kb:
                diff.append((nm, ka, kb))
        rok = [nm for nm, _ in sx if Sa[nm]['cov']]
        log('  bn=%-2d：37 条里 rowOK 真跑 %d 条（%s）' % (bn, len(rok), '、'.join(rok)))
        log('         与 gate=seg（= 父包门）逐项不同的用例：%d 条%s'
            % (len(diff), '' if not diff else ' ⇒ ' + '; '.join(
                '%s on=%s seg=%s' % (n, a, b) for n, a, b in diff[:6])))
        vec = [(nm, Sa[nm]['hits_vec']) for nm, _ in sx if Sa[nm]['hits_vec']]
        log('         其中真跑 8 槽向量写的：%d 条 %s'
            % (len(vec), ', '.join('%s=%d槽' % (n, v) for n, v in vec)))

    # ---- c3 / c6 单批回归（判题拓扑 bn=40）：覆盖必须与父包逐项相同 ----
    c36 = [
        mk('c3like-f16-d2-k64', 448, 80, 2, 64, 2.0, half=6, dtype='f16', seed=3601),
        mk('c3like-sparse', 448, 80, 2, 64, 0.126, dtype='f16', seed=3602),
        mk('c6like-d2-k16', 512, 80, 2, 16, 2.0, half=6, seed=3603),
        mk('c6like-sparse', 512, 80, 2, 16, 0.126, seed=3604),
    ]
    log('')
    log('=' * 110)
    log('== c3 / c6 单批回归（bn=40 = 判题拓扑）：两扇门下覆盖/条数必须逐项相同')
    log('=' * 110)
    log('  %-20s %-5s %6s %7s %7s %7s %8s %8s'
        % ('用例', 'gate', 'chunk', '覆盖q', '总q', '覆盖%', 'vec槽', '标量槽'))
    for g in gates:
        Ra = run_all(exes[(g, True)], c36, g, 40)
        for nm, _ in c36:
            d = Ra[nm]
            log('  %-20s %-5s %6d %7d %7d %6.0f%% %8d %8d'
                % (nm, g, d['nchunk'], d['cov'], d['nq'],
                   (100.0 * d['cov'] / d['nq']) if d['nq'] else 0.0,
                   d['hits_vec'], d['hits_scalar']))
    if len(gates) == 2:
        Ra = run_all(exes[('on', True)], c36, 'on', 40)
        Rb = run_all(exes[('seg', True)], c36, 'seg', 40)
        diff = [nm for nm, _ in c36
                if (Ra[nm]['nchunk'], Ra[nm]['cov'], Ra[nm]['hits_old'], Ra[nm]['hits_vec'],
                    Ra[nm]['hits_scalar'], Ra[nm]['nq']) !=
                   (Rb[nm]['nchunk'], Rb[nm]['cov'], Rb[nm]['hits_old'], Rb[nm]['hits_vec'],
                    Rb[nm]['hits_scalar'], Rb[nm]['nq'])]
        log('  ⇒ 与父包门逐项不同：%d 条%s' % (len(diff), '' if not diff else str(diff)))

    with io.open(REPORT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('报告已写 %s（UTF-8 / LF，CR=0）' % os.path.relpath(REPORT, ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
