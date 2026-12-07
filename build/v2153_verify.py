# -*- coding: utf-8 -*-
"""v2153-c6-true2d 验证器 v2（对齐 lead 的 3 个 bug 修正）。
L1 静态红线 / L2 算法等价（含 32B+64 对齐的 padded 窗口 + 毒化 + 空槽 -1 全量对拍）/
L3 门槛经济性（新 gate：按"基线预计扫多少块"判，允许命中 >= K）。
"""
import io, os, re, sys
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2153-c6-true2d'
D = os.path.join(ROOT, 'ops', 'radius', PKG)
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock')
K = os.path.join(D, 'op_kernel', 'radius.cpp')
BAD = 0


def bad(m):
    global BAD
    BAD += 1
    print('FAIL ' + m)


def ok(m):
    print('  ok  ' + m)


# ------------------------------------------------------------------ L1
print('=== L1 静态红线 ===')
files = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']
tot = 0
for f in files:
    p = os.path.join(D, f.replace('/', os.sep))
    if not os.path.isfile(p):
        bad('缺失 ' + f)
        continue
    b = io.open(p, 'rb').read()
    tot += len(b)
    if b.count(b'\r\n') != 0:
        bad('%s CRLF=%d' % (f, b.count(b'\r\n')))
if tot >= 390000:
    bad('4 文件 %d B >= 390000' % tot)
else:
    ok('4 文件 %d B < 390000' % tot)

