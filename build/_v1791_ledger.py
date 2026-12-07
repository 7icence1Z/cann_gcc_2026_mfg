# -*- coding: utf-8 -*-
"""把已发但漏记的 v1791-small-direct-gm 补进 build/shotlog.tsv。
只追加一行，不改任何既有行。新文件（build/ 允许新建脚本）。"""
import io, os, sys

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build', 'shotlog.tsv')
SID = '6b09740885ad43bbe08b4efc'

NOTE = (
    "[RadiusSmallDirect 小核直扫：单变量=去掉 cells/grid 一层间接，按 *直接* 分类扫描；"
    "判题机 8/8 Pass prec=1，衍生均分 34.58 = 当时的榜 #10，也是本仓至今最好一发] "
    "逐格 µs 8.320 / 6.927 / 71.541 / 551.681 / 222.454 / 389.594 / 8.930 / 7.273，"
    "逐格分 45.61 / 48.80 / 33.83 / 17.62 / 25.35 / 14.96 / 42.82 / 47.66。"
    "对 v940-c2vec（33.595；c1 8.850 / c2 7.240 / c3 69.754 / c4 584.988 / c5 266.638 / c6 421.6）："
    "d_us = c1 -0.530(-6.0%) / c2 -0.313(-4.3%) / c3 +1.787(+2.6%) / c4 -33.307(-5.7%) / "
    "c5 -44.184(-16.6%) / c6 -32.0(-7.6%) / c7 -0.540 / c8 -0.007。"
    "对父包 v1750-win-combo（34.03）= +0.55 均分。"
    "**结论一（方向对）**：拿掉一层间接是真赢，c5 一格拉到 -16.6%，单格 +2.58 分（22.77->25.35），是该发的主要贡献；"
    "c4 -5.7% 只值 +0.45 格分。"
    "**结论二（c_body 已结案）**：'把 c_body 打下来' 到此为止不再是指路牌 —— "
    "c4lean 闭账（build/v1810_c4acct_close/REPORT.md）实测 c4 每查询 1797 cycle 中向量算术仅 184(10%)、"
    "permute lane（GatherMask 858.8 lane + 解交错 Gather 311.9 lane）1393(77.5%)、排空 <=70(3.9%)，"
    "账残差 -65(-3.6%)；且 score 是 ln 压缩，c4 要 -35% 才 +0.5 均分 ⇒ "
    "继续压算术的边际价值 < 0.6 均分，要再上台阶必须打 permute lane。"
    "**台账事故**：本发当时只写进 build/shots_pending.tsv:423，从未写进 shotlog.tsv，"
    "导致 2026-11-28 差一点被当成'未发'重发（平台只保留最好成绩，重发白烧额度）。本行是补录。"
)

row = "\t".join([
    "2026-11-27 20:13",
    "v1791-small-direct-gm",
    SID,
    "8.320 / 6.927 / 71.541 / 551.681 / 222.454 / 389.594 / 8.930 / 7.273",
    "8 格合并写在 case1 列（本行无逐格两列分写）",
    NOTE,
    "",
]) + "\n"

raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw, 'shotlog.tsv 意外含 CRLF'
if not raw.endswith(b'\n'):
    raw += b'\n'
txt = raw.decode('utf-8')
assert SID not in txt, 'sid 已存在，勿重复追加'
with io.open(P, 'a', encoding='utf-8', newline='') as f:
    f.write(row)

raw2 = io.open(P, 'rb').read()
assert b'\r\n' not in raw2
print('OK appended. bytes %d -> %d' % (len(raw), len(raw2)))
print('lines =', raw2.count(b'\n'), ' sid present =', SID.encode() in raw2)
