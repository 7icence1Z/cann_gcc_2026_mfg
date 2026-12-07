# -*- coding: utf-8 -*-
"""build/cb01/perhit/cov.py —— 本地 29 条标准用例**真的**走不走「逐命中循环」？

问题（本期交付要求的第 8 节）：`_suite_vec.py` 的 29 条用例是本地唯一的语义门禁，
但门禁只证明"输出对不对"，从不告诉我们"新代码跑没跑"。本脚本把 `poolcount/pc.py` 的
12 个探针（`nit`/`nh`/`ex`/`grp`）套到**判题同款拓扑 `bn=1`**（门禁就是这么跑的）上，
对 29 条用例逐条给出：
  * `nit/查询`  —— `RadiusCellExact` L1603 命中循环的真实迭代数（= `ids.GetValue` 调用次数）；
  * `Exact 调用/查询` —— 是否真的进了 cells 臂的精确复核；
  * 暴力 `h`（同一 fp32 谓词）—— 与内核读数对拍（Σnh/m 必须 == h）。

真源说明（**两个数都不外推**）：
  * 用例表从 `build/_suite_vec.py` 的 `CASES` 字面量里 `ast` 抠出来（只读，不改它）；
  * 用例构造走 `build/research/2dtile/ab2dt.py: case_of(...)`，与门禁**逐参相同**。

用法： python -B build\\cb01\\perhit\\cov.py [--bn N]
"""
import ast
import io
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'cb01', 'poolcount'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import pc  # noqa: E402

pc.OUTD = os.path.join(HERE, '_ph')
os.makedirs(pc.OUTD, exist_ok=True)


def suite_cases():
    src = io.open(os.path.join(ROOT, 'build', '_suite_vec.py'), encoding='utf-8').read()
    i = src.index('CASES = [')
    j = src.index('\n]', i) + 2
    return ast.literal_eval(src[i + 8:j].strip())


def main():
    bn = 1
    if '--bn' in sys.argv:
        bn = int(sys.argv[sys.argv.index('--bn') + 1])
    cases = suite_cases()
    print('== 本地标准用例对「逐命中循环」的覆盖率（探针版，内核 %s，未改一字节；bn=%d）=='
          % (os.path.relpath(pc.KERNEL, pc.ROOT), bn))
    exe = pc.compose('perhit-cov')
    print('   编译 OK；用例数 %d\n' % len(cases))
    print('  %-22s %7s %6s %5s %4s %5s %10s %10s %8s %8s'
          % ('用例', 'n', 'm', 'D', 'k', 'h均值', 'Exact调/查询', 'nit/查询', 'Σnh', 'Σnit'))
    hit, anyex, tot_nit, tot_nh = 0, 0, 0, 0
    rows = []
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = pc.ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                               same=same, half=half)
        out = os.path.join(pc.OUTD, 'cov.%s.txt' % name)
        raw, err = pc.ab.run(exe, c, out, bn)
        if raw is None:
            print('  %-22s 运行失败 %s' % (name, str(err)[:120]))
            continue
        ev = pc.parse(err or '')
        nit, nh, ex = ev.get('nit', []), ev.get('nh', []), ev.get('ex', [])
        with io.open(os.path.join(pc.OUTD, 'cov.%s.err.txt' % name), 'w',
                     encoding='utf-8', newline='\n') as f:
            f.write(err or '')
        snit = sum(x['nit'] for x in nit)
        snh = sum(x['nh'] for x in nh)
        h = pc.hits_per_query(c)
        ne = len(ex)
        tot_nit += snit
        tot_nh += snh
        if snit > 0:
            hit += 1
        if ne > 0:
            anyex += 1
        rows.append((name, n, m, float(h.mean()), ne / float(m), snit / float(m), snh, snit))
        print('  %-22s %7d %6d %5d %4d %5.1f %10.4f %10.3f %8d %8d%s'
              % (name, n, m, d, k, float(h.mean()), ne / float(m), snit / float(m),
                 snh, snit, '  ← 命中循环真跑' if snit > 0 else ''))
    print('\n  ── 汇总 ──')
    print('  进 cells 臂精确复核的用例：%d / %d' % (anyex, len(cases)))
    print('  **命中循环真跑（Σnit>0）的用例：%d / %d**' % (hit, len(cases)))
    print('  Σnit（全部用例合计迭代）= %d；Σnh = %d' % (tot_nit, tot_nh))
    return 0


if __name__ == '__main__':
    sys.exit(main())