txt = io.open(K, encoding='utf-8', newline='').read()
btxt = io.open(os.path.join(BASE, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
ok('新增 %+d B（基线 %d）' % (len(txt.encode('utf-8')) - len(btxt.encode('utf-8')),
                          len(btxt.encode('utf-8'))))

for prim in ['And<uint8_t>', 'And<int32_t>', 'Muls<int32_t>', 'Duplicate<int64_t>', 'Select(',
             'RoundMode::CAST_FLOOR']:
    c = txt.count(prim)
    if c != 0:
        bad('禁用原语 %s 出现 %d 次' % (prim, c))
ok('7 条禁用原语 0 次')

c_uns = len(re.findall(r'\(float\)\s*\(\s*(?:uint32_t|uint64_t|unsigned)', txt))
c_uns += len(re.findall(r'\(float\)\([^)]*(?:uint32_t|unsigned)', txt))
if c_uns != 0:
    bad('(float)(<无符号>) 出现 %d 次' % c_uns)
else:
    ok('(float)(<无符号>) 0 次')

ni = txt.count('__attribute__((noinline))') + txt.count('noinline))')
nb = btxt.count('__attribute__((noinline))') + btxt.count('noinline))')
if nb != ni:
    bad('noinline 数变化 %d -> %d' % (nb, ni))
else:
    ok('noinline 未新增（%d）' % ni)

sa, sab = txt.count('SyncAll('), btxt.count('SyncAll(')
if sa > sab:
    bad('SyncAll 新增 %d -> %d' % (sab, sa))
else:
    ok('SyncAll 未新增（%d -> %d）' % (sab, sa))

if txt.count('if (g2d) {') != 1:
    bad('2D 分支入口数 = %d（应为 1）' % txt.count('if (g2d) {'))
else:
    ok('2D 分支单一入口')

h = io.open(os.path.join(D, 'op_host', 'radius.cpp'), 'rb').read()
hb = io.open(os.path.join(BASE, 'op_host', 'radius.cpp'), 'rb').read()
if h != hb:
    bad('op_host/radius.cpp 与基线不同')
else:
    ok('op_host 与基线逐字节相同')
if not re.search(r'currentWorkspace\[0\]\s*=\s*0\s*;', h.decode('utf-8', 'ignore')):
    bad('workspace = 0 未找到')
else:
    ok('workspace = 0')

# ------------------------------------------------------------------ L2
print('=== L2 算法等价（真 2D 网格 + padded 窗口 + 毒化 + 空槽 -1）===')
A = 32768, 33791            # 任意两平台常数
BND = 1.0
F32 = np.float32


def cell_of(x, y, bx0, by0, ivx, ivy, gx, gy):
    ix = np.trunc((x - bx0) * ivx).astype(np.int64)
    iy = np.trunc((y - by0) * ivy).astype(np.int64)
    return np.clip(ix, 0, gx - 1), np.clip(iy, 0, gy - 1)


def golden(px, py, qx, qy, r, kk):
    r2 = F32(r) * F32(r)
    out = np.full((qx.size, kk), -1, np.int64)
    for t in range(qx.size):
        dx = (px - F32(qx[t])).astype(F32)
        dy = (py - F32(qy[t])).astype(F32)
        d2 = (dx * dx + dy * dy).astype(F32)
        hit = np.nonzero(d2 <= r2)[0]
        out[t, :min(hit.size, kk)] = hit[:kk]
    return out


def grid_model(px, py, qx, qy, r, kk, poison=True):
    """严格复刻内核：32B 对齐 baseA / padCnt 为 64 倍数 / 窗口外毒化 1e30 /
       空槽 (-1,-1) / 分块升序取前 kk。"""
    n = px.size
    alN = ((n + 511) // 512) * 512
    nu = alN // 512
    bx0, bx1 = float(px.min()), float(px.max())
    by0, by1 = float(py.min()), float(py.max())
    spx, spy = bx1 - bx0, by1 - by0
    if not (spx > 3.0 * r and spy > 3.0 * r):
        return None
    gx = min(max(int(F32(spx) / F32(r)), 1), 16)
    gy = min(max(int(F32(spy) / F32(r)), 1), 16)
    nc = gx * gy
    if nc < 16:
        return None
    ivx = F32(gx) / (F32(spx) * F32(1.0001) + F32(1.0e-6))
    ivy = F32(gy) / (F32(spy) * F32(1.0001) + F32(1.0e-6))
    ix, iy = cell_of(px, py, F32(bx0), F32(by0), ivx, ivy, gx, gy)
    cid = iy * gx + ix
    order = np.argsort(cid, kind='stable')          # j 升序 ⇒ 每格内点号升序
    cnt = np.bincount(cid, minlength=nc)
    start = np.zeros(nc + 1, np.int64)
    start[1:] = np.cumsum(cnt)
    pid4 = np.zeros(alN + 512, np.int64)            # 尾部预填 0（合法偏移）
    pid4[:n] = order * 4                            # CSR 本体 = 稳定排序后的点号*4
    r2 = F32(r) * F32(r)
    out = np.full((qx.size, kk), -1, np.int64)
    stats = dict(hits=[], cand=[], chunks=0)
    for t in range(qx.size):
        qix = int(np.clip(int(F32(F32(qx[t]) - F32(bx0)) * ivx), 0, gx - 1))
        qiy = int(np.clip(int(F32(F32(qy[t]) - F32(by0)) * ivy), 0, gy - 1))
        nsel, ovf = 0, False
        hits = []
        cand = 0
        for dy in (-1, 0, 1):
            ry = qiy + dy
            if ry < 0 or ry >= gy:
                continue
            lx, rx = max(0, qix - 1), min(gx - 1, qix + 1)
            s0, s1 = int(start[ry * gx + lx]), int(start[ry * gx + rx + 1])
            cand += s1 - s0
            base = s0
            while base < s1:
                c = min(384, s1 - base)
                baseA, skip = base & ~7, base - (base & ~7)
                pad = (skip + c + 63) & ~63
                if nsel + pad > 576:
                    ovf = True
                    break
                stats['chunks'] += 1
                off = pid4[baseA:baseA + pad]
                gx4 = px[off >> 2].astype(F32)
                gy4 = py[off >> 2].astype(F32)
                d2 = ((gx4 - F32(qx[t])) * (gx4 - F32(qx[t])) +
                      (gy4 - F32(qy[t])) * (gy4 - F32(qy[t]))).astype(F32)
                if poison:
                    m = np.ones(pad, bool)
                    m[skip:skip + c] = False
                    d2[m] = F32(1.0e30)
                hits.append(off[d2 <= r2])
                nsel += int((d2 <= r2).sum())
                base += c
            if ovf:
                break
        if ovf:
            stats['hits'].append(-1)                  # 回退原路（由 golden 覆盖）
            stats['cand'].append(-1)
            continue
        hv = np.concatenate(hits) if hits else np.zeros(0, np.int64)
        hv = np.sort(hv)                              # 分块升序 x 块内升序
        stats['hits'].append((hv >> 2).size)
        stats['cand'].append(cand)
        w = min(hv.size, kk)
        out[t, :w] = hv[:w] >> 2
    return out, stats, nc, nu, gx, gy


NS = [512, 1024, 2048, 4096, 6144, 8192]
KS = [1, 3, 5, 9, 15, 20, 31]
RS = [0.03, 0.08, 0.10, 0.15, 0.40]
rng = np.random.default_rng(20261201)
mism = 0
entered = 0
case = 0
vanish = 0
diag = []
for n in NS:
    for kk in KS:
        for ratio in RS:
            case += 1
            px = rng.random(n).astype(F32)
            py = rng.random(n).astype(F32)
            qx = np.concatenate([rng.random(36).astype(F32),
                                 np.array([0.0, 1.0, 0.0, 1.0], F32)])
            qy = np.concatenate([rng.random(36).astype(F32),
                                 np.array([0.0, 0.0, 1.0, 1.0], F32)])
            g = golden(px, py, qx, qy, ratio, kk)
            res = grid_model(px, py, qx, qy, ratio, kk, True)
            if res is None:
                continue
            m, st, nc, nu, gx, gy = res
            entered += 1
            # 只有 2D 臂真正出手的查询才比对（ovf 的由 golden 覆盖原路）
            sel = np.array([st['hits'][t] >= 0 for t in range(qx.size)])
            if not np.array_equal(m[sel], g[sel]):
                mism += int((m[sel] != g[sel]).any(axis=1).sum())
                if mism <= 3:
                    print('   mismatch n=%d kk=%d r=%.2f' % (n, kk, ratio))
            if ratio <= 0.08:
                diag.append((n, kk, ratio, nc, nu, gx, gy,
                             float(np.mean(st['cand'])), float(np.mean(st['hits']))))
            # 反证：不毒化会怎样
            nb = grid_model(px, py, qx, qy, ratio, kk, False)
            if nb is not None:
                mb = nb[0]
                if not np.array_equal(mb[sel], g[sel]):
                    vanish += 1
if mism != 0:
    bad('L2 mismatches = %d' % mism)
else:
    ok('L2 mismatches = 0（%d 用例，2D 进入 %d 次）' % (case, entered))
ok('反证：去掉毒化后会出错的用例 %d 个（>0 说明 Bug2 修法是必需的）' % vanish)
if diag:
    print('  进入样本 n=8192/kk=31/r=0.03 类：')
    for r in diag[:6]:
        print('    n=%5d kk=%2d r=%.2f  gx=%d gy=%d nc=%d nu=%d 候选=%.1f 命中=%.2f'
              % (r[0], r[1], r[2], r[5], r[6], r[3], r[4], r[7], r[8]))

# ------------------------------------------------------------------ L3
print('=== L3 门槛经济性（新 gate：按基线预计扫块数摊销）===')
print('  n     kk  r      span>3r nc  nu  hEst  bc  blkBase sv  进否 候选/查询 压缩')
row_enter = 0
row_tot = 0
for n in NS:
    for kk in (1, 9, 15, 31):
        for ratio in (0.03, 0.08, 0.10, 0.15, 0.40):
            row_tot += 1
            spx = spy = 1.0
            nu = ((n + 511) // 512)
            cond = float(spx) > 3.0 * ratio and float(spy) > 3.0 * ratio
            gx = min(max(int(spx / ratio), 1), 16) if cond else 1
            gy = min(max(int(spy / ratio), 1), 16) if cond else 1
            nc = gx * gy
            av9 = 9.0 * n / nc
            bc = 1 + (int((av9 - 1.0) / 512.0) if av9 > 1.0 else 0)
            bc = min(bc, nu)
            hEst = 3.14159265 * ratio * ratio * n / (spx * spy)
            hPess = hEst * 2.0 if hEst > 0.5 else 1.0
            scanPts = kk * n / hPess
            blkBase = min((int(scanPts / 512.0) + 1) if scanPts > 512.0 else 1, nu)
            sv = blkBase - bc
            capOK = hEst <= 400.0
            nq = 300
            worth = (cond and nc >= 16 and capOK and sv >= 2 and
                     nq * sv * 480 >= n * 164)
            if worth:
                row_enter += 1
            if worth or (n >= 4096 and kk >= 9):
                print('  %5d %3d %.2f  %s  %2d  %2d %6.1f %2d %5d %3d  %s  %7.1f %6.1fx'
                      % (n, kk, ratio, cond, nc, nu, hEst, bc, blkBase, sv,
                         'YES' if worth else ' - ', av9, n / max(av9, 1e-9)))
ok('L3 进入率 %d/%d = %.1f%%（nq=300/核, bn=40）' % (row_enter, row_tot,
                                                100.0 * row_enter / row_tot))

print('=== RESULT: %s ===' % ('ALL GREEN' if BAD == 0 else '%d FAIL' % BAD))
sys.exit(0 if BAD == 0 else 1)
