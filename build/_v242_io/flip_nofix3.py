# -*- coding: utf-8 -*-
"""对照实验：把 v242-robust 的两处 [v235] 兜底临时改回 v218 的 `xe = 0`，跑一次**完整门禁**，
拿到"去掉第三处修复"版本的真实 `RESULT:` 行，然后**原样还原**并用 md5 证明还原成功。

为什么必须跑：S6 的 12 用例里 case04 是 `bx=2 by=3`（全矩阵唯一的 `by > bx`），
而矩阵的 beyond 轴只有 `empty` / `clamp_last` 两格，没有"退回全量环绕"这一格
⇒ 只要保留第三处修复，S6 就必然找不到逐元素全等的格。这个实验把该断言变成实测。

用法：python build/_v242_io/flip_nofix3.py
产物：build/_v242_io/gate_nofix3.log
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', '_v242_io')
sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v230_lock import gate_lock  # noqa: E402

K = os.path.join(ROOT, 'ops', 'radius', 'v242-robust', 'op_kernel', 'radius.cpp')
BAK = os.path.join(HERE, 'kernel_v242_fix3.cpp.bak')
FIX3 = '''                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                xb = 0;
                xe = a.n;'''
NOFIX3 = '''                xb = 0;
                xe = 0;'''


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    orig = rd(K)
    m0 = md5(K)
    wr(BAK, orig)
    assert orig.count(FIX3) == 2, '兜底块命中 %d 次（应为 2）' % orig.count(FIX3)
    wr(K, orig.replace(FIX3, NOFIX3))
    print('已临时切到 nofix3（备份 %s，原 md5 %s）' % (os.path.basename(BAK), m0))

    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    log = []
    try:
        with gate_lock():
            p = subprocess.run([sys.executable, 'tools/pre_submit.py',
                                'ops/radius/v242-robust', '--base', 'ops/radius/v218-wrapscan'],
                               cwd=ROOT, capture_output=True, text=True,
                               encoding='utf-8', errors='replace', env=env)
        log.append('# 对照实验：v242-robust 去掉第三处修复（[v235] 兜底）后的完整门禁')
        log.append('')
        log.append('- 临时改动：`op_kernel/radius.cpp` 两处 `xb = 0; xe = a.n;` → `xb = 0; xe = 0;`（v218 原样），其余逐字节不动')
        log.append('- 命令：`PYTHONIOENCODING=utf-8 python tools/pre_submit.py ops/radius/v242-robust --base ops/radius/v218-wrapscan`')
        log.append('- 退出码：%d' % p.returncode)
        log.append('')
        log.append('```')
        log.append((p.stdout or '').rstrip())
        log.append('```')
        with io.open(os.path.join(HERE, 'gate_nofix3.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(log) + '\n')
        for line in (p.stdout or '').splitlines():
            if line.startswith('  OK') or line.startswith('  FAIL') or line.startswith('RESULT'):
                print(line)
        print('日志 = %s' % os.path.join(HERE, 'gate_nofix3.log'))
    finally:
        if '--keep' in sys.argv:
            m1 = md5(K)
            print('**保留 nofix3 形态**（未还原）：md5 %s；备份仍在 %s' % (m1, BAK))
            return
        wr(K, rd(BAK))
        m1 = md5(K)
        print('已还原：md5 %s（原 %s）%s' % (m1, m0, 'OK' if m1 == m0 else '❌ 不一致！'))


if __name__ == '__main__':
    main()
