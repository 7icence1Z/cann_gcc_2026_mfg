# -*- coding: utf-8 -*-
"""AGENTS.md 第 146 炮后的定点更新（逐条旧串->新串，算净字节）。v2：压缩到预算内。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'
LIMIT = 65536
t = io.open(P, encoding='utf-8').read()
assert '\r' not in t
before = len(t.encode('utf-8'))

EDITS = [
 # A 顶部一句话现状
 ('## 0. 一句话现状（**2026-11-20 04:05：8/8 连续 7 发；网格桶把 c4/c5 各打快 5 倍，第 145 炮钉死 c3 = fp16 臂** —— 只读下面第一个 🚀 块；之后所有块都是历史截面）',
  '## 0. 一句话现状（**2026-11-20 04:35：第 146 炮 `Compile Error` 已修好，04:54:52 发第 147 炮；最佳有效读数仍是第 144 炮** —— 只读下面第一个 🚀 块）'),
 # B 🚀 块标题
 ('> # 🚀🚀🚀 2026-11-20 04:05 **网格桶兑现 c4/c5 各 5 倍（第 144 炮 8/8 `Pass`）；第 145 炮钉死 c3 是 fp16 臂**',
  '> # 🚀🚀🚀 2026-11-20 04:35 **最优仍是第 144 炮（v332，8/8）；第 146 炮编译失败已修，第 147 炮 04:54:52 发稠密向量扫**'),
 # C 台账行
 ('台账 **145 炮**（`shots_verify` ⇒ `OK 台账三要素: 145 / 145`）。',
  '台账 **146 炮**（`shots_verify` ⇒ `OK 台账三要素: 146 / 146`）。'),
 # D g5 主线
 ('- **g5 → `v340-gridgm`**（第 146 炮，04:24:39）：把网格内层换成「每块一次载入 + 5 趟向量 + `CompareScalar` + `GatherMask` 零标量复核」，靶 **c4 / c5 / c6 三格**。',
  '- **g5 → `v340-gridgm` 修复版**（第 147 炮，04:54:52，md5 `556E254F…`）：第 146 炮编译失败的病灶 = `CreateVecIndex<uint32_t>`（`T` 从 `firstValue` 推 ⇒ `unsigned` 被禁），已改 `int32_t` 索引表、`uint32_t ix` 留给 `Gather`。靶 **c4 / c5 / c6**。'),
 # E 额度
 ('剩余额度约 **41 发**（11-20 已用 9 发：137–145；第 146 炮 = `v340-gridgm`，04:24:39）。',
  '剩余额度约 **40 发**（11-20 已用 10 发：137–146）。'),
 # F 新纪律（短版）
 ('**宁可空过窗口，也不发已知会负的机制。**',
  '**宁可空过窗口，也不发已知会负的机制。**\n> **新纪律（146 炮换来）：AscendC 调用签名一律逐字抄「本仓真机编过的那一版」（v332/v344/官方 265 行），不抄桩、不凭记忆。** `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译向量段 ⇒ **S1–S6 全绿 + 伪桩 0 反例都不证明真机能编过**；`CreateVecIndex`/`GatherMask` 的索引张量必须 `int32_t`，`Gather` 偏移表是 `uint32_t`，两者不能共用一张表。'),
 # G 腾空间：压缩两处历史括注
 ('（曾按陈旧时间戳推算，第 143→144 炮只隔 13.9 min，纪律算破一次；额度未浪费）',
  '（曾破一次：143→144 只隔 13.9 min，额度未浪费）'),
 ('（`L1042` / `L1208` / `L1268`；`RadiusVecGateScan` `L622/L676/L678`；fp16 臂、标量臂同样有）',
  '（`L1042`/`L1208`/`L1268`；`RadiusVecGateScan` `L622/L676/L678`；fp16、标量臂同样有）'),
]

for old, new in EDITS:
    n = t.count(old)
    assert n == 1, 'count=%d for %r' % (n, old[:60])
    t = t.replace(old, new)

after = len(t.encode('utf-8'))
print('before %d  after %d  delta %+d  headroom %d' % (before, after, after - before, LIMIT - after))
assert after <= LIMIT, 'OVER BUDGET by %d' % (after - LIMIT)
assert '\r' not in t
io.open(P, 'wb').write(t.encode('utf-8'))

b = open(P, 'rb').read()
print('written', len(b), 'B  CRLF', b.count(b'\r\n'))
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('ctrl', len(ctrl))
