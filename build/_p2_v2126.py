# -*- coding: utf-8 -*-
"""把 build/v2126_verify.py 的判据从"L5b 生效"改成"L5b 已否决回滚、只留 L5a"。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2126_verify.py'
s = io.open(P, encoding='utf-8', newline='').read()

pairs = [
    (
        "本包只动 `op_kernel/radius.cpp` 的四处（host / 两个 tiling 头逐字节不变）：\n"
        "  L1   L4640 `bulk = ccnt & ~15` → `ccnt & ~7`（fp16 池装填的逐 run 标量尾减半）\n"
        "  L1b  L4693 批内槽宽 `as = ceil256(al)` → `ceil64(al)`（c4 al=192 时每批 lane 少 25% 填充）\n"
        "  L5a  L4066 删 `syncAll() // #1b`（纯本地标量段，无共享 GM 写后读）\n"
        "  L5b  L5037 读 cnt 提到 `#4` 之前并删 `#5`（40 核只读自己区间 ⇒ #4 兼任）\n"
        "  ⇒ `syncAll()` 由 8 处（7 道 + #6 kW 专属）降到 6 处（5 道 + #6）。\n",
        "本包只动 `op_kernel/radius.cpp` 的三处（host / 两个 tiling 头逐字节不变）：\n"
        "  L1   L4640 `bulk = ccnt & ~15` → `ccnt & ~7`（fp16 池装填的逐 run 标量尾减半）\n"
        "  L1b  L4693 批内槽宽 `as = ceil256(al)` → `ceil64(al)`（c4 al=192 时每批 lane 少 25% 填充）\n"
        "  L5a  L4066 删 `syncAll() // #1b`（纯本地标量段，无共享 GM 写后读）\n"
        "  L5b  **已实证否决并回滚**（原提案：读 cnt 提到 `#4` 之前、删 `#5`）：\n"
        "       `q0 = (q0r/qa)*qa`（L3820 向下取整）⇒ 阶段 6 的读区间含邻核的 `qa` 个查询，\n"
        "       `#4` 必须留在读之前；本机 40 线程驱动实测该改动 A/B **逐次不可复现** ⇒ 回滚。\n"
        "  ⇒ `syncAll()` 由 8 处（7 道 + #6 kW 专属）降到 **7 处（6 道 + #6）**。\n",
    ),
    (
        "   - `syncAll()` 计数 = 6（父包 8）、`bulk = ccnt & ~7` 出现 1 次且 `ccnt & ~15` 消失、\n"
        "     `as` 的 63 对齐出现 1 次且 255 对齐只剩另外两处无关臂、读 cnt 的 DMA 在 `#4` 之前、`// #5` 消失。\n",
        "   - `syncAll()` 计数 = 7（父包 8）、`bulk = ccnt & ~7` 出现 1 次且 `ccnt & ~15` 消失、\n"
        "     `as` 的 63 对齐出现 1 次且 255 对齐只剩另外一处无关臂、阶段 6 的 cnt 读 + `#5` 段与父包**逐字相同**。\n",
    ),
    ("    if ns_new != 6 or ns_par != 8:", "    if ns_new != 7 or ns_par != 8:"),
    (
        "        fail('0c syncAll 计数不对：本包=%d（期望 6）父包=%d（期望 8）' % (ns_new, ns_par))",
        "        fail('0c syncAll 计数不对：本包=%d（期望 7）父包=%d（期望 8）' % (ns_new, ns_par))",
    ),
    (
        "        print('  0c syncAll() 8 → 6（#1/#2/#2b/#3/#4 共 5 道 + #6 kW 专属 1 道）')",
        "        print('  0c syncAll() 8 → 7（#1/#2/#2b/#3/#4/#5 共 6 道 + #6 kW 专属 1 道）')",
    ),
    (
        "0e L1b：255 对齐应只剩另外两处无关臂",
        "0e L1b：255 对齐应只剩另外一处无关臂",
    ),
]

for a, b in pairs:
    assert a in s, a[:60]
    s = s.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok, %d B' % len(s.encode('utf-8')))
