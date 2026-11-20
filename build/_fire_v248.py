# -*- coding: utf-8 -*-
"""把 v248 NOTES §5 换成 PASS 版门禁输出，然后发第 26 炮（单槽探针）。"""
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v248-probe0'
blocks = ['  OK   [S1] pack_gate PASS（--strict-warn）',
          '  OK   [S2] 8 文件齐备，合计 25004 B',
          '  OK   [S3] 相对 v218-wrapscan 变化 2 个文件: NOTES.md, op_kernel/radius.cpp',
          '  OK   [S6] 判定: cell=wrap-attrlocal-global-scan -> 逐元素全等 PASS',
          '  OK   [S4] 本地字面参考分歧 64/519 项，但不阻断；语义证据以 S6 为准',
          'RESULT: PASS 可以提交',
          '',
          '⚠️ 注意：`S6` 是**静态**判定（按 tiling_key 语义格比对），它**看不见** `kcap = 1` 这个探针改动。',
          '所以本包的门禁 PASS 只说明"语义格没跑偏"，**不说明探针逻辑对**。探针逻辑的证据是：',
          '① `kernel` 相对 `v218` 只有 5 处 `cnt == k → cnt == kcap` + 2 处循环条件 + 1 处调用点；',
          '② 末尾补 `(-1,-1)` 的循环仍用 `k`（`radius.cpp:192`）⇒ 每个槽都被写到。']
p = PKG / 'NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
i = t.find('## §5'); j = t.find('## §6')
assert i > 0 and j > i
t = t[:i] + '## §5 门禁\n\n```\n' + '\n'.join(blocks) + '\n```\n\n' + t[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = Path(p).read_bytes()
assert b.count(b'\r\n') == 0
print('§5 已换成 PASS 版，NOTES %d B crlf=0' % len(b))

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(PKG), '--wait', '900']
r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout[-4000:])
print('[rc=%d]' % r.returncode)
if r.returncode != 0:
    print('[stderr]', (r.stderr or '')[-2000:])
