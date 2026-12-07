# -*- coding: utf-8 -*-
# [v2610-us4-launch] 机制活性探针：证明 `pairMode` 分支**真的被执行**（AGENTS §9 ⑳ / §9 末条）。
#
# 做法：把 v2610 整目录复制成一个**临时**变异包 `ops/radius/v2611-tmp-pairfire`，只把
#   `Sub(p2, raw, qpair[t * 8], ...)` 改成 `Sub(p2, raw, raw, ...)`（⇒ p2 恒 0 ⇒ 所有 d2 = 0 <= r2
#   ⇒ 每个点都算命中）。然后跑既有的 34 用例门禁。
#   判据：**必须出现 FAIL，且 FAIL 落在 DD==2 ∧ kk∈{4,8} 的用例上**。
#     若仍 34/34 PASS ⇒ `pairMode` 一次都没跑（= 机制零覆盖，收益归零）。
# 跑完立刻删掉临时包（本目录不落在 ops/ 下，只有这一瞬）。
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2610-us4-launch')
TMP = os.path.join(ROOT, 'ops', 'radius', 'v2611-tmp-pairfire')
K = os.path.join(TMP, 'op_kernel', 'radius.cpp')

OLD = "Sub(p2, raw, qpair[t * 8], (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});"
NEW = "Sub(p2, raw, raw,           (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});"

if os.path.isdir(TMP):
    shutil.rmtree(TMP)
shutil.copytree(SRC, TMP)
txt = io.open(K, encoding='utf-8', newline='').read()
assert txt.count(OLD) == 1, 'mutant anchor hit %d' % txt.count(OLD)
io.open(K, 'w', encoding='utf-8', newline='\n').write(txt.replace(OLD, NEW))

try:
    p = subprocess.run([sys.executable, '-B', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'),
                        'v2611-tmp-pairfire'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    io.open(os.path.join(ROOT, 'build', 'v2610', 'pairfire.log'), 'w',
            encoding='utf-8', newline='\n').write(out)
    rows = [l for l in out.split('\n') if ('PASS' in l or 'FAIL' in l) and 'closed' in l]
    bad = [l for l in rows if 'FAIL' in l]
    print('用例行 %d 条，FAIL %d 条' % (len(rows), len(bad)))
    for l in bad:
        print('  ' + l.strip())
    print('末 3 行:')
    for l in out.strip().split('\n')[-3:]:
        print('  ' + l.strip())
    print('RESULT: %s' % ('MECHANISM LIVE（变异被抓 ⇒ pairMode 真跑）' if bad
                          else 'MECHANISM DEAD（变异未被抓 ⇒ pairMode 一次没跑）'))
finally:
    shutil.rmtree(TMP, ignore_errors=True)
    print('临时包已删除: %s' % (not os.path.isdir(TMP)))
