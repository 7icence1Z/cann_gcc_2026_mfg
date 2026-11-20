# -*- coding: utf-8 -*-
"""v379 第十二轮：把批宽从固定 16 槽改成 `nvu>>7` 槽（在生成器里加第 10 处补丁）。

为什么必须改：冲刷用 `GatherMask(sel, ixs, ...)` 取"槽 lane 号"，而 `ixs` 只是**点号表**、
且被第 161 炮截断到 `ntab = min(NB, n)`；`ixs[lane] = 4*lane` 只在 `lane < ntab` 时成立。
16 个 128 宽固定槽会用到 lane 2047 ⇒ n<2048 时表尾未填，真命中被压成 `sel = 0`
（实测 n=1025 时有 4 个真命中落在 lane 1059/1290/1674/1932）。
⇒ 批宽 `Q = min(16, nvu>>7)` ⇒ 已用 lane 恒 `< 128*Q <= nvu <= ntab`，表必然够用：
既不多造一次表（那是第 161 炮刚砍掉的 17 µs），也不靠"铺毒"去掩盖真命中。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

# 1) 冲刷触发改成 qlim（只改 patch-8 的新文本那一处）
a = '                        if (pnseg >= 16u) { RP_FLUSH(); }'
assert t.count(a) == 1, t.count(a)
t = t.replace(a, '                        if (pnseg >= qlim) { RP_FLUSH(); }')

# 2) 注释腾字节：槽宽说明的后半句不再成立（批宽已随之变化）
a = '                        switch (pnseg) {             // 槽宽 128 lane = 512 B；c_q 期望 51/sd 7 ⇒ 8 倍余量'
assert t.count(a) == 1
t = t.replace(a, '                        switch (pnseg) {             // 槽宽 128 lane = 512 B')

# 3) 新增第 10 处补丁：qlim 声明（紧随 al，模板里只有一处）
anchor = "# ---------------------------------------------------------------- 9) 收尾冲刷"
assert t.count(anchor) == 1
newblock = '''# ---------------------------------------------------------------- 10) 批宽上限
sub1("""            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐""",
     """            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐
            // [v379] 批宽上限：128*Q <= nvu <= ntab ⇒ 冲刷里 ixs[lane] = 4*lane 恒有效
            const uint32_t qlim = (nvu >= (uint32_t)NB) ? 16u : (uint32_t)(nvu >> 7);""", '10 批宽')

'''
t = t.replace(anchor, newblock + anchor)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched')
