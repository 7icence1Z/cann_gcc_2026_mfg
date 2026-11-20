# -*- coding: utf-8 -*-
"""v310 验收失败的最小调试：扫描全部用例，找第一个不匹配，打印该用例输入与逐槽差别。"""
import sys

sys.path.insert(0, r"D:\cann_gcc_2026_mfg\refs\radius-research")

from search_tp2_host_chain import entry, fixtures, run
from verify_v310_batchlocal import ref_batchlocal, TARGET

cases = list(fixtures())
got, _, rej = run(cases, len(cases), package=TARGET)
assert not rej

bad = []
for key in got:
    c = cases[key[0]]
    rec = got[key]
    m, k = len(c["y"]), int(c["K"])
    r0, r1, lr = ref_batchlocal(c)
    if rec["out"][:m * k] != r0 or rec["out"][m * k:] != r1:
        bad.append((key, c, rec, r0, r1, lr))
print("不匹配组合数 =", len(bad), "/", len(got))
if bad:
    key, c, rec, r0, r1, lr = bad[0]
    m, k = len(c["y"]), int(c["K"])
    print("第一个不匹配：", c["name"], "bn =", key[1])
    print("  n =", len(c["x"]), "m =", m, "K =", k, "r =", c["r"], "D =", c["D"], "ign =", c["ign"])
    print("  px =", c["px"], "py =", c["py"])
    print("  局部号分支查询 =", lr)
    for i in range(m):
        a = rec["out"][m * k + i * k: m * k + (i + 1) * k]
        b = r1[i * k:(i + 1) * k]
        if a != b:
            print("  query %d: got %s" % (i, a))
            print("           ref %s" % (b,))
    print("  row0 一致 =", rec["out"][:m * k] == r0)
