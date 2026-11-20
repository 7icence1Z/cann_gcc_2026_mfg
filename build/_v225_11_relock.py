# -*- coding: utf-8 -*-
"""v225-wraplt 第 11 步：**在共享门禁锁内**重跑全部 4 次工具调用，并以重跑为准。

背景（lead 2026-11-18 通知）：pre_submit.py / cell_diff.py 会自己写固定路径
`build/radius_io.exe` 与 `build/cell_diff/case%02d.txt`（共享缓存、无内容签名），
我这边有 3 个建包 agent 并发 ⇒ 不拿锁可能读到别人的 exe/用例，给出**假 PASS / 假 0 差**。
我第 10 步的 4 次调用没有拿锁 ⇒ 本脚本在锁内全部重跑，**旧读数作废，以本脚本为准**。

锁内顺序跑：
  1) pre_submit.py            -> build/_v225_03_gate.log
  2) cell_diff --verbose      -> build/_v225_04_cell_diff.log
  3) cell_diff --cell …-lt    -> build/_v225_05_cell_lt.log
  4) cell_diff (底座 v218)    -> build/_v225_06_cell_v218.log
每个文件落 UTF-8 + LF，并断言无 CRLF、无控制字符。
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v225_lock import gate_lock, holder  # noqa: E402

REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
K225 = 'ops/radius/v225-wraplt/op_kernel/radius.cpp'
K218 = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
SHARED_EXE = os.path.join(ROOT, 'build', 'radius_io.exe')
OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest().upper()


def write_lf(path, text):
    if not text.endswith('\n'):
        text += '\n'
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    d = open(path, 'rb').read()
    assert b'\r\n' not in d and b'\r' not in d, '%s 含 CR' % path
    bad = [c for c in d.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '%s 含控制字符 %r' % (path, bad[:8])
    return len(d)


def run(cmd, log):
    say('$ %s' % ' '.join(cmd))
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    txt = (p.stdout or '') + (p.stderr or '')
    n = write_lf(os.path.join(ROOT, log), txt)
    say('  rc=%d  写 %s（%d B）' % (p.returncode, log, n))
    return p.returncode, txt


def main():
    say('== v225-wraplt / 11 relock：在 build/.gate.lock 内重跑 4 次工具调用 ==')
    say('锁 = build/.gate.lock    当前持有者 = %s' % (holder() or '无'))
    say('ref md5 = %s' % md5(REF))
    say('kernel md5(v218) = %s    kernel md5(v225) = %s'
        % (md5(os.path.join(ROOT, K218)), md5(os.path.join(ROOT, K225))))
    exe_before = md5(SHARED_EXE) if os.path.exists(SHARED_EXE) else '（不存在）'
    say('共享 build/radius_io.exe md5(进锁前) = %s' % exe_before)
    say('')

    with gate_lock():
        say('[lock] 已拿到锁（%s），开始跑；期间其它 agent 的 pre_submit/cell_diff 会阻塞' % holder())
        say('')

        rc1, gate = run([sys.executable, 'tools/pre_submit.py', 'ops/radius/v225-wraplt',
                         '--base', 'ops/radius/v218-wrapscan'], 'build/_v225_03_gate.log')
        assert 'RESULT: PASS 可以提交' in gate, '门禁没有 PASS'
        assert 'RESULT: FAIL' not in gate
        say('')

        rc2, cd = run([sys.executable, 'tools/cell_diff.py', '--kernel', K225,
                       '--strict-on-implemented', '--verbose'],
                      'build/_v225_04_cell_diff.log')
        assert rc2 == 0, 'cell_diff --strict-on-implemented 返回 %d' % rc2
        n_case = cd.count('mism=0')
        say('  12 条用例行里 mism=0 的条数 = %d' % n_case)
        assert n_case >= 12, 'mism=0 的用例不足 12 条（实际 %d）' % n_case
        say('')

        rc3, cl = run([sys.executable, 'tools/cell_diff.py', '--kernel', K225,
                       '--cell', 'wrap-attrlocal-global-scan-lt'],
                      'build/_v225_05_cell_lt.log')
        assert '逐元素全等 PASS' in cl, '严格单格没有 PASS'
        say('')

        rc4, c2 = run([sys.executable, 'tools/cell_diff.py', '--kernel', K218,
                       '--strict-on-implemented'],
                      'build/_v225_06_cell_v218.log')
        assert rc4 == 0

        exe_during = md5(SHARED_EXE) if os.path.exists(SHARED_EXE) else '（不存在）'
        say('')
        say('[lock] 释放前 共享 exe md5 = %s' % exe_during)

    say('[lock] 已释放（build/.gate.lock 删除）')
    say('')

    # 读数自洽性：三次 cell_diff 的"前 6 名"必须一致（同一 ref、同一 kernel 集）
    def top6(txt):
        out = []
        for ln in txt.splitlines():
            s = ln.strip()
            if s.startswith('wrap-') or s.startswith('suffix-'):
                parts = s.split()
                if len(parts) == 2 and parts[1].isdigit():
                    out.append((parts[0], int(parts[1])))
        return out[:6]

    t4 = top6(cd)
    say('cell_diff 前 6 名（锁内重跑）：')
    for i, (name, mis) in enumerate(t4, 1):
        say('  %d. %-34s %d' % (i, name, mis))
    assert t4[0][1] == 0 and t4[1][1] == 0, '前两名不是双 0'
    assert t4[2][1] > 0, '第 3 名不该是 0（否则不止两格等价）'
    say('')

    say('两份纵向一致性：')
    say('  v225 verbose 末行: %s' % [l for l in cd.splitlines() if l.startswith('实现语义')][-1])
    say('  v218 判定末行   : %s' % [l for l in c2.splitlines() if l.startswith('实现语义')][-1])
    say('  --cell lt 判定  : %s' % [l for l in cl.splitlines() if '判定:' in l][-1].strip())
    say('')

    say('RESULT: RELOCK OK（4 次工具调用全部在锁内完成，证据已覆盖第 10 步无锁读数）')
    write_lf(os.path.join(ROOT, 'build/_v225_11_relock.log'), '\n'.join(OUT))
    print('\n[log] build/_v225_11_relock.log')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
