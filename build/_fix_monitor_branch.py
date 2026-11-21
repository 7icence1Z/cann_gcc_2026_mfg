# -*- coding: utf-8 -*-
"""把 _monitor_dot.py 的默认监测分支改成对端新建的 dot/radius-algorithms-20261122，
并让它每轮自动发现**任何**新的 dot/* 分支（对端下次再新建也不会漏）。"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(REPO, "build", "_monitor_dot.py")
s = io.open(p, encoding="utf-8").read()

old = 'BRANCH = "origin/dot/radius-device-batch-20261120"'
new = ('BRANCH_DEFAULT = "origin/dot/radius-algorithms-20261122"   '
       '# [01:4x 用户令] 对端新建了分支，监测改指向这里\n'
       'BRANCH = BRANCH_DEFAULT                                        # 可被 --branch 覆盖')
assert s.count(old) == 1, "BRANCH anchor"
s = s.replace(old, new)

old2 = 'STATE = os.path.join(REPO, "build", "monitor", "dot_seen.txt")'
new2 = ('STATE_DIR = os.path.join(REPO, "build", "monitor")\n'
        'STATE = os.path.join(STATE_DIR, "dot_seen.txt")   # 运行期按分支名改写，见 main()')
assert s.count(old2) == 1, "STATE anchor"
s = s.replace(old2, new2)

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("head config patched")
