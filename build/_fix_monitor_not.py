# -*- coding: utf-8 -*-
"""把 _monitor_dot.py 里 `--not OURS` 的排除改成 `^OURS`。

原因：`git log --not A B` 的 `--not` 会**翻转其后所有版本参数**，等于 `--not A --not B`
⇒ 一个提交都不剩（探针于是永远报"0 个新提交"，这正是用户说的"探测总是失效"的另一半）。
`^A B` 是 git 的正规写法：只排除 A。
"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(REPO, "build", "_monitor_dot.py")
s = io.open(p, encoding="utf-8").read()

old = 'logargs += ["--not", OURS]'
new = 'logargs += ["^" + OURS]'
n = s.count(old)
assert n >= 1, "anchor not found"
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("patched call sites:", n)
