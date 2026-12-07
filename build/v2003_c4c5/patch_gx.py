# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2003-c4c5-xband/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8').read()

old = '''    // 压实目标（全部是 `RadiusCellExactFast` 期间的死区）
    LocalTensor<float> gX = u.serial;
    LocalTensor<float> gY = u.plane(0);
    LocalTensor<float> gZ(TPosition::VECCALC, 36*1024, 1024);
    LocalTensor<int32_t> qi(TPosition::VECCALC, 34*1024, 512);'''

new = '''    // 压实目标（选址纪律见下：**只要"每核只造一次"的表都不许碰**）
    //   `gX`：`u.work` 的**顶段** `[148K,152K)`。① 不取 `u.serial` —— 那是 j 值表，L~2444 在 cell 循环
    //     **外**只造一次，覆盖后 ≫第 2 格≪ 起 id 列全错（命中数对、id 错，最阴的一种症状）；
    //     ② `u.work` 自身只用 `[0, (qb-1)*kk + nh)`：`qb*kk <= 512`、`nh <= gcn <= GCAP = 960`
    //     ⇒ 尾部写不超过 lane 1408 < 3072（本缓冲起点），留 1664 lane 隔离带。
    LocalTensor<float> gX(TPosition::VECCALC, 148*1024, 1024);
    //   `gY`/`gid`：`u.plane(0)` 的 `[16K,20K)` / `[20K,24K)`（见下方 `gid` 的注释）
    LocalTensor<float> gY = u.plane(0);
    //   `gZ`：`u.plane(2)` 的尾段 `[36K,40K)`（`iT1B` 只用 `[32K,34K)`、`qi` 用 `[34K,36K)`）
    LocalTensor<float> gZ(TPosition::VECCALC, 36*1024, 1024);
    LocalTensor<int32_t> qi(TPosition::VECCALC, 34*1024, 512);'''

assert s.count(old) == 1, s.count(old)
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('gX moved off u.serial')
