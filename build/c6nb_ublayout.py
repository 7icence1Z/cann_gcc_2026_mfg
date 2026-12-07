# -*- coding: utf-8 -*-
"""c6 两包的 UB 布局账（v690 / v691）。

只做一件事：把 `RadiusGridScan<DD,FP16>` 里 `cur` 的累加**逐行复刻**成 Python，
打印 ubEnd / wEnd / 188 KB 闸的余量，用于回答「NB 512->1024 或 半块拆分会不会把 c6 踢回标量链」。

不与内核任何状态共享；纯算术。用法：
    python -X utf8 -B build\\c6nb_ublayout.py
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

CAP = 188 * 1024          # 内核 L1032 的闸门
QM = 512                  # GRID_QMAX
WSLOT = 4096

# 8 格里进 `RadiusGridScan` 的四个实体化（c4/c6 = <2,false>，c3/c5 = <3,true>）
CASES = [
    # 名字           DD  FP16  NB
    ('c6 v648 基线',   2, False, 512),
    ('c6 v690',        2, False, 1024),
    ('c4 <2,false>',   2, False, 2048),
    ('c3/c5 <3,true>', 3, True,  2048),
]


def al(x):
    return (x + 63) & ~63


def layout(dd, fp16, nb, nrc=0):
    cur = 0
    rec = []
    lv_mk = (((nb // 8) + 32) + 31) // 32 * 32
    rec.append(('oMK', 0, lv_mk))
    cur = al(lv_mk)
    rec.append(('oC0', cur, nb * 4)); cur = al(cur + nb * 4)
    rec.append(('oC1', cur, nb * 4)); cur = al(cur + nb * 4)
    rec.append(('oC2', cur, (nb if dd == 3 else 1) * 4)); cur = al(cur + (nb if dd == 3 else 1) * 4)
    rec.append(('oD2', cur, nb * 4)); cur = al(cur + nb * 4)
    rec.append(('oTT', cur, nb * 4)); cur = al(cur + nb * 4)
    rec.append(('oIX', cur, nb * 4)); cur = al(cur + nb * 4)          # 空槽（保留）
    rec.append(('oIXB', cur, 0 if nrc else nb * 4)); cur = al(cur + (0 if nrc else nb * 4))
    rec.append(('oRAW', cur, 0 if nrc else nb * dd * 4)); cur = al(cur + (0 if nrc else nb * dd * 4))
    rec.append(('oRAWH', cur, (nb * dd * 2) if (fp16 and not nrc) else 0))
    cur = al(cur + ((nb * dd * 2) if (fp16 and not nrc) else 0))
    rec.append(('oQY0', cur, QM * 4)); cur = al(cur + QM * 4)
    rec.append(('oQY1', cur, QM * 4)); cur = al(cur + QM * 4)
    rec.append(('oQY2', cur, (QM if dd == 3 else 1) * 4)); cur = al(cur + (QM if dd == 3 else 1) * 4)
    rec.append(('oQCT', cur, QM * 4)); cur = al(cur + QM * 4)
    rec.append(('oQFL', cur, QM * 4)); cur = al(cur + QM * 4)
    ub_end = cur
    w0 = al(ub_end)
    w1 = w0 + WSLOT * 8
    w_end = w1 + WSLOT * 8
    return rec, ub_end, w_end


print('UB 预算闸 = %d B (188 KB)' % CAP)
print('%-14s %-5s %-5s %-6s %10s %10s %10s %8s' %
      ('用例', 'DD', 'FP16', 'NB', 'ubEnd', 'wEnd', '峰值', '余量'))
for name, dd, fp16, nb in CASES:
    rec, ub, we = layout(dd, fp16, nb)
    peak = max(ub, we)
    print('%-14s %-5d %-5s %-6d %10d %10d %10d %8d%s' %
          (name, dd, str(fp16), nb, ub, we, peak, CAP - peak,
           '' if peak <= CAP else '   <<< 超闸！'))

print('')
print('--- c6 逐槽（DD=2, FP16=0, NB=512 基线 / NB=1024）---')
for nb in (512, 768, 1024, 2048):
    rec, ub, we = layout(2, False, nb)
    print('NB=%-5d ubEnd=%-7d wEnd=%-7d 明细: %s' %
          (nb, ub, we, ' '.join('%s=%d' % (k, v) for k, _, v in rec if v)))

print('')
print('注：`wEnd` 只由攒批缓冲（2 x WSLOT x 8 B = 65536 B）决定；`ubEnd` 才是 188 KB 闸的判据。')
print('    c6 在 NB=1024 下 ubEnd=%d（%.1f%%），闸余量 %d B ⇒ 不会因 UB 超限退回标量链。'
      % (layout(2, False, 1024)[1], 100.0 * layout(2, False, 1024)[1] / CAP, CAP - layout(2, False, 1024)[1]))
