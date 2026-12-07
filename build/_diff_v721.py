# -*- coding: utf-8 -*-
"""v648 vs v721 内核结构差异：只看「新增/删除的函数与分支」，不看逐行。"""
import io, re, difflib

A = r"ops\radius\v648-finegate\op_kernel\radius.cpp"
B = r"ops\radius\v721-qcells\op_kernel\radius.cpp"
a = io.open(A, encoding="utf-8", newline="").read().split("\n")
b = io.open(B, encoding="utf-8", newline="").read().split("\n")

print("v648 行数 %d, v721 行数 %d" % (len(a), len(b)))

sig = re.compile(r"^(__aicore__|template|struct|static_assert|#if|#else|#endif)")


def funcs(lines):
    out = []
    for i, l in enumerate(lines):
        if re.match(r"^__aicore__ inline .*\(", l):
            out.append((i + 1, l.strip()[:100]))
    return out


fa = funcs(a)
fb = funcs(b)
na = set(x[1] for x in fa)
nb = set(x[1] for x in fb)
print("\n--- 只在 v721 里出现的函数 ---")
for ln, s in fb:
    if s not in na:
        print("  %5d %s" % (ln, s))
print("\n--- 只在 v648 里出现的函数（被删/改名） ---")
for ln, s in fa:
    if s not in nb:
        print("  %5d %s" % (ln, s))

sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
print("\n--- 变更块（前 40 个，>3 行才列） ---")
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    if max(i2 - i1, j2 - j1) < 4:
        continue
    n += 1
    if n > 40:
        break
    print("[%s] v648 L%d-%d (%d 行) -> v721 L%d-%d (%d 行)" % (
        tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
    if tag == "replace" and i2 - i1 > 0:
        print("    - " + a[i1].strip()[:96])
        print("    + " + b[j1].strip()[:96])
