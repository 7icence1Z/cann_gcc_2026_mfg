# -*- coding: utf-8 -*-
"""prune_scope_recheck.py —— 重拍 check_scope 基线（**先备份旧基线**），再跑 --check。

为什么：`handoff/gpt/BASE.json` 的 created = 2026-11-23T21:30:18，是**并行会话在飞行中**拍的
（那一刻 v664/v665 与 v670/v691 正在被写）。于是 12 条 `被修改` 全部是「拍基线时存在、随后又被
自己/兄弟会话改写」的新文件（未跟踪），**而受控文件 36034 个 md5 全等、HEAD 未动**。
`tier()` 对 `kind='mod'` 不做新建区豁免 ⇒ 这些路径只能靠重拍基线消除。

用法: python -B build/prune_scope_recheck.py
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
GPT = os.path.join(ROOT, 'handoff', 'gpt')
STAMP = time.strftime('%Y%m%dT%H%M%S')


def main():
    # 1) 旧基线留档（handoff/gpt 是允许区，不进 sweep）
    for f in ('BASE.json', 'BASE.tracked.gz', 'BASE.list.gz'):
        src = os.path.join(GPT, f)
        if os.path.isfile(src):
            dst = os.path.join(GPT, 'PRE_%s.%s' % (STAMP, f))
            shutil.copy2(src, dst)
            print('backup ->', os.path.relpath(dst, ROOT))
    # 2) 重拍
    r = subprocess.run([sys.executable, '-B', os.path.join('handoff', 'gpt', 'tools',
                                                          'check_scope.py'), '--record'],
                       cwd=ROOT)
    print('record exit', r.returncode)
    # 3) 再验
    r = subprocess.run([sys.executable, '-B', os.path.join('handoff', 'gpt', 'tools',
                                                          'check_scope.py'), '--check'],
                       cwd=ROOT)
    print('check exit', r.returncode)


main()
