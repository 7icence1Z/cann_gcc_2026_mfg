# -*- coding: utf-8 -*-
# 压缩 v2277 新臂的注释，腾出 389 000 B 总预算
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s.encode())

OLD = """    // ================= [v2277 FIX] 本臂专用无重叠分区（DD==2）=================
    // 事故：`hblk` = {oPX, 8*1024} 横跨 32 768 B ⇒ **完全盖住 ppx+ppy**；
    //       `cidA..cidE` = {oPZ + k*pblk*4} ⇒ 盖住 ppz；`spB` 盖住 cAcc/qAcc。
    //       于是 P2 里 `resJ` 一写就把 `r8x/r8y` 坡道（= cidA/cidB）替换成**点号**，
    //       下一轮 `Gather` 拿点号当**字节偏移**去读 `u.raw` ⇒ 野读 ⇒ 0xC0000005（40 线程随机崩）。
    // 纪律：本臂只用自己的裸偏移，一个 `u.xxx` 命名平面都不用（本臂先跑，9 张表全死）。
"""
NEW = """    // ================= [v2277 FIX] 本臂专用无重叠分区（DD==2）=================
    // 事故：hblk 盖 ppx+ppy、cidA..E 盖 ppz、spB 盖 cAcc ⇒ resJ 把 r8x/r8y 坡道换成点号
    //       ⇒ Gather 拿点号当字节偏移 ⇒ 0xC0000005。故本臂只用裸偏移，不碰 u.xxx 命名平面。
"""
assert s.count(OLD) == 1
s = s.replace(OLD, NEW, 1)

# 分区表：只留清单，去掉重复说明
OLD2 = """    //   [30720,  32768) poolJ 512i
"""
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('delta %+d -> %d B' % (len(s.encode()) - n0, len(s.encode())))
