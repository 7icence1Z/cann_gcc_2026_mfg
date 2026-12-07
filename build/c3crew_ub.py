# -*- coding: utf-8 -*-
# c3crew: 复算 RadiusGridScan 的 UB 布局（v2335 L830-855 逐行照抄），
# 只为回答两个问题：
#   ① NB=2048 时 wOK 是否成立（burst sink 开着）
#   ② NB=4096 时 ubEnd/wEnd 各是多少；若要 4096 还要多少余量
# 只读源码常量，不做任何设备侧断言。

def r63(x):
    return (x + 63) & ~63


def layout(NB, DD, FP16, QM=512, WSLOT=4096, GM_PLANE=0):
    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32
    cur = 0
    oMK = cur; cur = r63(cur + LV_MK)
    oC0 = cur; cur = r63(cur + NB * 4)
    oC1 = cur; cur = r63(cur + NB * 4)
    oC2 = cur; cur = r63(cur + (NB if DD == 3 else 1) * 4)
    oD2 = cur; cur = r63(cur + NB * 4)
    oTT = cur; cur = r63(cur + NB * 4)
    oIX = cur; cur = r63(cur + NB * 4)
    oIXB = cur; cur = r63(cur + (0 if GM_PLANE else NB * 4))
    oRAW = cur; cur = r63(cur + (0 if GM_PLANE else NB * DD * 4))
    oRAWH = cur; cur = r63(cur + (NB * DD * 2 if (FP16 and not GM_PLANE) else 0))
    oQY0 = cur; cur = r63(cur + QM * 4)
    oQY1 = cur; cur = r63(cur + QM * 4)
    oQY2 = cur; cur = r63(cur + (QM if DD == 3 else 1) * 4)
    oQCT = cur; cur = r63(cur + QM * 4)
    oQFL = cur; cur = r63(cur + QM * 4)
    ubEnd = cur
    oW0 = r63(ubEnd)
    oW1 = oW0 + WSLOT * 8
    wEnd = oW1 + WSLOT * 8
    return dict(NB=NB, LV_MK=LV_MK, ubEnd=ubEnd, wEnd=wEnd,
                wOK=(wEnd <= 188 * 1024), ubOK=(ubEnd <= 188 * 1024),
                slack=188 * 1024 - wEnd, oW0=oW0)


print('c3 = DD2 / FP16=1 / QM=512')
for NB in (2048, 4096):
    for WSLOT in (4096, 1024):
        r = layout(NB, 2, 1, WSLOT=WSLOT)
        print('  NB=%-5d WSLOT=%-5d ubEnd=%7d wEnd=%7d ubOK=%d wOK=%d slack=%+d'
              % (NB, WSLOT, r['ubEnd'], r['wEnd'], r['ubOK'], r['wOK'], r['slack']))
print()
print('列一下各槽偏移（NB=4096 / WSLOT=1024）')
r = layout(4096, 2, 1, WSLOT=1024)
for k in ('LV_MK', 'ubEnd', 'oW0', 'wEnd', 'slack'):
    print('  %-6s %d' % (k, r[k]))
