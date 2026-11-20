# -*- coding: utf-8 -*-
"""V2 的第二把尺子：题面字面参考（numpy），r*r 用 double 算。

为什么不用 tools/contract_oracle.py::oracle：
    它的 `r2_of()` 也是 `np.float32(r*r)`（contract_oracle.py:288-291），遇到本题正是要考的
    r=1e-30 会同样下溢成 0 ⇒ 它**没法当"字面参考"**（题面写的是 d2 <= r*r，实数语义）。
    tools/radius_ref.py:369/475 同病。所以这里独立写一份：d2 按 kernel 的 fp32 逐步算，
    比较用 double 的 r*r（= 题面那个不等式在实数里的真值），窗/剔除/截断照题面 L489-L527。

同时用 build/genaudit/audit.py::load_case 读同一批 .txt（证明与既有用例集格式互通），
并把三个来源（numpy 字面参考 / ref_run / 两个包的 kernel+host 产物）并排写进
build/check_rzero/V2_cases/RESULTS.md。

只写 build/check_rzero/ 下的文件。
"""
import importlib.util
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CASES = os.path.join(HERE, 'V2_cases')
sys.path.insert(0, os.path.join(ROOT, 'tools'))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


audit = load_module('genaudit', os.path.join(ROOT, 'build', 'genaudit', 'audit.py'))
import v2_harness as H                                          # noqa: E402


def literal(c):
    """题面字面：i 升序、j 升序（闭合批窗 [px[b],px[b+1])）、d2<=r*r、ign 时剔全局 j==i、first-K、余 (-1,-1)。"""
    M, K, D = int(c['py'][-1]), c['K'], c['D']
    out = np.full((2, M * K), -1, dtype=np.int64)
    if K <= 0 or M <= 0 or c['r'] <= 0.0:          # 题面：r == 0（及 r < 0）⇒ 该查询整段 (-1,-1)
        return out.reshape(-1)
    x = np.array(c['x'], dtype=np.float32).reshape(-1, D)
    y = np.array(c['y'], dtype=np.float32).reshape(-1, D)
    r2d = float(c['r']) * float(c['r'])            # ← 关键：double
    px, py = c['px'], c['py']
    for i in range(M):
        b = -1
        for q in range(len(py) - 1):
            if py[q] <= i < py[q + 1]:
                b = q
        if b < 0 or b + 1 >= len(px):
            continue
        cnt = 0
        for j in range(int(px[b]), int(px[b + 1])):
            d = x[j] - y[i]
            d2 = np.float32(np.float32(d[0] * d[0]) + np.float32(d[1] * d[1]))
            if D == 3:
                d2 = np.float32(d2 + np.float32(d[2] * d[2]))
            if not (float(d2) <= r2d):
                continue
            if c['ign'] and j == i:
                continue
            out[0][i * K + cnt] = i
            out[1][i * K + cnt] = j
            cnt += 1
            if cnt == K:
                break
    return out.reshape(-1)


def main():
    hs = load_module('hs', os.path.join(ROOT, 'tools', 'radius_hostsim.py'))
    exes = {}
    for tag, pkg in (('v216-rzero', H.P216), ('v115-suffixlocal', H.P115)):
        exes[tag], _, _, _, _ = H.build_exe(hs, pkg, tag)
    rows = []
    bad = 0
    for fn in sorted(f for f in os.listdir(CASES) if f.endswith('.txt')):
        path = os.path.join(CASES, fn)
        c = audit.load_case(path, fn)
        want_np = literal(c)
        got = {}
        for tag, exe in exes.items():
            d = H.run_case(exe, path)
            got[tag] = d
        rows.append((fn, c, want_np, got))
        for tag in ('v216-rzero', 'v115-suffixlocal'):
            g = got[tag]
            ok = (g['want'] == want_np.tolist()) and (g['got1'] == g['want']) \
                and (g['got3'] == g['want']) and g['rc'] == 0
            # v115 允许（且预期）在 r 极小且含重合点时有差 —— 那是被修的 bug 本身
            dis = g['got1'] != want_np.tolist()
            print('%-26s %-16s rc=%d host_r2=%-10s got1==numpy_literal=%s' %
                  (fn, tag, g['rc'], g['hostr2'], g['got1'] == want_np.tolist()))
            if tag == 'v216-rzero' and not ok:
                bad += 1
    lines = ['# V2 用例与结果（r 极小 / r=0 / r=1e-3）', '',
             '被测 = 真 kernel CORE 原文 + 包内 `op_host/radius.cpp` 的 r2 那几行原文；',
             '参考1 = numpy 字面参考（本文 v2_ref.py，r*r 用 double）；',
             '参考2 = radius_hostsim 的 `ref_run`（入口判据 `c.r > 0`）。',
             '两个核数 bn=1 与 bn=3 都跑。', '',
             '| 用例 | r | r2(fp32 老算法) | r2(v216 host) | numpy 字面 | v115 产物 | v216 产物 | 结论 |',
             '|---|---|---|---|---|---|---|---|']
    for fn, c, want_np, got in rows:
        w = want_np.tolist()
        a = got['v115-suffixlocal']
        b = got['v216-rzero']
        ok216 = (b['got1'] == w and b['got3'] == w)
        ok115 = (a['got1'] == w and a['got3'] == w)
        verdict = ('v216 与字面一致 ✓' if ok216 else 'v216 不一致 ✗') + \
                  ('；v115 也一致（无差）' if ok115 else '；v115 不一致（= 被修的 bug）')
        lines.append('| `%s` | %s | `%s` | `%s` | `%s` | `%s` | `%s` | %s |' % (
            fn, c['r'], a['r2'], b['hostr2'],
            ' '.join(str(v) for v in w),
            ' '.join(str(v) for v in a['got1']),
            ' '.join(str(v) for v in b['got1']), verdict))
    lines += ['', '说明：`r2(fp32 老算法)` = `(float)(r*r)`，r=1e-30/1e-38 时下溢成 `0x0p+0`；',
              '`r2(v216 host)` = `0x1p-149` = FLT_TRUE_MIN = 1.401298464e-45f。',
              'bn=1 与 bn=3 的 GOT 完全一致（见 `V2_runlog.txt` 的 GOT1/GOT3 两行）。']
    with open(os.path.join(CASES, 'RESULTS.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('v216 与 numpy 字面不一致的用例数 = %d' % bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
