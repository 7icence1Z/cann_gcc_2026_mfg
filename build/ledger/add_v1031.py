# -*- coding: utf-8 -*-
"""Append the v1031-netdel row to build/shotlog.tsv (readings only; row was missing)."""
import io, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
while not os.path.exists(os.path.join(ROOT, 'FACTS.md')):
    ROOT = os.path.dirname(ROOT)
LOG = os.path.join(ROOT, 'build', 'shotlog.tsv')

SID = '6b06ed0b85ad43bbe01f6918'

raw = io.open(LOG, 'rb').read()
assert b'\r' not in raw, 'shotlog has CR'
txt = raw.decode('utf-8')
assert txt.endswith('\n'), 'shotlog does not end with newline'
assert SID not in txt, 'v1031 row already present'

US = '10.797 / 7.263 / 191.404 / 593.142 / 265.675 / 625.252 / 10.957 / 7.743'

NOTE = (
    '[TAB 造表倍长 + S2 GatherMask calCount 截断 + S3 nb1 就地取 y + NET 净删，'
    '内核 133 386 B = 净 -677 B] 8/8 Pass prec=1，衍生均分 **29.06 < 在榜 33.59（-4.536）**，'
    '是本轮最贵的一发负结果。逐格 d_us：'
    'c1 +1.947(+22.0%) / c2 +0.023(+0.3%) / c3 +121.650(+174.4%) / c4 +8.154(+1.4%) / '
    'c5 -0.963(-0.4%) / c6 +239.478(+62.1%) / c7 +1.974(+22.0%) / c8 +0.446(+6.1%)。'
    '**c2 是干净对照**：它走 RadiusRunSegVecF32（独立函数，v940 L1774），新代码一次都没执行 ⇒ +0.3% 在噪声内 '
    '⇒ 全部伤害锁定在 RadiusGridScan 内部，不是窗口、不是体积。'
    '**S3 定价：一次 GM 标量读 ≈280 cycle**（旧预算按 60，错 4.7 倍）。c1 与 c7 同 shape 只差 dtype，'
    '两格 +1.947/+1.974 一致到不像噪声；c1 = 75q/20core = 3.75 q/core ⇒ 0.519 us/q，'
    'c8 = 20q/20core = 1 q/core ⇒ 0.446 us/q，两个独立工作量互相印证。它把「chunk 头 3 次 UB 存 + 3 次 UB 取」'
    '换成「查询循环里就地读 3 个 y 的 GM 标量」。'
    '**S2 定价：每 (查询,块) 对 ≈180~270 cycle**，净亏。省的是 GatherMask lane（1.19 cycle/lane），'
    '付的是掩码字扫描（UB GetValue 8.5 + 7 条 SWAR ALU ≈15 cycle/字 × 10~19 字）⇒ **单价倒挂**。'
    'c3/c6 的 nb1=false ⇒ S3 不激活 ⇒ 它们的伤害全部来自 S2+TAB，+174%/+62% 说明每次多扫一堆掩码字是灾难级。'
    '**TAB ≈0**：v1031 是第一个净删除的 TAB 载体，实测至多 -0.32% ⇒ 推翻 FACTS 19.3 的「倍长值 -0.51 us、'
    '造表 1.1 us 是地板」两条，也推翻「惰性费按字节正比」（v1011 +861 B 的 +0.830 来自一个每块标量检查，'
    '不是那 861 字节）。'
    '**本条最重要的方法论**：净删除**只保证不加税，不保证里面的省法能兑现**。'
    '⇒ 新操作口径：先数「每查询 / 每(查询,块) 净增的串行操作数 × 单价」，再谈字节；'
    '并且一包里最多一个未验证机制（本发把三个没验证过的打成一包 ⇒ -4.5 且无法归因）。'
    '**API 可用性 != 性能可用性**：Adds<int32_t> 又一次 8/8 Pass（无 RE）却零兑现 ⇒ 8/8 Pass 只排除 RE/WA，'
    '对 d_us 的预测力为 0（与 v982 同一结论）。'
)

row = '\t'.join([
    '2026-11-25 22:13',
    'v1031-netdel',
    SID,
    US,
    '8 格合并写在 case1 列（本行无逐格两列分写）',
    NOTE,
])

with io.open(LOG, 'ab') as f:
    f.write((row + '\n').encode('utf-8'))

# verify
new = io.open(LOG, 'rb').read().decode('utf-8')
lines = new.split('\n')
assert lines[0].startswith('# time'), 'header damaged'
data = [l for l in lines if l.strip() and not l.startswith('#')]
assert len(data) == 410, 'row count %d' % len(data)
last = data[-1].split('\t')
assert last[1] == 'v1031-netdel' and last[2] == SID, last[:3]
assert len(last) == 6, 'field count %d' % len(last)
assert b'\r' not in io.open(LOG, 'rb').read()
print('OK  rows=%d  appended v1031-netdel  bytes=%d' % (len(data), len(new.encode('utf-8'))))
print('last row fields =', len(last))
print('case1 =', last[3])
