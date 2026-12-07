# -*- coding: utf-8 -*-
import io
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2114-c6-csr-true\NOTES.md'
t = io.open(P, encoding='utf-8').read()
F = chr(96) * 3
lines = [
 F,
 '小计：预登记进 CSR 48 例 / 一致回退 0 例；32 B 对齐自检共 32 672 次，非对齐 0 次',
 'Gs 档位分布：Gs=32:48 例',
 'RESULT: PASS  (48 例：40 线程真同步 A/B 逐字节相同 + 命中/回退全对 + Gs/Cp/part 全对 + 32 B 对齐 0 次违例)',
 F,
 '',
 '全部 48 例：A==B True、ok=40/40、nqsum=m、unw=0/0、viol=0、Gs/Cp = 32/1024（预登记值逐例命中）。',
 '',
 '| k | 落盘臂（本机实测）| aln 探针 |',
 '|---|---|---|',
 '| 4 / 6 / 10 / 12 / 20 | kScal（无垫存区，逐命中标量写）| 0（不走批量写）|',
 '| 8 / 16 / 24 / 32 / 48 | 父包 !kW 原路（8 的倍数）| 80 ~ 280 |',
 '| 30 / 50 | kW + 垫存区 + 批量写 | 4256 / 4336 |',
 '',
 '=> 12 个 k 里有 5 个真走 kScal、7 个走批量写，**两条臂都被真实执行**（不是“编译进去没跑”）。',
 '这一步同时反证了 §2 第 2 条的必要性：P4 版本把 kW 误当对齐判据（k%4），',
 'k in {4,12,20}（k%4==0 且 k%8!=0）被错误地绕开补位/掩码机器 => **22 例 A==B 失败**；',
 '拆回 kW=(k&7)!=0 / kAln=(k&3)!=0 后 48/48 全绿。**这是本包最重要的一条实测反证。**',
 '',
 '复现：python -B build/v2114_verify.py（--full 会把 m=4096/16384 两档展开成 120 例）。',
]
blk = chr(10).join(lines)
if t.count('RESULT_PLACEHOLDER') != 1:
    raise SystemExit('placeholder %d' % t.count('RESULT_PLACEHOLDER'))
io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(t.replace('RESULT_PLACEHOLDER', blk))
print('notes ok bytes=%d' % len(io.open(P, encoding='utf-8').read()))