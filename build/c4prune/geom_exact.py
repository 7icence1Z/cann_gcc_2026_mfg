# -*- coding: utf-8 -*-
# c4prune / geom_exact.py — 精确复算 RadiusGlobalCSR 的格几何与「按查询 AABB 跳格」的
#   跳格率 / 池长 / 配对量。只读 kernel 常数（G=32, C=1024, pcap=4096），不编译、不改任何包。
#   口径与 ops/radius/v2571-yub/op_kernel/radius.cpp 逐行对应：
#     L4451-4452  G=32 C=1024 (DD==2)
#     L4654-4669  span = mx-mn; c = max(span/G, r); gn = ceil(span/c) clamp [1,G]; bad if gn<=2
#     L4674-4675  gx=gn[0] gy=gn[1] gxy=gx*gy;  cid = ix + iy*gx  (L4126-4135)
#     L5128-5152  3x3 邻域；行合并成 3 个 run，used += (rlen+7)&~7
#     L5158       al64 = (used+63)&~63   —— 距离链/CompareScalar 实际 lane 数
#     L5166       real>0 && al64<=pcap(4096) 否则整格查询被跳过
#   本脚本只回答：如果逐查询按「格 AABB 到查询的 d^2 > r^2 就跳」剪枝，
#   每个查询还剩几个格、多少点、al64 多少、总配对 lane 降几倍。
import io
import math
import sys

import numpy as np

G = 32
PCAP = 4096


def cloud(rng, n, span):
    return rng.uniform(-0.5 * span, 0.5 * span, size=(n, 2)).astype(np.float64)


def geom(P, r):
    mn = P.min(0)
    mx = P.max(0)
    span = mx - mn
    cs = np.maximum(span / G, r)
    gn = np.ceil(span / cs).astype(np.int64)
    gn = np.clip(gn, 1, G)
    return mn, span, cs, gn


def cid_of(P, mn, cs, gn):
    idx = np.floor((P - mn) / cs).astype(np.int64)
    idx = np.clip(idx, 0, gn - 1)
    return idx[:, 0] + idx[:, 1] * gn[0]


def round8(v):
    return (v + 7) & ~7


def round64(v):
    return (v + 63) & ~63


