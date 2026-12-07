# -*- coding: utf-8 -*-
# 第三轮：继续只压缩注释（代码行零改动）。
SRC = 'build/v2026_grand/blk/csr_block_trim2.txt'
DST = 'build/v2026_grand/blk/csr_block_trim3.txt'
ls = open(SRC, encoding='utf-8', newline='').read().split('\n')
orig = len('\n'.join(ls).encode())

EDITS = [
    (1, 4, [
        '// ============ [v2023] `RadiusGlobalCSR`：阶段 3 直方图 / 阶段 5 铺池 / 阶段 5-6 整行写回 ============',
        '//   四条「纯标量 + 纯屏障」开销换成向量 + DMA。输出与 v2020 逐字节相同；新增门只有 `o1` 的 64 B',
        '//   对齐与 `n <= 2^24`；`SyncAll` 仍 7 道。血统 / 机制 / 反证条件见本包 `NOTES.md` §2。',
    ]),
    (34, 35, [
        '    // ===== [v2023] 整行写回缓冲：`row32` 落空闲尾 `[172544,180736)`；`row64` = `u.hits` 的 int64 视图 =====',
    ]),
    (367, 370, [
        '    // ================= 阶段 5：按格处理（本核拥有 C/40 个格）→ 出 out1 行 + cnt → sync#4 =================',
        '    //   池按格主序铺一次；整池向量 `CompareScalar`+`GatherMask` 抽真实命中 j，再「升序插入 + 满 K 剪枝」',
        '    //   ⇒ 恒为 j 升序 = 全局扫描序 first-K。',
    ]),
    (402, 403, [
        '            // ---- [v2023] 池铺一次：整段 `[0, al)` 先投毒，循环里只发 `DataCopyPad`（各写 `[wr, wr+ccnt)`，不重叠）----',
    ]),
    (455, 456, [
        '                    // ===== [v2023] 整行写回 `o1`：`Duplicate`(int32) + 标量插入 + `Cast` + 1 次 DMA（全在 int32 槽）=====',
    ]),
    (552, 553, [
        '                    // [v2023] 整行 -1：`Duplicate` + `Cast` + **1 次** DMA（v2020 是 `kk` 次标量 GM 存）。',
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
