# -*- coding: utf-8 -*-
"""复算「格 → 核（AIV 查询切片）」的负载分布。真正的判据是核 j 的切片 [floor(j*m/40), floor((j+1)*m/40))，
格 c 的 ticket 落在哪个切片里，这一格就**整块**由那个核处理（L2188-2189）。"""
NCORE = 40

def dist(m, nc, formula):
    cnt = [0] * NCORE
    edges = [j * m // NCORE for j in range(NCORE)] + [m]
    for cell in range(nc):
        t = formula(cell, m, nc)
        for j in range(NCORE):
            if edges[j] <= t < edges[j + 1]:
                cnt[j] += 1
                break
        else:
            cnt[-1] += 1
    return cnt

hash_f  = lambda c, m, nc: ((c * 53) & (nc - 1)) * m // nc
even_f  = lambda c, m, nc: (c * m) // nc

for name, m in [("c4", 22000), ("c5", 5100)]:
    print("== %s m=%d ==" % (name, m))
    for nc in (64, 80):
        for tag, f in (("旧 hash &(nc-1)", hash_f), ("新 cell*m/nc  ", even_f)):
            cnt = dist(m, nc, f)
            print("   nc=%-3d %s 每核格数 max=%d 分布=%s  关键路径=%.2f·n"
                  % (nc, tag, max(cnt), sorted(set(cnt)), max(cnt) / nc))
