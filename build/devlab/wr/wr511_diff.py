# -*- coding: utf-8 -*-
"""离线判定：v532-probe-wr511 在 diag=0 下与 v511-f2cast 的输出**逐字节相同**吗？
比的是 `build/research/2dtile/_suite/` 里两个包各自的 A 列落盘（同 29 个用例）。
这一步比 _suite_vec 的 A==B 更强：A==B 只证"孪生自己内部一致"，这里证"孪生就是 v511"。"""
import glob
import io
import os
import sys

D = os.path.join("build", "research", "2dtile", "_suite")
A = {}
B = {}
for p in glob.glob(os.path.join(D, "v511-f2cast.*.A.txt")):
    A[os.path.basename(p).split(".", 1)[1][:-6]] = p
for p in glob.glob(os.path.join(D, "v532-probe-wr511.*.A.txt")):
    B[os.path.basename(p).split(".", 1)[1][:-6]] = p
print("v511 用例 %d 个 / twin 用例 %d 个" % (len(A), len(B)))
bad = 0
common = sorted(set(A) & set(B))
for name in common:
    x = io.open(A[name], "rb").read()
    y = io.open(B[name], "rb").read()
    if x != y:
        bad += 1
        print("  DIFF %-24s %d vs %d B" % (name, len(x), len(y)))
print("公共用例 %d，不同 %d" % (len(common), bad))
miss = set(A) ^ set(B)
if miss:
    print("只在一边: %s" % sorted(miss))
print("RESULT: %s" % ("PASS  diag=0 与 v511 逐字节相同" if bad == 0 and not miss else "FAIL"))
sys.exit(0 if bad == 0 and not miss else 1)