def run_case(tag, n, m, r, span, seed=12345):
    rng = np.random.default_rng(seed)
    P = cloud(rng, n, span)
    Q = cloud(rng, m, span)
    mn, sp, cs, gn = geom(P, r)
    gx, gy = int(gn[0]), int(gn[1])
    C = gx * gy
    cp = cid_of(P, mn, cs, gn)
    cq = cid_of(Q, mn, cs, gn)
    cnt = np.bincount(cp, minlength=C)

    x0 = mn[0] + np.arange(gx) * cs[0]
    y0 = mn[1] + np.arange(gy) * cs[1]
    r2 = r * r

    # 当前路径（父包）：每格 3 个行 run（D=2，dz=0），每 run 含 3 个 x 格
    cur_al = np.zeros(m, dtype=np.int64)
    cur_used = np.zeros(m, dtype=np.int64)
    # 剪枝路径（逐查询）：只保留 AABB 距离 <= r 的非空格；每格单独成 run
    new_used = np.zeros(m, dtype=np.int64)
    new_al = np.zeros(m, dtype=np.int64)
    keep_cells = np.zeros(m, dtype=np.int64)
    keep_pts = np.zeros(m, dtype=np.int64)
    full_pts = np.zeros(m, dtype=np.int64)

    for qi in range(m):
        qx, qy = Q[qi]
        cx = int(cq[qi] % gx)
        cy = int(cq[qi] // gx)
        used_row = 0
        used_cell = 0
        pts_cell = 0
        kc = 0
        for dy in (-1, 0, 1):
            yy = cy + dy
            if yy < 0 or yy >= gy:
                continue
            rlen = 0
            for dx in (-1, 0, 1):
                xx = cx + dx
                if xx < 0 or xx >= gx:
                    continue
                c = xx + yy * gx
                c1 = int(cnt[c])
                rlen += c1
                if c1 <= 0:
                    continue
                ddx = max(x0[xx] - qx, 0.0, qx - (x0[xx] + cs[0]))
                ddy = max(y0[yy] - qy, 0.0, qy - (y0[yy] + cs[1]))
                if ddx * ddx + ddy * ddy <= r2:
                    kc += 1
                    pts_cell += c1
                    used_cell += round8(c1)
            used_row += round8(rlen)
            full_pts[qi] += rlen
        cur_used[qi] = used_row
        cur_al[qi] = round64(used_row)
        new_used[qi] = used_cell
        new_al[qi] = round64(used_cell)
        keep_cells[qi] = kc
        keep_pts[qi] = pts_cell

    # h：模型值 + 抽样实测（300 条查询暴力数距离 <= r 的点）
    h_model = n * math.pi * r * r / (sp[0] * sp[1])
    sample = min(300, m)
    hits = 0
    for qi in range(sample):
        d2 = (P[:, 0] - Q[qi, 0]) ** 2 + (P[:, 1] - Q[qi, 1]) ** 2
        hits += int((d2 <= r2).sum())
    h_meas = hits / float(sample)

    u = float(r / max(cs[0], cs[1]))
    E_uni = 1.0 + 4.0 * u + math.pi * u * u
    E_meas = float(keep_cells.mean())
    cur_sum = int(cur_al.sum())
    new_sum = int(new_al.sum())
    row = {
        'tag': tag, 'n': n, 'm': m, 'r': r, 'span': float(sp[0]),
        'gn': '%dx%d' % (gx, gy), 'C': C, 'u': u, 'h_model': h_model,
        'h_meas': h_meas, 'E_uni': E_uni, 'E_meas': E_meas,
        'skip': 1.0 - E_meas / 9.0,
        'pts_cur': float(full_pts.mean()), 'pts_new': float(keep_pts.mean()),
        'al_cur': float(cur_al.mean()), 'al_new': float(new_al.mean()),
        'pair_cur': cur_sum, 'pair_new': new_sum,
        'red_raw': (9.0 / E_meas) if E_meas > 0 else float('nan'),
        'red_pair': (cur_sum / new_sum) if new_sum > 0 else float('nan'),
        'al_cur_max': int(cur_al.max()), 'al_new_max': int(new_al.max()),
        'over_pcap': int((new_al > PCAP).sum()),
    }
    return row


def main():
    cases = [
        # 判题 c4 的三档（本地夹具 span=400，ab2dt.cloud half=400；r 小/中/大）
        ('judge-shape r=0.126', 24025, 7585, 0.126, 400.0),
        ('judge-shape r=2.0', 24025, 7585, 2.0, 400.0),
        ('judge-shape r=6.0', 24025, 7585, 6.0, 400.0),
        # 判题密度档：h=37 / h=12.8 / h=6.4（用 span 调密度，n/m/r 不变）
        ('density h=37', 24025, 7585, 6.0, 6.0 * math.sqrt(24025 * math.pi / 37.0)),
        ('density h=12.8', 24025, 7585, 6.0, 6.0 * math.sqrt(24025 * math.pi / 12.8)),
        ('density h=6.4', 24025, 7585, 6.0, 6.0 * math.sqrt(24025 * math.pi / 6.4)),
    ]
    out = [run_case(*c) for c in cases]
    hdr = ('%-22s %6s %6s %7s %7s %6s %6s %6s %6s %7s %7s %7s %7s %8s %7s' % (
        'case', 'r', 'u', 'E_uni', 'E_meas', 'skip%', 'ptsC', 'ptsN',
        'alC', 'alN', 'pairC', 'pairN', 'raw', 'lane', 'hM'))
    print(hdr)
    print('-' * len(hdr))
    for d in out:
        print('%-22s %6.3f %6.3f %7.3f %7.3f %5.1f%% %6.1f %6.1f %6.1f %7.1f %7d %7d %6.2f %6.2f %7.2f' % (
            d['tag'], d['r'], d['u'], d['E_uni'], d['E_meas'], 100 * d['skip'],
            d['pts_cur'], d['pts_new'], d['al_cur'], d['al_new'],
            d['pair_cur'], d['pair_new'], d['red_raw'], d['red_pair'], d['h_meas']))
    print()
    for d in out:
        print('%-22s C=%-6d gn=%-5s alCmax=%-5d alNmax=%-5d new>pcap=%d' % (
            d['tag'], d['C'], d['gn'], d['al_cur_max'], d['al_new_max'], d['over_pcap']))


if __name__ == '__main__':
    main()
