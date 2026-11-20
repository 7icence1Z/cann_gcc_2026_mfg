# -*- coding: utf-8 -*-
"""独立复算用户给的合成用例在 traits 六格上的输出（零额度）。"""
import sys

sys.path.insert(0, "tools")
import radius_ref as R

X = [[4, 0], [3, 0], [2, 0], [1, 0], [0, 0], [5, 0], [6, 0], [7, 0]]
Y = [[0, 0], [6, 0], [7, 0]]
PTR_X = [0, 5, 7, 8]
PTR_Y = [0, 1, 2, 3]
RADIUS = 7.0
K = 4

case = R._mk_case(X, Y, RADIUS, K, PTR_X, PTR_Y, ignore_same=False, dtype="f32")
M = len(Y)

print("cell count:", len(R.MATRIX_NAMES))
print()
rows = {}
for name in R.MATRIX_NAMES:
    try:
        out = R.golden(case, name)
    except Exception as e:  # noqa: BLE001
        print("  %-34s ERR %s" % (name, e))
        continue
    got = []
    for q in range(M):
        seg = out[1, q * K:(q + 1) * K]
        got.append(tuple(int(v) for v in seg))
    rows[name] = got

# 只打印 6 格：以 (窗口, 起点) 区分
print("== 每格 row1（按查询切 K 槽）==")
for name, got in rows.items():
    print("  %-34s q0=%s q1=%s q2=%s" % (name, got[0], got[1], got[2]))

print()
print("== 后两个查询的输出签名去重 ==")
sig = {}
for name, got in rows.items():
    key = (got[1], got[2])
    sig.setdefault(key, []).append(name)
for key, names in sig.items():
    print("  %s  <- %d 格: %s" % (key, len(names), ", ".join(names)))

print()
print("== 六格两两互异？ ==")
uniq = len(sig)
print("  后两查询不同签名数 = %d（总格数 %d）" % (uniq, len(rows)))
full_sig = {}
for name, got in rows.items():
    full_sig.setdefault(tuple(got), []).append(name)
print("  三查询全签名不同数 = %d" % len(full_sig))
for key, names in full_sig.items():
    print("   q0/q1/q2 = %s  <- %s" % (list(key), ", ".join(names)))
