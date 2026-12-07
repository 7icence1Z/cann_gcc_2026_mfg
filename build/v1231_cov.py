# -*- coding: utf-8 -*-
"""`v1231-idrow` 的 **rowOK 覆盖率报告**（新建脚本，不是常设门禁）。

规格 §7 要求：报告 8 个 `_suite_cells` 用例 + 29 个 `_suite_vec` 用例里 **`rowOK` 为真的条数**，
并对每条被排除的打印**是哪一条门**拦的（`burst` / `seg` / `ignSame` / `segGate` / `k` / `ntab`）。
本脚本另外回答两个规格没要求、但决定这条改造值不值钱的问题：

  ① `rowOK` 为真之后，运行期那道 `nhx >= 8` 门让多少个查询真的走进了 m4 向量写（而不是退回标量支）？
  ② 本地 `burst` 门里有很大一部分是**仿真器专属**的：`bs` 的最后一条是
     `(reinterpret_cast<uint64_t>(a.o0) & 31u) == 0`，而本地驱动的 `o0` 来自 `std::vector<int64_t>`
     （glibc 只保证 16 B 对齐 ⇒ `& 31` 随机为 0/16）；判题机的 `out` 是 `aclrtMalloc` 出来的，恒 512 B 对齐。
     ⇒ 本脚本跑**两趟**：A 趟原样驱动（门禁同款），B 趟把驱动的 `o0` 强推到 32 B 对齐（判题机代用），
     两趟的差就是「本地对齐假象」压掉了多少条。

## 为什么不能"从用例参数静态推"
`bs` 是**运行期**的 UB 容量/所有权闸（`wOK` / `nslot <= WSLOT` / 区间包含 / 32 B 对齐四项），
它依赖 `NB`（按形状派发）、`QM`、`qbase`、每核分到的查询区间……靠 Python 复算一份必然与内核漂移。
⇒ 本脚本**直接问内核**：把内核源码在内存里打两处 `fprintf(stderr, "[V1231COV] …")` 探针
（只落在 `build/cb01/rowvec/_attempt/cov/` 的临时 TU 里，**ops/ 里的包一个字节不动**），
再用与门禁**完全相同**的 shim + driver（`build/research/2dtile/{shim2dt.h,drv.cpp}`）编可执行，逐用例跑。

## 两处探针
  ① `rowOK` 定义之后 ⇒ 每个 chunk 一行：`bs/burst/seg/ign/segGate/k/ntab/nb/nq/wok/aln/nslot`
  ② `nhx` 算出来之后 ⇒ 每个进入 `rowOK` 分支的查询一行：`nhx`
     ⇒ 由它统计「m4 向量写（nhx>=8）/ 标量退回（0<nhx<8）/ 零命中（nhx==0）」三个计数。
     **没有这一项，`A==B` 全绿也可能只是"门永远关着"**（AGENTS §8.5 的坑）。

## 用法
    python -B build\\v1231_cov.py [包名，默认 v1231-idrow]
退出码 0 = 报告生成成功（这是覆盖度报告，不判 PASS/FAIL）。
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
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1231-idrow'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, 'cb01', 'rowvec', '_attempt', 'cov')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PFX = '[V1231COV]'
WSLOT = 4096


def caselist(path):
    """从冻结的门禁脚本里把 `CASES = [...]` 抽出来（AST 字面量，不执行那个脚本）。

    为什么不用 import：`_suite_vec.py` / `_suite_cells.py` 末尾都是 `sys.exit(main())`
    ⇒ 一 import 就会跑整套门禁。用 `ast` 只读常量表，既不执行也不改它们。
    """
    with io.open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read(), filename=path)
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id == 'CASES':
                return ast.literal_eval(node.value)
    raise SystemExit('在 %s 里找不到 CASES = [...]' % path)


# ---------------------------------------------------------------- 探针注入
A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
A_NHX = '                            const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'

P_ROWOK = (A_ROWOK + '\n'
           '            { std::fprintf(stderr, "' + PFX + ' chunk bs=%d burst=%d seg=%d ign=%d'
           ' segGate=%d k=%ld ntab=%u nb=%ld nq=%ld wok=%d aln=%d nslot=%ld\\n", (int)bs,'
           ' (int)sk.burst, (int)a.seg, (int)a.ignSame, (int)segGate, (long)a.k, (unsigned)ntab,'
           ' (long)NB, (long)nq, (int)wOK,'
           ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long)nslot); }')
P_NHX = (A_NHX + '\n'
         '                            { std::fprintf(stderr, "' + PFX + ' q nhx=%ld\\n", (long)nhx); }')

# B 趟：把驱动的 `o0` 强推到 32 B 对齐（判题机 `aclrtMalloc` 代用）。只改临时副本。
DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')


def instrument(core):
    for name, anchor, repl in (('rowOK', A_ROWOK, P_ROWOK), ('nhx', A_NHX, P_NHX)):
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）：内核结构与预期不符，拒绝出报告。'
                             % (name, n))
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
        '// 自动生成，勿手改（build/v1231_cov.py）  %s  探针版（只用于覆盖度报告）%s'
        % (PKG, '  [B 趟：o0 强推 32 B 对齐]' if align else ''),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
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


# ---------------------------------------------------------------- 门判据（与内核里的书写顺序一致）
def blocker(ch):
    """按内核里 `rowOK` 的书写顺序给出**第一条**为假的项；`burst` 再拆到子项。"""
    if not ch['wok']:
        return 'burst/wOK'          # UB 静态闸：攒批缓冲放不进 188 KB
    if ch['nslot'] > WSLOT:
        return 'burst/nslot'        # 本 chunk 槽数超过 WSLOT=4096
    if ch['aln'] != 0:
        return 'burst/aln'          # **本地仿真器专属**：GM 基址非 32 B 对齐
    if not (ch['bs'] and ch['burst']):
        return 'burst/own'          # 本核未完整拥有这段槽（区间包含 / 32 B 偏移）
    if ch['seg']:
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
    chunks, nhx = [], []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        d = {}
        for it in ln[len(PFX):].strip().split():
            if '=' not in it:      # 首词是 "chunk" / "q"
                continue
            k, v = it.split('=', 1)
            d[k] = int(v)
        if 'nhx' in d:
            nhx.append(d['nhx'])
        else:
            chunks.append(d)
    return chunks, nhx


def run_all(exe, tag):
    """跑 29 + 8 用例，返回 {用例名: dict(rok, blk, nchunk, nq, nvec, nfb, nzero)}。"""
    res = {}
    for suite in ('_suite_vec.py', '_suite_cells.py'):
        for (name, n, m, d, k, r, dt, ign, same, half) in caselist(os.path.join(HERE, suite)):
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            out = os.path.join(OUTD, '%s.%s.%s.txt' % (PKG, tag, name))
            raw, err = ab.run(exe, c, out, 1)
            chunks, nhx = parse(err)
            d0 = dict(rok=0, blk='未进 RadiusGridScan', nchunk=len(chunks), nq=len(nhx),
                      nvec=sum(1 for x in nhx if x >= 8),
                      nfb=sum(1 for x in nhx if 0 < x < 8),
                      nzero=sum(1 for x in nhx if x <= 0))
            if chunks:
                rok = sum(1 for ch in chunks if blocker(ch) == '')
                d0['rok'] = rok
                d0['blk'] = blocker(chunks[0]) if rok == 0 else ('-' if rok == len(chunks)
                                                                else '部分 chunk')
            res[name] = d0
    return res


def main():
    print('== rowOK 覆盖率报告：%s ==' % PKG)
    print('   内核 %s' % os.path.relpath(KERNEL, ROOT))
    exe_a = compose(False)
    exe_b = compose(True)
    print('   探针版编译 OK（A 趟原样驱动 / B 趟 o0 强推 32 B 对齐）')

    A = run_all(exe_a, 'raw')
    B = run_all(exe_b, 'aln')
    for suite, tag in (('_suite_vec.py', '29 用例'), ('_suite_cells.py', '8 用例')):
        names = [c[0] for c in caselist(os.path.join(HERE, suite))]
        print('')
        print('== %s：%d 个用例（A 趟 = 门禁同款驱动）==' % (os.path.basename(suite), len(names)))
        print('  %-22s %-6s %-12s %5s %5s   %s'
              % ('用例', 'rowOK', '第一条拦它的门', 'chunk', '查询',
                 'vec(nhx>=8) / 退回(0<nhx<8) / 零命中'))
        for nm in names:
            d = A[nm]
            print('  %-22s %-6s %-12s %5d %5d   %d / %d / %d'
                  % (nm, bool(d['rok']), d['blk'], d['nchunk'], d['nq'],
                     d['nvec'], d['nfb'], d['nzero']))
        ra = sum(1 for nm in names if A[nm]['rok'])
        va = sum(1 for nm in names if A[nm]['nvec'])
        rb = sum(1 for nm in names if B[nm]['rok'])
        vb = sum(1 for nm in names if B[nm]['nvec'])
        print('  ⇒ A 趟：rowOK 真 %d / %d，真跑 m4 向量写 %d / %d'
              % (ra, len(names), va, len(names)))
        print('  ⇒ B 趟（判题机对齐）：rowOK 真 %d / %d，真跑 m4 向量写 %d / %d'
              % (rb, len(names), vb, len(names)))
        diff = [nm for nm in names if A[nm]['rok'] != B[nm]['rok']]
        if diff:
            print('  ⇒ 两趟有差的用例（本地对齐假象）：' + '、'.join(diff))
    print('')
    for nm, d in sorted(B.items()):
        if A[nm]['rok'] != d['rok']:
            print('   [B 趟翻真的用例] %-22s chunk=%d 查询=%d vec=%d 退回=%d 零命中=%d'
                  % (nm, d['nchunk'], d['nq'], d['nvec'], d['nfb'], d['nzero']))
    print('')
    print('说明：`rowOK` 是**写端向量化门**，不是正确性门；它为假的用例仍由 v940 原路处理，')
    print('      A==B 的逐字节对拍结论不受影响。`burst/aln` 是本地仿真器专属（判题机 o0 恒 512 B 对齐），')
    print('      「退回」= rowOK 已真、但该查询命中数 < 8 ⇒ 走规格 §6 强制的运行期门，不写 m4。')
    return 0


sys.exit(main())
