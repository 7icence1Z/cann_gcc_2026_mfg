# -*- coding: utf-8 -*-
# 只删「注释行 / 空行」，绝不碰任何代码行；每一段都断言被删行全是注释或空行。
import os, sys

SRC = 'build/v2026_grand/blk/csr_block.txt'
DST = 'build/v2026_grand/blk/csr_block_trim.txt'
ls = open(SRC, encoding='utf-8', newline='').read().split('\n')
orig_bytes = len('\n'.join(ls).encode())

# (1-based inclusive line range, replacement lines) —— None 表示整段删除
EDITS = [
    # 大标题：逐 op 对照已整块搬进本包 NOTES.md §2，代码里只留索引
    (1, 18, [
        '// ============ [v2023] `RadiusGlobalCSR`：阶段 3 直方图 / 阶段 5 铺池 / 阶段 5 写 out1 /',
        '//   阶段 6 写 out0 四条「纯标量 + 纯屏障」开销换成向量 + DMA（唯一机制变量）。',
        '//   输出与 v2020 逐字节相同；新增门只有 `o1` 的 64 B 对齐与 `n <= 2^24`；`SyncAll` 仍 7 道。',
        '//   血统 / 机制 / 逐 op 对照 / 反证条件：见本包 `NOTES.md` §2。',
    ]),
    (48, 51, [
        '    // ===== [v2023] 整行写回缓冲：`row32` 落空闲尾 `[172544, 180736)`（UB 峰值不变）；',
        '    //   `row64` 不另开槽 = `u.hits` 的 int64 视图（2048 lane = kk 上限）。',
    ]),
    (53, 54, [
        '    //   `hblk` = 阶段 3 一次读 8 行的中转（8*C float），**铺在 `ppx`+`ppy` 的地址上** ⇒ UB 零增长。',
    ]),
    (56, 57, [
        '    // [v2023] `Duplicate<int64_t>` 真机不支持 ⇒ 整行加宽写只能 `Duplicate(int32)+Cast`（v809 8/8 已证）。',
    ]),
    (288, 291, [
        '    // ================= 阶段 3：读 40 行直方图（一次 8 行 DMA）→ 全局格表 + 本核偏移（40 核同值） =================',
    ]),
    (344, 345, [
        '    // ---- [v2020] 全局 `poolBad` 门已删除（拥挤格改在阶段 5 逐格兜底）；屏障 #2b 保留：',
        '    //   40 核一律 7 次 `SyncAll`、全部无条件执行（死锁契约与 v2013 逐字相同）。----',
    ]),
    (394, 400, [
        '    // ================= 阶段 5：按格处理（本核拥有 C/40 个格）→ 出 out1 行 + cnt → sync#4 =================',
        '    //   池按格主序铺一次；每查询整池向量算 d2 → `CompareScalar` → `GatherMask` 抽真实命中的 j，',
        '    //   再「升序插入 + 满 K 后与末位比较剪枝」取前 K ⇒ 输出恒为 j 升序 = 全局扫描序 first-K。',
    ]),
    (432, 435, [
        '            // ---- [v2023] 池铺一次：整段 `[0, al)` 先一次性投毒，循环里只发 `DataCopyPad`',
        '            //   （DMA 只写各自 `[wr, wr+ccnt)`，互不重叠 ⇒ 语义逐位不变；9 邻格 36+18 → 4+2）。',
    ]),
    (487, 490, [
        '                    // ===== [v2023] 整行写回 `o1`：`Duplicate`(int32) + 标量插入 + `Cast` + 1 次 DMA',
        '                    //   （插入排序全在 int32 槽，不经 float 中转 ⇒ 零精度风险；`nhx == 0` 自动落成整行 -1）。',
    ]),
    (551, 552, [
        '                    // [v2023] 同一条整行写回：命中 j 先落 int32 行缓冲，最后 `Cast`+**1 次** DMA 落盘。',
    ]),
    (611, 614, [
        '    // ===== [v2023] 整行写回 `o0`：`Duplicate`(int32) ×2 + `Cast` + 1 次 DMA =====',
        '    //   向量写按 32 B 落盘 ⇒ `Duplicate` 长度必须 8 的倍数：全命中一次 `Duplicate`；否则整行 `-1`',
        '    //   + `Duplicate(qi, cntA)`（`cntA=(cnt+7)&~7`）+ 把 `[cnt, cntA)` 至多 7 个标量补回 -1。',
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
print('block bytes: %d -> %d  (saved %d)' % (orig_bytes, len(text.encode()), orig_bytes - len(text.encode())))
