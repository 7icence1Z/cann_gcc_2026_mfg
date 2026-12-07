import io

P = r'ops\radius\v2157-c6-csr-optc\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

NEW = '''    // ===== [v2157 · KEYFIX2] `kW` 写回整块删除（垫存区随之删除，`stB` 恒 0）=====
    //   上一版的做法：阶段 5 把行垫进 GM（`rst` 槽、`rst*4` 字节对齐），阶段 6 按周期掩码压成
    //   `kk` 槽紧行、**按排序位置** `q0+tb` 连续写回 —— 这里有两个致命缺陷：
    //     ① 垫存区用**查询 id** 当行号写、却用**排序位置**读回（`u.qif` 是「位置 -> id」置换）
    //        ⇒ 下标 `(qi - q0)` 可负，`(uint32_t)` 回绕成 ~17 GB 偏移 ⇒ 真机 SIGSEGV
    //        （本地 256/1024/5 复现：`qi=198 q0=204`）；
    //     ② `out` 的第 1 面是**按查询 id** 索引的（判题 golden 逐查询写），按位置连续写回
    //        在 `qi != pos` 时整段错行。
    //   现在阶段 5 直接逐行写 id 行（`RadiusRow64Out` 处理任意字节相位），不再需要垫存区、
    //   不再需要 `#6` 屏障（垫存区消失后 `b0` 的 `[0,gO)` 只由本阶段的 o0 行写占用）。
'''

mark = '    // ===== [v2066] kW 写回'
i = s.find(mark)
assert i > 0, 's6 block marker not found'
j = s.find('        syncAll();                       // #6', i)
assert j > 0, 'sync6 not found'
k = s.find('\n    }\n', j)
assert k > 0, 'block end not found'
s = s[:i] + NEW + s[k + 8:]

# stB 恒 0：垫存区已不存在
OLD_STB = '''    const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)nqMax + 31ull) & ~31ull) : 0ull;'''
NEW_STB = '''    //   [v2157 · KEYFIX2] 垫存区整块删除 ⇒ `stB` 恒 0（原式 `4*rst*nqMax` 及其容量闸一并作废）
    const uint64_t stB = 0ull;'''
assert s.count(OLD_STB) == 1
s = s.replace(OLD_STB, NEW_STB)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok bytes', len(s.encode('utf-8')))
