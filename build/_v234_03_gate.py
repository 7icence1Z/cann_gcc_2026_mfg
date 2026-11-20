# -*- coding: utf-8 -*-
"""[v234] 门禁（拿 build/.gate.lock 串行）：
      pre_submit.py  -> build/_v234_gate.log
      cell_diff.py   -> build/_v234_cell.log
      三条回归：v115 / v218 / v233 的 kernel 仍逐元素等于各自的语义格
                     -> build/_v234_reg_v115.log / _v234_reg_v218.log / _v234_reg_v233.log

所有命令都往**固定路径**写东西（build/radius_io.exe、build/cell_diff/case%02d.txt），
并发跑会串味，所以必须在同一把锁里串行执行（与 build/_v230_lock.py 同一把锁）。
"""
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v230_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = 'ops/radius/v234-localslot'
BASE = 'ops/radius/v218-wrapscan'
CELL = 'wrap-attrlocal-global-scan-localslot'
NCELL = 69                      # MATRIX 格数（68 老格 + v234 新增 1 格）
GATE_LOG = os.path.join(ROOT, 'build', '_v234_gate.log')
CELL_LOG = os.path.join(ROOT, 'build', '_v234_cell.log')
REG = [('v115', 'ops/radius/v115-suffixlocal', 'suffix-attrlocal-global-scan'),
       ('v218', 'ops/radius/v218-wrapscan', 'wrap-attrlocal-global-scan'),
       ('v233', 'ops/radius/v233-lastk', 'wrap-attrlocal-global-scan-lastk')]

CMD_GATE = [sys.executable, 'tools/pre_submit.py', PKG, '--base', BASE]
# 注：任务书写的是 `cell_diff.py --dir <pkg>`，但本仓 cell_diff 只认 --kernel；
#     --dir 是 pre_submit 的参数。这里按工具真实接口用 --kernel（与 v230/v232 同一用法）。
CMD_CELL = [sys.executable, 'tools/cell_diff.py',
            '--kernel', PKG + '/op_kernel/radius.cpp',
            '--strict-on-implemented', '--verbose']


def run(cmd):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def save(path, cmd, rc, out):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('$ ' + ' '.join(cmd) + '\n')
        fh.write('rc=%d\n' % rc)
        fh.write(out)
    assert b'\r' not in open(path, 'rb').read(), 'CR in %s' % path


def main():
    regs = []
    with gate_lock() as waited:
        print('[lock] acquired build/.gate.lock (waited %.0fs)' % waited)
        rc1, out1 = run(CMD_GATE)
        rc2, out2 = run(CMD_CELL)
        for tag, pkg, _cell in REG:
            cmd = [sys.executable, 'tools/cell_diff.py',
                   '--kernel', pkg + '/op_kernel/radius.cpp',
                   '--strict-on-implemented', '--verbose']
            rc, out = run(cmd)
            regs.append((tag, cmd, rc, out))
    save(GATE_LOG, CMD_GATE, rc1, out1)
    save(CELL_LOG, CMD_CELL, rc2, out2)
    for tag, cmd, rc, out in regs:
        save(os.path.join(ROOT, 'build', '_v234_reg_%s.log' % tag), cmd, rc, out)
    print('$ ' + ' '.join(CMD_GATE))
    print(out1)
    print('=' * 92)
    print('$ ' + ' '.join(CMD_CELL))
    print(out2)

    # ---------------- 断言 ----------------
    print('=' * 92)
    checks = []

    def chk(cond, name, detail=''):
        checks.append((bool(cond), name, detail))
        print('  %s %s%s' % ('OK  ' if cond else 'FAIL', name,
                             ('  ' + str(detail)) if detail else ''))

    chk(rc1 == 0, 'pre_submit rc=0', 'rc=%d' % rc1)
    chk('RESULT: PASS' in out1, 'RESULT: PASS', '')
    m = re.search(r'\[S6\] 实现语义 = (\S+)', out1)
    got_cell = m.group(1) if m else None
    chk(got_cell == CELL, 'S6 实现语义 = %s' % CELL, 'got=%r' % (got_cell,))
    m2 = re.search(r'\[S2\] (\d+) 文件齐备，合计 (\d+) B', out1)
    chk(m2 is not None and int(m2.group(1)) == 8, 'S2 8 文件齐备',
        m2.group(0) if m2 else '')
    chk('NOTES.md' in out1, 'S3 清单含 NOTES.md', '')

    chk(rc2 == 0, 'cell_diff rc=0', 'rc=%d' % rc2)
    lines = [ln for ln in out2.splitlines() if re.match(r'\s+case\d\d ', ln)]
    chk(len(lines) == 12, 'cell_diff 12 条用例', 'got=%d' % len(lines))
    bad = [ln for ln in lines if not re.search(r'mism=0\s*$', ln)]
    chk(not bad, '12/12 mism=0', '' if not bad else bad[0].strip())
    chk(('实现语义 = %s' % CELL) in out2, 'cell_diff 汇总 = %s' % CELL,
        [ln for ln in out2.splitlines() if '实现语义' in ln][:1])
    # 语义格总表：第一行必须是本格且 0，第二行是"次近邻"
    tbl = []
    inv = False
    for ln in out2.splitlines():
        if '语义格比对' in ln:
            inv = True
            continue
        if inv:
            t = ln.split()
            if len(t) == 2 and re.match(r'^-?\d+$', t[1]):
                tbl.append((t[0], int(t[1])))
    chk(bool(tbl) and tbl[0][0] == CELL and tbl[0][1] == 0,
        '总表第一行 = %s 0' % CELL, str(tbl[:1]))
    chk(len(tbl) == NCELL, '总表 %d 格（= MATRIX %d）' % (NCELL, NCELL),
        'got=%d' % len(tbl))
    second = tbl[1] if len(tbl) > 1 else ('?', -1)
    print('')
    print('  ⇒ 唯一 0 差格：%s（0 元素）' % tbl[0][0] if tbl else '')
    print('  ⇒ 次近邻（第二低）：%s（%d 元素）' % second)
    chk(second[1] > 0, '次近邻不为 0（唯一性）', '%s=%d' % second)

    # ---------------- 回归：v115 / v218 / v233 的 kernel 仍等于各自的格 ----------------
    print('')
    print('-' * 92)
    print('回归（任务书要求）：① v115 ≡ suffix-attrlocal-global-scan '
          '② v218 ≡ wrap-attrlocal-global-scan ③ v233 ≡ wrap-attrlocal-global-scan-lastk')
    print('-' * 92)
    for (tag, _pkg, cell), (_t, _cmd, rc, out) in zip(REG, regs):
        ls = [ln for ln in out.splitlines() if re.match(r'\s+case\d\d ', ln)]
        nb = [ln for ln in ls if not re.search(r'mism=0\s*$', ln)]
        ok = (rc == 0 and len(ls) == 12 and not nb
              and ('实现语义 = %s' % cell) in out)
        chk(ok, '%s ≡ %s' % (tag, cell),
            'rc=%d cases=%d mism!=0 %d' % (rc, len(ls), len(nb)))
        if not ok and nb:
            print('       ' + nb[0].strip())

    ok = all(c[0] for c in checks)
    print('')
    print('RESULT: %s' % ('ALL PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
