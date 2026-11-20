# -*- coding: utf-8 -*-
"""v205 / v206 在 contract_oracle 上变红的那 8 条用例，逐元素归因。

红名单（两包相同，因为都只在 `bx>1` 且 `b>0` 时起作用）：
  #11 c4_yempty  #12 c4_yempty_ign  #15 c5_last_batch_right  #16 c5_bx2_by4
  #17 c5_bx4_by2 #18 c6_ign_same    #20 c6_ign_same_d3_fp16   #36 ex_ign_localdiff

做法：直接复用 tools/contract_oracle.py 的 `build_cases()` / `oracle()` / `gen_harness()` /
`build_and_run()` / `parse_out()`（不重写参考器），把 kernel 的真实输出取回来，再构造一个
"题面语义 + 只把输出坐标系换成批内局部号"的模型，逐元素比对：

  v205: row1 = j - px[b]（row0 仍 = i）
  v206: row1 = j - px[b]，row0 = i - py[b]

期望：两包各自与自己的"坐标平移模型" **0 元素不同**，与题面模型相差的正是"平移量非 0 的命中槽"。
这样红的原因就被钉死成"坐标系"一件事，而不是别的什么。
"""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(ROOT, 'build', 'shapemeter', '_red_v205_work')


def load_co():
    spec = importlib.util.spec_from_file_location(
        'contract_oracle_mod', os.path.join(ROOT, 'tools', 'contract_oracle.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


co = load_co()
RED = ['c4_yempty', 'c4_yempty_ign', 'c5_last_batch_right', 'c5_bx2_by4',
       'c5_bx4_by2', 'c6_ign_same', 'c6_ign_same_d3_fp16', 'ex_ign_localdiff']
ALL = {c['name']: c for c in co.build_cases()}
SUB = [ALL[n] for n in RED]


def shifted_model(c, got_stmt, row0_local):
    """题面语义的输出，只把坐标系换成批内局部号。"""
    M, K = int(c['py'][-1]), int(c['K'])
    px, py = c['px'], c['py']
    bx = len(px) - 1
    seg = bx > 1
    out = np.array(got_stmt, dtype=np.int64).copy()
    for s in range(M * K):
        i = int(out[s])
        if i < 0:
            continue
        b = co.batch_of(py, i)
        if b < 0:
            continue
        yb = py[b] if seg else 0
        xb = px[b] if (seg and b < bx) else 0
        if row0_local:
            out[s] = i - yb
        out[M * K + s] = int(out[M * K + s]) - xb
    return out


def run(kernel):
    d = os.path.join(WORK, os.path.basename(os.path.dirname(kernel)))
    os.makedirs(d, exist_ok=True)
    path = co.gen_harness(SUB, kernel, d)
    txt = co.build_and_run(path, d)
    return co.parse_out(txt)


def main():
    got = {}
    for pkg in ('v205-row1local', 'v206-localboth'):
        k = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
        got[pkg] = run(k)
        print('跑完 %s（%d 条用例）' % (pkg, len(got[pkg])))

    total_bad = 0
    for pkg, row0_local in (('v205-row1local', False), ('v206-localboth', True)):
        print('=' * 84)
        print('包: %s   （row0 局部 = %s）' % (pkg, row0_local))
        print('  %-4s %-22s %-9s %-16s %-8s %-8s %s' % (
            'id', 'name', 'M/K/bx/by', 'px / py', '差题面', '差平移模型', '平移非 0 的查询'))
        for pos, c in enumerate(SUB):
            keys = sorted(k for k in got[pkg] if k[0] == pos)
            rec = got[pkg][keys[0]]                        # 取最小 bn 那一份
            real = np.array(rec['out'], dtype=np.int64)
            stmt = np.array(co.oracle(c, 'batch', 'global'), dtype=np.int64)
            pred = shifted_model(c, stmt, row0_local)
            d_stmt = int(np.count_nonzero(real != stmt))
            d_pred = int(np.count_nonzero(real != pred))
            M, K = int(c['py'][-1]), int(c['K'])
            px, py = list(map(int, c['px'])), list(map(int, c['py']))
            nz = sorted({int(stmt[s]) for s in range(M * K)
                         if stmt[s] >= 0
                         and (py[co.batch_of(py, int(stmt[s]))] or px[co.batch_of(py, int(stmt[s]))])})
            print('  %-22s %-9s %-30s %-8d %-8d %s' % (
                c['name'], '%d/%d/%d/%d' % (M, K, len(px) - 1, len(py) - 1),
                '%s / %s' % (px, py), d_stmt, d_pred, nz))
            total_bad += d_pred

    print('=' * 84)
    print('两包与各自"纯坐标平移模型"的差异元素合计 = %d（必须 0）' % total_bad)
    print('RESULT: %s' % ('PASS 变红全部可归因到"输出坐标系"这一件事' if total_bad == 0
                          else 'FAIL 还有别的差异'))
    sys.exit(0 if total_bad == 0 else 1)


if __name__ == '__main__':
    main()
