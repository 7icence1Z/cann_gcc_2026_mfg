# -*- coding: utf-8 -*-
"""把 build/v2126_verify.py 的抬头改成"只留 L1b + L5a，L1 / L2 / L5b 已否掉"。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2126_verify.py'
s = io.open(P, encoding='utf-8', newline='').read()

a1 = (
    "本包只动 `op_kernel/radius.cpp` 的三处（host / 两个 tiling 头逐字节不变）：\n"
    "  L1   L4640 `bulk = ccnt & ~15` → `ccnt & ~7`（fp16 池装填的逐 run 标量尾减半）\n"
    "  L1b  L4693 批内槽宽 `as = ceil256(al)` → `ceil64(al)`（c4 al=192 时每批 lane 少 25% 填充）\n"
    "  L5a  L4066 删 `syncAll() // #1b`（纯本地标量段，无共享 GM 写后读）\n"
)
b1 = (
    "本包只动 `op_kernel/radius.cpp` 的**两处**（host / 两个 tiling 头逐字节不变）：\n"
    "  L1b  L4706 批内槽宽 `as = ceil256(al)` → `ceil64(al)`（c4 al=192 时每批 lane 少 25% 填充）\n"
    "  L5a  L4068 删 `syncAll() // #1b`（纯本地标量段，无共享 GM 写后读）\n"
    "  L1   **已否掉并回滚**：`bulk = ccnt & ~7` 违反 32 B 粒度（按源 dtype half 数 = 16 half）。\n"
    "  L2   **结构上不成立**：3 个相邻格早已被 M1 游程合并成 1 次 issue，见 NOTES §2。\n"
)
assert a1 in s
s = s.replace(a1, b1)

a2 = (
    "0) **门控零漂移 + 四处改动到位（静态）**\n"
    "   - `op_host/radius.cpp` 与父包去注释后逐字相同；kernel 的四条形状闸与父包同形；\n"
    "   - `syncAll()` 计数 = 7（父包 8）、`bulk = ccnt & ~7` 出现 1 次且 `ccnt & ~15` 消失、\n"
    "     `as` 的 63 对齐出现 1 次且 255 对齐只剩另外一处无关臂、阶段 6 的 cnt 读 + `#5` 段与父包**逐字相同**。\n"
)
b2 = (
    "0) **门控零漂移 + 两处改动到位 / 三处已回滚（静态）**\n"
    "   - `op_host/radius.cpp` 与父包去注释后逐字相同；kernel 的五条形状闸与父包同形；\n"
    "   - `syncAll()` 计数 = 7（父包 8）；`as` 的 63 对齐恰 1 处、255 对齐只剩另外 1 处无关臂；\n"
    "     `bulk = ccnt & ~15` 与父包一致（L1 已回滚）、阶段 6 的 cnt 读 + `#5` 段与父包**逐字相同**（L5b 已回滚）。\n"
)
assert a2 in s
s = s.replace(a2, b2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok %d B' % len(s.encode('utf-8')))
