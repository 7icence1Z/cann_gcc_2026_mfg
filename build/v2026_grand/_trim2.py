# -*- coding: utf-8 -*-
# 第二轮：只删/压缩注释行与空行，绝不碰代码行。
import sys

SRC = 'build/v2026_grand/blk/csr_block_trim.txt'
DST = 'build/v2026_grand/blk/csr_block_trim2.txt'
ls = open(SRC, encoding='utf-8', newline='').read().split('\n')
orig = len('\n'.join(ls).encode())

EDITS = [
    (95, 96, ['    // [v2023] `pSJ` 把点号 j 存成 float（`(float)(int32_t)j`）⇒ 要求 `n <= 2^24`（超出交给通用臂）。']),
    (101, 102, ['    // [v2023] 整行写回改成 `DataCopyPad` 一次写 `kk*8` B ⇒ `o1` 也须 64 B 对齐（与 `o0` 同口径）。']),
    (105, 106, ['    // [v2023] `kk8` = 整行 lane 数（`a.k` 已由入场门保证是 8 的倍数）⇒ 32 B/64 B 对齐天然满足。']),
    (319, 321, [
        '    // ---- 池容量门（只读 sync#2 之后无人写过的全局直方图 ⇒ 40 核同值）+ 封口 #2b（无条件）----',
        '    //   ⚠️ 回退后本核立刻写 out0 ⇒ 若还有慢核在读直方图，判据就逐核不同 ⇒ 一半退一半进 ⇒ 屏障死锁。',
    ]),
    (329, 331, [
        '    // ================= 阶段 4：点重排 + 查询重排 → sync#3 =================',
        '    //   ⚠️ 跨核写只许**标量 GM 存**（`DataCopyPad` 的 32 B 粒度会让每 (格,核) 块多 ≤7 lane ⇒ 池放大）。',
    ]),
    (613, 615, ['// 显式实例化锚：让 4 个 DD/FP16 组合的函数体一定被编译（本地门禁只编 CORE 段，`Process()` 不在其中）。']),
]

def is_cmt(l):
    s = l.strip()
    return s == '' or s.startswith('//')

for a, b, rep in EDITS:
    for i in range(a, b + 1):
        if not is_cmt(ls[i - 1]):
            raise SystemExit('NOT a comment line at L%d: %r' % (i, ls[i - 1]))

out = list(ls)
for a, b, rep in sorted(EDITS, key=lambda x: -x[0]):
    out[a - 1:b] = rep
text = '\n'.join(out)
open(DST, 'w', encoding='utf-8', newline='\n').write(text)
print('block bytes: %d -> %d (saved %d)' % (orig, len(text.encode()), orig - len(text.encode())))
