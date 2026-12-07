# -*- coding: utf-8 -*-
"""C3AFTER.md 自检：算术两头闭合 + 陈旧数字残留 + 编码。"""
import io, math, sys

P = r'build\cb01\cliff\C3AFTER.md'
raw = io.open(P, 'rb').read()
txt = raw.decode('utf-8')
lines = txt.split('\n')

fails = []
def chk(name, ok, val=''):
    print(('ok    ' if ok else 'FAIL  ') + name.ljust(44) + str(val))
    if not ok:
        fails.append(name)

# ---------- 0. 编码 ----------
chk('LF only (CRLF=0)', raw.count(b'\r') == 0, raw.count(b'\r'))
chk('no ctrl', not [c for c in txt if ord(c) < 0x20 and c != '\n'])
chk('no U+FFFD', '\ufffd' not in txt)
chk('single trailing newline', txt.endswith('\n') and not txt.endswith('\n\n'))
print('      bytes=%d lines=%d' % (len(raw), len(lines) - 1))

# ---------- 1. 每核 / 每查询 ----------
M, B, CLK = 1500.0, 40.0, 1803.0
nq = M / B
chk('nq = 1500/40 = 37.5', abs(nq - 37.5) < 1e-9, nq)

core_now = 69.754 * CLK
chk('每核 125 766 (= 69.754us x 1803)', abs(core_now - 125766) < 60, '%.0f' % core_now)
q_now = core_now / nq
chk('现状 3 354/查询', abs(q_now - 3354) < 5, '%.0f' % q_now)

# ---------- 2. v1460 省额 ----------
GA, GM = 4874.0, 128.0
chk('Gather 两块 = 2x2048x1.19 = 4 874', abs(2 * 2048 * 1.19 - GA) < 1.5, 2 * 2048 * 1.19)
save = 8 * (GA - GM)
chk('省 37 968 ≈ 你给的 37 970', abs(save - 37970) < 10, '%.0f' % save)
core_post = core_now - save
chk('v1460 后 87 796/核', abs(core_post - 87796) < 10, '%.0f' % core_post)
us_post = core_post / CLK
chk('=> 48.70 us', abs(us_post - 48.70) < 0.02, '%.3f' % us_post)
q_post = core_post / nq
chk('=> 2 341/查询', abs(q_post - 2341) < 3, '%.0f' % q_post)

# ---------- 3. 逐项表 ----------
tab  = 6563 / nq                      # 3.64 us
yf   = 5475 / nq                      # 2 x 73 x 37.5
dma  = 937 / nq                       # 0.52 us
cast = 8 * 64 / nq                    # 8 块 x 64 指令
gmk  = 8 * GM / nq
arith = 8 * 6 * 32                    # 8 块 x 6 op x 32 指令
chk('造表 175', abs(tab - 175) < 2, '%.0f' % tab)
chk('y 预填 146（73 律）', abs(yf - 146) < 2, '%.0f' % yf)
chk('y 预填 148（实测 3.08 us 反解）', abs(3.08 * CLK / nq - 148) < 2, '%.0f' % (3.08 * CLK / nq))
chk('y 预填预测 3.04 us vs 实测 3.08 (<=2%)',
    abs(2 * 73 * 37.5 / CLK - 3.08) / 3.08 < 0.02,
    '%.3f us 误差 %.1f%%' % (2 * 73 * 37.5 / CLK, 100 * abs(2 * 73 * 37.5 / CLK - 3.08) / 3.08))
chk('DMA 25', abs(dma - 25) < 1, '%.0f' % dma)
chk('Cast 14', abs(cast - 14) < 1, '%.0f' % cast)
chk('GatherMask 27', abs(gmk - 27) < 1, '%.0f' % gmk)
chk('算术 1 536 = 8x6x32', arith == 1536, arith)
fixed = tab + yf + dma + cast + gmk + arith
chk('六项合计 1 925', abs(fixed - 1925) < 4, '%.0f' % fixed)
res = q_post - fixed
chk('残差 416', abs(res - 416) < 4, '%.0f' % res)
per = res / 8
chk('=> 52 cycle/(查询,块)', abs(per - 52) < 1, '%.1f' % per)

