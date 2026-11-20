# -*- coding: utf-8 -*-
"""AGENTS.md 压回注入预算以内（目标 <= 65200 B）。v2：合法 Python，7 条压缩。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'
TARGET = 65230   # 实测注入器在 65244 B 截断（65512 那次），留 ~15 B 余量
t = io.open(P, encoding='utf-8').read()
assert '\r' not in t
before = len(t.encode('utf-8'))

TRIMS = [
 ('（`L1042`/`L1208`/`L1268`；`RadiusVecGateScan` `L622/L676/L678`；fp16、标量臂同样有）',
  '（`L1042`/`L1208`/`L1268`；`RadiusVecGateScan` 同样有）'),
 ('**MTE2 支配**（每条查询重读全量 `x`，c4 约 8 GB）',
  '**MTE2 支配**（c4 约 8 GB）'),
 ('（已门禁 PASS）：`ptr_y` 一次性预取，只动 `by ∈ [2,32]` 的标量臂；**订正**：真价值约 **+0.5**，不是我先前说的 +1.4（`FLOOR.md` 的 13.283 µs 是上届 kernel 的数，不是本平台地板）。',
  '（已门禁 PASS）：`ptr_y` 一次性预取，只动 `by ∈ [2,32]`；真价值约 **+0.5**，不是 +1.4（`FLOOR.md` 的 13.283 µs 是上届数）。'),
 ('**订正**：c1 回退只值 45.35 µs（≈2%），它的真价值是让 **c6 退回 pre-grid 的 3762.776 µs**（2.57×）。',
  '**订正**：c1 回退只值 45.35 µs（≈2%），真价值是让 **c6 退回 3762.776 µs**（2.57×）。'),
 ('**天花板 ≈ 30%**（散列/直方图缺指令 ⇒ ❌，前缀和 ✅ 仅 24%）⇒ 建格侧向量化不值得单独发炮。',
  '**天花板 ≈ 30%**（散列缺指令 ❌，前缀和 ✅ 24%）⇒ 不值得单独发炮。'),
 # 读数行与紧邻的表格重复，删掉该行（占位符一起删）
 ('> 读数 `[46.247, 17.203, 2042.967, 12646.850, 10340.127, 9675.800, 56.607, 13.537] µs`。\n',
  '> 逐格读数见下表（本发 `8/8 Pass`）。\n'),
 ('（第 143 炮三类调用砍到 ~0.29×，c4 一动不动）',
  '（第 143 炮砍到 ~0.29×，c4 一动不动）'),
 ('（c8 被 `gate322` 关 probe、c2 若 `n<256` 也不进）',
  '（c8 关 probe、c2 若 `n<256` 也不进）'),
 ('（第 139→140 炮 c7 `87.100 → 54.666` = 1.59×，加了 fp16 臂的当发兑现）',
  '（第 139→140 炮 c7 1.59×，fp16 臂当发兑现）'),
 ('**这是本项目第一次真正换掉算法族。**', '**本项目第一次真正换算法族。**'),
]

for old, new in TRIMS:
    n = t.count(old)
    assert n == 1, 'count=%d for %r' % (n, old[:50])
    t = t.replace(old, new)

after = len(t.encode('utf-8'))
print('before %d after %d delta %+d headroom %d' % (before, after, after - before, TARGET - after))
assert after <= TARGET, 'still %d > %d' % (after, TARGET)
assert '\r' not in t
io.open(P, 'wb').write(t.encode('utf-8'))
b = open(P, 'rb').read()
print('written', len(b), 'B CRLF', b.count(b'\r\n'))
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('ctrl', len(ctrl))
print('tail:', repr(t[-100:]))
