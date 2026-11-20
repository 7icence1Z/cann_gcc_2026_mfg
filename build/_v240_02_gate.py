# -*- coding: utf-8 -*-
"""[v240] 门禁（拿 build/.gate.lock 串行）：
      pre_submit.py  -> build/_v240_gate.log
      cell_diff.py   -> build/_v240_cell.log

⚠️ **本包的门禁与 v232/v233/v234 语义不同，必须读懂再引用**：
   唯一改动在 `op_host/radius.cpp`（tiling 的 `r2`），**kernel 一个字节没改**。
   而 `pre_submit.py` 的 S6 / `cell_diff.py` 都是拿 **kernel 源码**去识别语义格的
   ⇒ 它们必然报出 v218 的格 `wrap-attrlocal-global-scan`。
   **这不构成"本包语义已验证"**：S6 对"r2 少平方"这件事**零信息**（kernel 没变，当然还是那一格）。
   v240 的真实证据是 §2 的 host 逐行 diff + 本脚本里的**静态断言**（`(r * r)` 已消失、
   新表达式在位）+ build/_v240_ab.log 的 A/B/C（driver 里逐字符镜像 host 那一行）。

静态断言（本脚本额外加，v232/v233/v234 没有这一段）：
  ① `op_host/radius.cpp` 里有 `tiling->r2 = (r > 0.0f) ? r : 0.0f;`，且**没有** `(r * r)`；
  ② `op_kernel/radius.cpp` md5 == v218 的 `B2B1D4F8AA337BFDFD45E0F6627F824A`；
  ③ 8 个上传/构建文件里**恰好 1 个**与底座不同，且那个就是 `op_host/radius.cpp`。
"""
import hashlib
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v230_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = 'ops/radius/v240-rnoquad'
BASE = 'ops/radius/v218-wrapscan'
CELL = 'wrap-attrlocal-global-scan'      # kernel 侧语义格（未变）
NCELL = 69                              # MATRIX 格数（ref 已冻结在 69 格）
GATE_LOG = os.path.join(ROOT, 'build', '_v240_gate.log')
CELL_LOG = os.path.join(ROOT, 'build', '_v240_cell.log')
KERNEL_MD5_218 = 'B2B1D4F8AA337BFDFD45E0F6627F824A'
FILES8 = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
          'op_kernel/CMakeLists.txt', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
HOST_NEW = 'tiling->r2 = (r > 0.0f) ? r : 0.0f;'

CMD_GATE = [sys.executable, 'tools/pre_submit.py', PKG, '--base', BASE]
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


def md5(p):
    with open(p, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def main():
    with gate_lock() as waited:
        print('[lock] acquired build/.gate.lock (waited %.0fs)' % waited)
        rc1, out1 = run(CMD_GATE)
        rc2, out2 = run(CMD_CELL)
    save(GATE_LOG, CMD_GATE, rc1, out1)
    save(CELL_LOG, CMD_CELL, rc2, out2)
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

    # ---- 静态断言（本包真正的证据面）----
    htxt = io.open(os.path.join(ROOT, PKG, 'op_host/radius.cpp'),
                   encoding='utf-8', newline='').read()
    chk(htxt.count(HOST_NEW) == 1, 'host 有 r2 = (r>0) ? r : 0（1 处）',
        'count=%d' % htxt.count(HOST_NEW))
    chk('(r * r)' not in htxt, 'host 里 (r * r) 已消失', '')
    chk('r > 0.0f' in htxt, 'host 保留 r > 0 门控（v01-fix2）', '')
    chk(md5(os.path.join(ROOT, PKG, 'op_kernel/radius.cpp')) == KERNEL_MD5_218,
        'kernel md5 == v218（一个字节没改）', md5(os.path.join(ROOT, PKG, 'op_kernel/radius.cpp')))
    changed = [f for f in FILES8
               if open(os.path.join(ROOT, PKG, f), 'rb').read()
               != open(os.path.join(ROOT, BASE, f), 'rb').read()]
    chk(changed == ['op_host/radius.cpp'], '8 文件里恰好 1 个不同 = op_host/radius.cpp', changed)

    # ---- pre_submit ----
    chk(rc1 == 0, 'pre_submit rc=0', 'rc=%d' % rc1)
    chk('RESULT: PASS' in out1, 'RESULT: PASS', '')
    m = re.search(r'\[S6\] 实现语义 = (\S+)', out1)
    got_cell = m.group(1) if m else None
    # S6 会写成 "格A、格B（多格等价，语义不足以区分）" —— kernel 在 ref 的 12 条用例上
    # 分不开这些格（例如 `scan` 与 `scan-lt`：`<` 与 `<=` 在随机点上没有边界命中）。
    # ⇒ 只要求**首格**是本格；"多格等价"本身也写进 NOTES §3.1（它说明 ref 矩阵对这一维的
    #   分辨力本来就为零，S6 更不可能替本包作证）。
    head = (got_cell or '').replace('（多格等价，语义不足以区分）', '').split('、')[0]
    chk(head == CELL, 'S6 = %s（⚠️ 见下方说明：本包不可信）' % CELL, 'got=%r' % (got_cell,))
    m2 = re.search(r'\[S2\] (\d+) 文件齐备，合计 (\d+) B', out1)
    chk(m2 is not None and int(m2.group(1)) == 8, 'S2 8 文件齐备',
        m2.group(0) if m2 else '')
    chk('NOTES.md' in out1, 'S3 清单含 NOTES.md', '')
    chk('op_host/radius.cpp' in out1, 'S3 清单含 op_host/radius.cpp（本次唯一改动）', '')

    # ---- cell_diff ----
    chk(rc2 == 0, 'cell_diff rc=0', 'rc=%d' % rc2)
    lines = [ln for ln in out2.splitlines() if re.match(r'\s+case\d\d ', ln)]
    chk(len(lines) == 12, 'cell_diff 12 条用例', 'got=%d' % len(lines))
    bad = [ln for ln in lines if not re.search(r'mism=0\s*$', ln)]
    chk(not bad, '12/12 mism=0', '' if not bad else bad[0].strip())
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
    chk(len(tbl) == NCELL, '总表 %d 格（= MATRIX %d）' % (NCELL, NCELL), 'got=%d' % len(tbl))

    print('')
    print('  ⚠️  S6 / cell_diff 认的是 **kernel 源码**：本包 kernel 与 v218 逐字节相同，')
    print('      所以它们必然报 `%s` —— 这是"kernel 没变"的同义反复，' % CELL)
    print('      **对"host 把 r2 少平方"这件事零信息**，不许当成本包语义已验证。')
    print('      更糟的是它连 `<` 与 `<=` 都分不开（S6 同时还报了 `…-scan-lt`，判为"多格等价"）')
    print('      ⇒ ref 的 12 条内建用例里根本没有正好落在 d2 == r2 上的边界命中，')
    print('         "阈值判据"这一维在本地矩阵里**本身就没有分辨力**。')
    print('      v240 的证据面 = 上面 5 条静态断言 + NOTES §2 的 host 逐行 diff')
    print('                    + build/_v240_ab.log（driver 里镜像 host 那一行的 A/B/C）。')

    ok = all(c[0] for c in checks)
    print('')
    print('RESULT: %s' % ('ALL PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
