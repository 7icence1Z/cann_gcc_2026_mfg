# -*- coding: utf-8 -*-
# 第四轮：最后一点注释压缩（代码行零改动），把 4 文件总量压到 379.5 KB 以下。
SRC = 'build/v2026_grand/blk/csr_block_trim3.txt'
DST = 'build/v2026_grand/blk/csr_block_trim4.txt'
ls = open(SRC, encoding='utf-8', newline='').read().split('\n')
orig = len('\n'.join(ls).encode())

EDITS = [
    (222, 224, [
        '    // 封口 #1b（无条件）：`bad` 只读 sync#1 之后**无人写过**的 gBB ⇒ 40 核同值；',
        '    //   但回退会立刻写 out0（与碎片刷写区重叠）⇒ 必须先全员到齐，再允许任何人 `return false`。',
    ]),
    (314, 315, [
        '    // ---- 池容量门（只读 sync#2 之后无人写过的全局直方图 ⇒ 40 核同值）+ 封口 #2b（无条件）----',
        '    //   ⚠️ 回退后本核立刻写 out0 ⇒ 若还有慢核在读直方图，判据就逐核不同 ⇒ 一半退一半进 ⇒ 屏障死锁。',
    ]),
    (317, 318, [
        '    // ---- [v2020] 全局 `poolBad` 门已删除（拥挤格在阶段 5 逐格兜底）；屏障 #2b 保留 ⇒ 40 核一律 7 次 `SyncAll` ----',
    ]),
    (481, 482, [
        '                    //   `Cast`(V) → `DataCopyPad`(MTE3) 跨队列，`PIPE_V` 管不到 ⇒ 必须显式 V_MTE3 事件对（v1975 实锤）。',
    ]),
    (487, 488, [
        '                    //   `row64` 是 `u.hits` 的 int64 视图 ⇒ MTE3 读完后下一查询的 `GatherMask` 才能覆写 `hits`（WAR）。',
    ]),
    (571, 572, [
        '    //   向量写按 32 B 落盘 ⇒ `Duplicate` 长度必须是 8 的倍数：全命中 1 次 `Duplicate`；否则整行 -1 +',
        '    //   `Duplicate(qi, cntA)`（`cntA=(cnt+7)&~7`）+ 把 `[cnt, cntA)` 最多 7 个标量补回 -1。',
    ]),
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
