# -*- coding: utf-8 -*-
"""AGENTS.md 定点订正 v2：先压缩两段已过时的内容腾出预算，再写入 145/146 炮事实。"""
import io
p = r'D:\cann_gcc_2026_mfg\AGENTS.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
B0 = len(t.encode('utf-8'))
L = t.split('\n')

def find(sub, start=0):
    for i in range(start, len(L)):
        if sub in L[i]:
            return i
    raise AssertionError('MISS: ' + sub)

# ---------- 1) 整块替换「五条并发主线」（g2/g5/m1/r1 四条已过时） ----------
a = find('五条并发主线')
b = find('r1 已把早退轴写进')
print('block %d..%d' % (a + 1, b + 1))
assert b - a < 20
newblock = [
 '> **并发主线（2026-11-20 04:05 重排）**：',
 '> - **g5 → `v340-gridgm`**（第 146 炮，04:24:39）：把网格内层换成「每块一次载入 + 5 趟向量 + `CompareScalar` + `GatherMask` 零标量复核」，靶 **c4 / c5 / c6 三格**。',
 '> - **g1 → `v346-gridfp16` / `v347-densefp16`**：同一形态搬到 **fp16 臂**，靶 **c3 = 2045.567 µs / 37.98×** 与 **c7 = 59.044 / 8.31×**。',
 '> - **g2 → `v339-gridbail`**（已门禁 PASS）：网格摊薄门 `qpc < 8 ⇒ return false`。**订正**：c1 回退只值 45.35 µs（≈2%），它的真价值是让 **c6 退回 pre-grid 的 3762.776 µs**（2.57×）。',
 '> - **m1 → `v343-tinypro`**（已门禁 PASS）：`ptr_y` 一次性预取，只动 `by ∈ [2,32]` 的标量臂；**订正**：真价值约 **+0.5**，不是我先前说的 +1.4（`FLOOR.md` 的 13.283 µs 是上届 kernel 的数，不是本平台地板）。',
 '> - **r1 → `build/research/rivals/BUILD_TAX.md`**：建格税 = 21,249 标量访问/块（10.4/点），**天花板 ≈ 30%**（散列/直方图缺指令 ⇒ ❌，前缀和 ✅ 仅 24%）⇒ 建格侧向量化不值得单独发炮。',
]
L[a:b + 1] = newblock

# ---------- 2) 压缩发炮纪律的括注 ----------
i = find('**发炮纪律**：过夜窗口相邻两发')
old = L[i]
key = '（我曾按一个陈旧时间戳推算窗口、结果在第 143 炮后 13.9 min 就发了第 144 炮——平台未返回 `cooldown` 429，额度按 1 次计、没有浪费，但纪律算破了一次）'
assert key in old
L[i] = old.replace(key, '（曾按陈旧时间戳推算，第 143→144 炮只隔 13.9 min，纪律算破一次；额度未浪费）')

t = '\n'.join(L)

# ---------- 3) 事实订正 ----------
REP = [
('> # 🚀🚀🚀 2026-11-20 03:35 **空间网格桶兑现：c4 / c5 各快 5 倍（第 144 炮 8/8 `Pass`），c6 被网格拖慢 2.57 倍是唯一负结果**',
 '> # 🚀🚀🚀 2026-11-20 04:05 **网格桶兑现 c4/c5 各 5 倍（第 144 炮 8/8 `Pass`）；第 145 炮钉死 c3 是 fp16 臂**'),
('> 台账 **144 炮**（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 144 / 144`）。',
 '> 台账 **145 炮**（`shots_verify` ⇒ `OK 台账三要素: 145 / 145`）。'),
('>    **c3 在 `seg` 标量臂上**（两发都没动，2043 µs / 37.9× 就是那条标量路）。',
 '>    **c3 是 fp16 臂，不是 seg 臂**（第 145 炮钉死：`v331-2dtile-fp32/NOTES.md:210` 记 c3 `2589→2294` 是"加 fp16 臂"的当发兑现；`v328:168` 写"c3（fp16 d3）"；第 145 炮把 seg 臂编进真机，c3 一比不动 = no-op）\n'
 '>    ⇒ **c3 卡在 37.98× 的真因 = 网格门 `!FP16` 把它挡在外面**；seg 轴是**未测**不是已闭（c8 被 `gate322` 关 probe、c2 若 `n<256` 也不进）。'),
('> 剩余额度约 **42 发**（11-20 已用 8 发：137–144）。',
 '> 剩余额度约 **41 发**（11-20 已用 9 发：137–145；第 146 炮 = `v340-gridgm`，04:24:39）。'),
]
for o, n in REP:
    c = t.count(o)
    assert c == 1, 'COUNT %d %r' % (c, o[:60])
    t = t.replace(o, n)

B1 = len(t.encode('utf-8'))
print('bytes %d -> %d (delta %+d)' % (B0, B1, B1 - B0))
assert B1 <= 65536, 'OVER BUDGET %d' % B1
io.open(p, 'wb').write(t.encode('utf-8'))
s = io.open(p, 'rb').read().decode('utf-8')
print('written', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'),
      [c for c in s if ord(c) < 0x20 and c not in '\n\t'])
