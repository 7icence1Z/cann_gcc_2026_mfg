# -*- coding: utf-8 -*-
"""定位 v2126 的 A!=B：把 _csr_B.exe 的 TU 文本分别回退 L5a / L5b，各跑两遍判确定性与 A==B。

只读 build/v2126_verify_out/_tu_csr_B.cpp，只写 build/v2126_bisect/。
判定用例：c5-d3-f32（fp32 ⇒ L1 无关；c5 走 qsArm ⇒ L1b 无关 ⇒ 只可能是 L5）。
"""
import io
import os
import re
import hashlib
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
IN = os.path.join(ROOT, 'build', 'v2126_verify_out')
OUT = os.path.join(ROOT, 'build', 'v2126_bisect')
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

TU = io.open(os.path.join(IN, '_tu_csr_B.cpp'), encoding='utf-8').read()
ARGS = ['61440', '5120', '3', '64', '0.100000', '0', '0', '0', '0']


def revert_l5a(t):
    """把 #1b 加回去（bad 之前再插一道 syncAll）。"""
    pat = '    if (bad) { return false; }'
    assert t.count(pat) == 1, t.count(pat)
    return t.replace(pat, '    syncAll();                                   // #1b (bisect revert)\n' + pat)


def revert_l5b(t):
    """把我那块（读 cnt 在 #4 之前）整段换回父包顺序。"""
    i = t.index('    // ===== [v2126 · L5] 把 `#4/#5` 合成一道')
    j = t.index('    // ================= 阶段 6：写 out0 行 =================', i)
    old = ('    syncAll();                                   // #4\n'
           '\n'
           '    // ================= 阶段 6：读 cnt -> sync#5 -> 写 out0 行 =================\n'
           '    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);\n'
           '    PipeBarrier<PIPE_ALL>();\n'
           '    syncAll();                                   // #5 (bisect revert)\n')
    head = t.rindex('    PipeBarrier<PIPE_ALL>();', 0, i)
    return t[:head] + old + t[j + len('    // ================= 阶段 6：写 out0 行 =================\n'):]


VARIANTS = [
    ('V1_noL5a', revert_l5a),
    ('V2_noL5b', revert_l5b),
]

for tag, fn in VARIANTS:
    t = fn(TU)
    tu = os.path.join(OUT, '_tu_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write(t)
    exe = os.path.join(OUT, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(tag, 'COMPILE FAIL'); print((p.stdout or '')[-1500:]); print((p.stderr or '')[-1500:])
        continue
    hs = []
    for rep in (1, 2):
        bo = os.path.join(OUT, '%s_rep%d_B.bin' % (tag, rep))
        r = subprocess.run([exe, bo] + ARGS, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        hs.append(hashlib.md5(open(bo, 'rb').read()).hexdigest() if os.path.exists(bo) else 'NOSUCH')
        csr = [l for l in (r.stdout or '').splitlines() if l.startswith('CSR')]
        print(tag, 'rep%d' % rep, hs[-1], csr[0] if csr else '(no CSR line)')
    print(tag, '=> deterministic:', hs[0] == hs[1], ' same_as_parent:',
          hs[0] == '2d6b38d761eecd385766f2befc892fa9')
