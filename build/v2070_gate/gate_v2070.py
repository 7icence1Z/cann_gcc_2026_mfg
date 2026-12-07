# -*- coding: utf-8 -*-
""" [v2070] `v2070-csr-part` 单包门禁：静态体检 + 体积/CRLF 审计 + 40 线程真同步 A/B 对拍。

为什么必须另跑 40 线程那一道：`_suite_vec` / `_prefire_check` 全跑 `bn=1`，而
`RadiusGlobalCSR` 第一行就是 `if (a.seg || a.bn != 40) return false;` ⇒ 本包**唯一**改的
两处（阶段 5 的 `as` 粒度、`cB/cE` 按查询数分区）在 `bn=1` 下**一次都不跑**（AGENTS §9 ⑳）。

三道（缺一不 PASS）：
  [0/3] `build/_prefire_check.py --parent=v2069-t10-combo`
        ⇒ 只评「相对父包新增/改动的行」；要求 0 err / 0 warn。
  [1/3] 体积 + 行尾审计：4 个上传文件合计 < 399,360 B、全部 CRLF = 0。
  [2/3] `build/v2070_gate/_run_matrix.py`：A 列（出厂标量链，`bn=1` 全量）vs B 列（本包，
        `bn=40` 40 线程真同步）逐字节相同 + 每核 `ok=40/40` + `Σnq == m` + `viol == 0`
        + **[v2070] 阶段 5 查询覆盖 Σ==m** + **[v2070] AFTER 每核最大查询数 == ceil(m/40)**。

用法： python -X utf8 -B build/v2070_gate/gate_v2070.py [用例名片段 ...]
      （带参数时只跑匹配的用例，透传给 `_run_matrix.py`）
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2070-csr-part'
PARENT = 'v2069-t10-combo'
PKGD = os.path.join(ROOT, 'ops', 'radius', PKG)
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
LIMIT = 399360          # prefire / 平台编译体积上限（< 399,360 B）
bad = 0
LOGPATH = os.path.join(HERE, '_log_csr.txt')


class _Tee(object):
    """把 stdout 同时落盘（**UTF-8 + LF**，不要用 PowerShell `Tee-Object`：它写 UTF-16LE）
    并继续打到控制台。"""

    def __init__(self, a, b):
        self._a, self._b = a, b

    def write(self, s):
        self._a.write(s)
        self._b.write(s)
        return len(s)

    def flush(self):
        for f in (self._a, self._b):
            try:
                f.flush()
            except Exception:
                pass


def _wrap_log():
    sys.stdout = _Tee(sys.stdout, io.open(LOGPATH, 'w', encoding='utf-8', newline='\n'))


def step_prefire():
    global bad
    print('================ [0/3] prefire check (%s vs %s) ================' % (PKG, PARENT))
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(ROOT, 'build', '_prefire_check.py'),
                        'ops/radius/' + PKG, '--parent=ops/radius/' + PARENT],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    sys.stdout.write(out)
    ok = (p.returncode == 0) and ('0 err' in out) and ('PASS' in out)
    if not ok:
        bad += 1
        print('  -> FAIL（prefire 未 0 err PASS）')
        return
    if '0 err / 0 warn' not in out:
        bad += 1
        print('  -> FAIL（要求 0 err / 0 warn；本包没有新增 flag，warn 必须为 0）')
        return
    print('  -> PASS')


def step_size():
    global bad
    print('================ [1/3] 体积 / 行尾审计 ================')
    tot = 0
    err = 0
    for rel in FILES:
        ap = os.path.join(PKGD, rel)
        if not os.path.isfile(ap):
            print('  FAIL：缺文件 %s' % rel)
            err += 1
            continue
        raw = open(ap, 'rb').read()
        ncr = raw.count(b'\r\n')
        tot += len(raw)
        flag = '' if ncr == 0 else '   <== CRLF %d 处' % ncr
        print('  %-28s %8d B  CRLF=%d%s' % (rel, len(raw), ncr, flag))
        if ncr != 0:
            err += 1
    print('  合计 %d B（上限 %d B，余量 %d B）' % (tot, LIMIT, LIMIT - tot))
    if tot >= LIMIT:
        print('  FAIL：超出体积上限')
        err += 1
    bad += err
    print('  -> %s' % ('PASS' if err == 0 else 'FAIL'))


def step_matrix():
    global bad
    print('================ [2/3] 40-thread A/B matrix (%s) ================' % PKG)
    cmd = [sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, '_run_matrix.py')] + sys.argv[1:]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    sys.stdout.write(out)
    ok = (p.returncode == 0) and ('RESULT: PASS' in out)
    if not ok:
        bad += 1
        print('  -> FAIL')
        return
    print('  -> PASS')


def main():
    _wrap_log()
    step_prefire()
    step_size()
    step_matrix()
    print()
    if bad == 0:
        print('GATE PASSED ON %s!' % PKG)
        return 0
    print('GATE FAILED ON %s（%d 项不合格）' % (PKG, bad))
    return 1


if __name__ == '__main__':
    sys.exit(main())
