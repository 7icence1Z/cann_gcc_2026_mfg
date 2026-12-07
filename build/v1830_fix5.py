# -*- coding: utf-8 -*-
# v1830-c6bin2 第二个 bug：压实时"每 chunk 把运行指针上取整到 8"而数桶趟是精确累加
#   ⇒ 多 chunk 时容量（round_up8(精确总数)）< 压实末位 ⇒ 溢出到下一个桶的区域。
#   修法：压实的运行指针也**精确前进** `cntb[b] += sv`。区域容量仍是 round_up8(总数)，
#   最后一次写的 32 B 尾块落在 `align8(总数)` ≤ 容量内（桶基址 8 对齐 ⇒ 32 B 边界不越区）。
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'

s = io.open(SRC, encoding='utf-8', newline='').read()
old = '''            cntb[b] = (int32_t)(((cntb[b] + (int32_t)sv) + 7) / 8 * 8);   // 运行指针也保持 8 对齐'''
new = '''            // 运行指针**精确**前进（与数桶趟逐字同）⇒ 末位 = 精确总数 ≤ 容量 round_up8(总数)。
            //   千万不能在这里上取整：多 chunk 时每 chunk 都上取整会把末位推到容量之外（v1830 第二按 bug）。
            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);'''
assert s.count(old) == 1, s.count(old)
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new, 1))
print('compaction pointer: exact advance')
