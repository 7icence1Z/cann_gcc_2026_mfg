# -*- coding: utf-8 -*-
"""v717 第二刀：SP_CH/SP_CEMAX 回到 1024（建表分块数仍是 8），把读入期的 rw/ix 叠进 oSC 那块
（时间不重叠：rw/ix 只在第 3 段活、fA/fB/fC/hl 只在第 4 段以后活）⇒ ubEnd 不变而建表税减半。"""
import hashlib
import io

p = r'ops\radius\v717-spfix\op_kernel\radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t

# ---- 常量：CE/CH 回 1024 ----
pairs = [
    ('constexpr int64_t SP_CEMAX = 512;   // 单 cell 点数上限（= 查询期按 cell 取道的宽度）',
     'constexpr int64_t SP_CEMAX = 1024;  // 单 cell 点数上限（= 查询期按 cell 取道的宽度）'),
    ('constexpr int64_t SP_CH    = 512;   // 建表分块点数（UB 里一次处理多少个点）',
     'constexpr int64_t SP_CH    = 1024;  // 建表分块点数（UB 里一次处理多少个点）'),
]
for a, b in pairs:
    assert t.count(a) == 1, a
    t = t.replace(a, b)

# ---- 布局：rw/ix 叠进 oSC ----
old = """    const uint32_t oRW  = cur; cur = ((cur + (uint32_t)(SP_CH * DD * 4) + 255u) & ~255u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(SP_CH * 4) + 255u) & ~255u);
    const uint32_t oBM  = cur; cur = ((cur + 1280u + 255u) & ~255u);    // 256 字 + 1 字读出余量
    const uint32_t oMK  = cur; cur = ((cur + 512u + 255u) & ~255u);
    const uint32_t oCNT = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oST  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oCU  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oSC  = cur; cur = ((cur + 10240u + 255u) & ~255u);   // 3*CE + SCAN"""
new = """    const uint32_t oBM  = cur; cur = ((cur + 1280u + 255u) & ~255u);    // 256 字 + 1 字读出余量
    const uint32_t oMK  = cur; cur = ((cur + 512u + 255u) & ~255u);
    const uint32_t oCNT = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oST  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oCU  = cur; cur = ((cur + 64u * 4u + 255u) & ~255u);
    const uint32_t oSC  = cur; cur = ((cur + 16384u + 255u) & ~255u);   // 3*CH + SCAN（见下）
    //   **时间不重叠复用**：第 3 段（GM 读入）只用 `rw`（8192 B，占 [oSC, oSC+8192)）与
    //   `ix`（4096 B，占 [oSC+8192, oSC+12288)）；第 4 段起才用 `fA/fB/fC/hl`（占满 16 KB）。
    //   两段之间有一道 `PipeBarrier<PIPE_ALL>` ⇒ 省 12 288 B（等价于把 UB 水位从 161 KB 压到 149 KB）。
    const uint32_t oRW  = oSC;
    const uint32_t oIX  = (uint32_t)(oSC + (uint32_t)(SP_CH * DD * 4));"""
assert t.count(old) == 1
t = t.replace(old, new)

# ---- 读入段结束后补一道全屏障（复用同一块 UB 的前提）----
old2 = """        Gather(x1all[(uint32_t)cb], rw, ixu, 4u, (uint32_t)valid);
        PipeBarrier<PIPE_V>();
    }

    // ---------------- 4. 包围盒"""
new2 = """        Gather(x1all[(uint32_t)cb], rw, ixu, 4u, (uint32_t)valid);
        PipeBarrier<PIPE_V>();
    }
    PipeBarrier<PIPE_ALL>();   // `rw`/`ix` 已读完；下面 `fA/fB/fC/hl` 复用同一块 UB

    // ---------------- 4. 包围盒"""
assert t.count(old2) == 1
t = t.replace(old2, new2)

# ---- 头注释的 UB 账单 ----
i = t.index('// UB（256 B 对齐，单位 B）')
j = t.index('\n', t.index('ubEnd = 152576 B'))
head = """// UB（256 B 对齐，单位 B）：oX0 0/33024、oX1 33024/33024（各 8256 f = n + 64 补位）、
//   oSID 66048/34816（8704 i32 = n + 8*nc 填充，存点字节偏移 `origId*4`，cell 主序）、
//   oTAB 100864/32768（常量表 `e*4`）、oBM 133632/1280、oMK 134912/512、oCNT/oST/oCU 各 256
//   （135424/135680/135936）、oSC 136192/16384（fA/fB/fC/hl 各 4096；读入期的 rw/ix 也在这块里）
//   ⇒ **ubEnd = 152576 B（79.2% of 192 KB = 149.0 KB；距 188 KB 闸 34 KB）**。
//   ⚠️ 非 c6 格在**算偏移之前**就 `return false`（四条闸）⇒ 不抬高任何其它格的 UB 水位。"""
t = t[:i] + head + t[j:]

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'), 'md5', hashlib.md5(raw).hexdigest().upper())
for pat in ['SP_CEMAX = 1024', 'SP_CH    = 1024', 'const uint32_t oRW  = oSC;', 'ubEnd = 152576 B']:
    print(('OK  ' if pat in t else 'MISS'), pat, t.count(pat))
