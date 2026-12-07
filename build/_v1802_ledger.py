# -*- coding: utf-8 -*-
"""把 v1802-c5gmask（判负）补进 build/shotlog.tsv。只追加一行。"""
import io, os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build', 'shotlog.tsv')
SID = '6b0a576a85ad43bbe0e13845'

NOTE = (
    "[c5 的 AoS->SoA 解交错：3 次逐元素 Gather -> 3 次常量位图 GatherMask（counter 模式），"
    "位图 0x49249249/0x92492492/0x24924924 每核建一次；单变量；内核 151 045 B = +2 566 B] "
    "8/8 Pass prec=1，衍生均分 **34.13 < 在榜 34.58（-0.45）**，平台保留 34.58。"
    "逐格 us（对 v1791 / 6b09740885ad43bbe08b4efc）：c1 8.397(+0.93%) / c2 7.163(**+3.41%**) / "
    "c3 72.643(+1.54%) / c4 546.692(-0.90%) / c5 **223.835(+0.62%)** / c6 390.528(+0.24%) / "
    "c7 8.900(-0.34%) / c8 7.400(+1.75%)。"
    "**目标格 c5 完全没动**：预登记 96~100 us（-55%~-57%），实测 223.835 ⇒ 预测偏 2.3 倍，"
    "c5lean 自己预登记的判据（c5 不降 ⇒ counter 模式整族对 c5 关闭）触发。"
    "**根因（这是本发唯一值钱的东西）**：permute 是按 **lane** 计价的，不是按 op 计价的。"
    "把 Gather 换成 GatherMask、lane 数不变 ⇒ 价格不变 ⇒ 净效果恰好为 0。"
    "这是「降 op 数但不降 lane 流量 = 严格为零」的第三次判题机实证（前两次 v887/v982、v1800）。"
    "⇒ ① c5 lean 账里「解交错 Gather 1862 cycle/查询 = 62%」这条**作为成本成立、作为杠杆不成立**，"
    "不许再按它派活；② 同理由此推论：c4lean 闭账里 permute 1393/1797(77.5%) 也只是**成本**，"
    "不许把「把 permute 换一种写法」当成路 —— 只有**减少被 permute 的 lane 数**才是路。"
    "**新测得的足迹税（本发最实用的副产物）**：内核只 +2 566 B（+1.7%），未触碰的 us 四格仍 "
    "+0.93%/+3.41%/-0.34%/+1.75%，其中 c2 +3.41% 超出 ±2.6% 噪声带 ⇒ 约 -0.2~-0.5 均分税。"
    "⇒ 任何改内核文本的机制，机制自身收益必须 >= +0.5 均分才可能不亏；"
    "「近似零字节或净删」从此是硬前置（v1004/v1011 的税在 1.7% 字节量级上被再次复现）。"
    "⇒ v1803-c5write 预期只有 +0.1~0.2，付不起这个税，**不发**。"
)

row = "\t".join([
    "2026-11-28 12:24",
    "v1802-c5gmask",
    SID,
    "8.397 / 7.163 / 72.643 / 546.692 / 223.835 / 390.528 / 8.900 / 7.400",
    "8 格合并写在 case1 列（本行无逐格两列分写）",
    NOTE,
    "",
]) + "\n"

raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw
if not raw.endswith(b'\n'):
    raw += b'\n'
txt = raw.decode('utf-8')
assert SID not in txt, 'sid 已存在'
with io.open(P, 'a', encoding='utf-8', newline='') as f:
    f.write(row)
raw2 = io.open(P, 'rb').read()
assert b'\r\n' not in raw2
print('OK. bytes %d -> %d, lines=%d' % (len(raw), len(raw2), raw2.count(b'\n')))