# ---------- 4. 单价互斥 ----------
chk('若 GatherMask=128 则总账 >= 2 949', 1536 + 8 * 128 + 389 == 2949, 1536 + 8 * 128 + 389)
chk('2 949 vs 2 341 差 26%', abs(2949 / q_post - 1 - 0.26) < 0.02)
chk('=> 上界 GatherMask <= 52', per < 128)

# ---------- 5. Q4：8 块 -> 1 块 ----------
chk('m*n*6 lane-op 与块数无关', abs(1500 * 16384 * 6 / 40 / 64 - 57600) < 1,
    1500 * 16384 * 6 / 40 / 64)
chk('=> 1 536 指令/查询', abs(57600 / 37.5 - 1536) < 1, 57600 / 37.5)
chk('整 n fp16 双平面 = 65 536 B', 2 * 16384 * 2 == 65536, 2 * 16384 * 2)
chk('65 536 > 50 KB 余量', 65536 > 50 * 1024)
chk('8->1 只省 422/查询', abs((per * 7) + (dma + cast + gmk) * 7 / 8 - 422) < 6,
    '%.0f' % ((per * 7) + (dma + cast + gmk) * 7 / 8))

# ---------- 6. armWorth ----------
aw = 16384 * (0.156 - 6.0 / 128.0) - 1400.0 - 16384 * 128.0 / 1500.0
chk('armWorth(c3) = -1 010 < 0', abs(aw + 1010) < 2, '%.1f' % aw)

# ---------- 7. y-bulk 预登记 ----------
sav2 = 5475 - 60
core_y = core_post - sav2
us_y = core_y / CLK
chk('y 批量后 45.69 us', abs(us_y - 45.69) < 0.03, '%.3f' % us_y)
L = 0.405465
sc = lambda x, tb: 100.0 / (1.0 + math.log(x / tb) / L)
tb = 32.36
chk('score(48.70) = 49.8', abs(sc(48.70, tb) - 49.81) < 0.1, '%.2f' % sc(48.70, tb))
chk('score(45.69) = 54.0', abs(sc(us_y, tb) - 54.03) < 0.2, '%.2f' % sc(us_y, tb))
d_avg = (sc(us_y, tb) - sc(48.70, tb)) / 8.0
chk('均分 +0.53', abs(d_avg - 0.53) < 0.02, '%.3f' % d_avg)
chk('c3 边际 0.0778 均分/%',
    abs((sc(48.70 * 0.99, tb) - sc(48.70, tb)) / 8.0 - 0.0778) < 0.002,
    '%.4f' % ((sc(48.70 * 0.99, tb) - sc(48.70, tb)) / 8.0))
chk('c3 单格过 +0.5 门（余量小）', d_avg > 0.5 and d_avg < 0.60)

# ---------- 8. 引用串在场 ----------
for s in ['armWorth', 'L1245', 'L1277', 'L1136', 'L1140', 'L898', 'L949',
          '0.0156', 'GatherMask', 'RadiusHalf2Float', 'NB = 2048', '2 341',
          '≥ 47.4 µs', '≤ 44.0 µs', '经 lead 转述', 'WSLOT']:
    chk("含 '%s'" % s, s in txt)

# ---------- 9. 陈旧数字不许残留 ----------
for bad in ['45.9 µs', '+0.47', '0.85', '1.3%']:
    chk("无陈旧 '%s'" % bad, bad not in txt)

# ---------- 10. 不许把别人的产出说成读过 ----------
chk('自称未读别人的包', '一个文件都没读' in txt)
chk('三方数字标了转述', txt.count('经 lead 转述') >= 3, txt.count('经 lead 转述'))

print()
if fails:
    print('FAILED %d:' % len(fails), fails)
    sys.exit(1)
print('ALL ARITH OK')
