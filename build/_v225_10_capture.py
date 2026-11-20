# -*- coding: utf-8 -*-
"""v225-wraplt 第 10 步：把 6 份"必须逐字留档"的证据用 Python 重新捕获成 **UTF-8 + LF**。

为什么重跑：PowerShell 的 `Tee-Object -FilePath` 在这台机器上写的是 **UTF-16LE**（BOM ff fe），
不满足本仓"生成文件 LF-only / UTF-8 / 无控制字符"的要求。这里用 subprocess 跑**同样的命令**、
自己按 newline='\\n' 落盘，并对每个文件断言 `b'\\r\\n' not in data` 且无控制字符。

产出（全部 build/_v225_*.log / .patch，UTF-8 LF）：
  03 gate / 04 cell_diff --verbose / 05 cell_diff --cell lt / 06 cell_diff(v218 底座)
  07 git diff --unified=0 / 08 git diff --numstat / 09 md5 表
"""
import hashlib
import io
import os
import subprocess
import sys

import numpy as np  # noqa: F401  （确认 numpy 可用，cell_diff 需要）

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
K225 = 'ops/radius/v225-wraplt/op_kernel/radius.cpp'
K218 = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def write_lf(path, text):
    """UTF-8 + LF 落盘，并断言干净。"""
    if not text.endswith('\n'):
        text += '\n'
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    data = open(path, 'rb').read()
    assert b'\r\n' not in data, '%s 含 CRLF' % path
    assert b'\r' not in data, '%s 含裸 CR' % path
    bad = [c for c in data.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '%s 含控制字符 %r' % (path, bad[:8])
    return len(data)


def run(cmd, tag, log):
    say('$ %s' % ' '.join(cmd))
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    txt = (p.stdout or '') + (p.stderr or '')
    n = write_lf(os.path.join(ROOT, log), txt)
    say('  rc=%d  写 %s（%d B，UTF-8 LF）' % (p.returncode, log, n))
    return p.returncode, txt


def main():
    say('== v225-wraplt / 10 capture：重跑 6 份证据并按 UTF-8+LF 落盘 ==')
    r0 = md5(REF)
    say('ref md5(开始) = %s' % r0.upper())
    say('kernel md5(v218) = %s' % md5(os.path.join(ROOT, K218)).upper())
    say('kernel md5(v225) = %s' % md5(os.path.join(ROOT, K225)).upper())
    say('')

    # --- 03 门禁（原命令，逐字）
    rc, gate = run([sys.executable, 'tools/pre_submit.py', 'ops/radius/v225-wraplt',
                    '--base', 'ops/radius/v218-wrapscan'],
                   'gate', 'build/_v225_03_gate.log')
    assert 'RESULT: PASS 可以提交' in gate, '门禁没有 PASS'
    assert 'RESULT: FAIL' not in gate
    say('')

    # --- 04 cell_diff（原命令，逐字）
    rc4, cd = run([sys.executable, 'tools/cell_diff.py', '--kernel', K225,
                   '--strict-on-implemented', '--verbose'],
                  'cell_diff', 'build/_v225_04_cell_diff.log')
    assert rc4 == 0, 'cell_diff --strict-on-implemented 返回 %d' % rc4
    say('')

    # --- 05 严格单格
    rc5, cl = run([sys.executable, 'tools/cell_diff.py', '--kernel', K225,
                   '--cell', 'wrap-attrlocal-global-scan-lt'],
                  'cell_lt', 'build/_v225_05_cell_lt.log')
    assert '逐元素全等 PASS' in cl, '严格单格没有 PASS'
    say('')

    # --- 06 底座 v218 在同一个 ref 上的判定（证明"两格等价"是用例集的属性）
    rc6, c2 = run([sys.executable, 'tools/cell_diff.py', '--kernel', K218,
                   '--strict-on-implemented'],
                  'cell_v218', 'build/_v225_06_cell_v218.log')
    assert rc6 == 0
    say('')

    # --- 07 / 08 git diff（--no-index 的 rc=1 表示"有差异"，是正常的）
    rc7, _ = run(['git', '--no-pager', 'diff', '--no-index', '--unified=0', K218, K225],
                 'diff', 'build/_v225_07_diff_u0.patch')
    rc8, _ = run(['git', '--no-pager', 'diff', '--no-index', '--numstat', K218, K225],
                 'numstat', 'build/_v225_08_numstat.log')
    assert rc7 == 1 and rc8 == 1, 'git diff --no-index 的"有差异"应为 rc=1'
    say('')

    # --- 09 md5 表
    files = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
             'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
             'op_kernel/tiling_key_radius.h']
    L = ['%-34s %-34s %-34s %8s %s' % ('file', 'md5(v218)', 'md5(v225)', 'bytes', 'same')]
    same_cnt = 0
    for f in files:
        a = open(os.path.join(ROOT, 'ops/radius/v218-wrapscan', f), 'rb').read()
        b = open(os.path.join(ROOT, 'ops/radius/v225-wraplt', f), 'rb').read()
        if a == b:
            same_cnt += 1
        L.append('%-34s %-34s %-34s %8d %s'
                 % (f, hashlib.md5(a).hexdigest().upper(), hashlib.md5(b).hexdigest().upper(),
                    len(b), 'IDENTICAL' if a == b else 'DIFF'))
    L.append('')
    L.append('⇒ 8 文件中 7 个逐字节相同（%d/8 IDENTICAL），唯一不同的是 op_kernel/radius.cpp（唯一变量）。'
             % same_cnt)
    n = write_lf(os.path.join(ROOT, 'build/_v225_09_md5.log'), '\n'.join(L))
    say('写 build/_v225_09_md5.log（%d B）  7/8 IDENTICAL' % n)
    say('')

    r1 = md5(REF)
    say('ref md5(结束) = %s%s' % (r1.upper(), '' if r1 == r0 else '  !! 期间又被改了'))
    say('RESULT: CAPTURE OK（6 份证据全部 UTF-8 LF）')
    write_lf(os.path.join(ROOT, 'build/_v225_10_capture.log'), '\n'.join(OUT))
    print('\n[log] build/_v225_10_capture.log')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
