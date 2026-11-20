# -*- coding: utf-8 -*-
"""AGENTS.md 定点订正：把已被第 145 炮证伪的 'c3 在 seg 标量臂上' 改掉，并更新到 145/146 炮。净不许变长。"""
import io
p = r'D:\cann_gcc_2026_mfg\AGENTS.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
B0 = len(t.encode('utf-8'))

REP = [
# ① 标题：换成 145 炮的口径（更短）
('> # 🚀🚀🚀 2026-11-20 03:35 **空间网格桶兑现：c4 / c5 各快 5 倍（第 144 炮 8/8 `Pass`），c6 被网格拖慢 2.57 倍是唯一负结果**',
 '> # 🚀🚀🚀 2026-11-20 04:05 **网格桶兑现 c4/c5 各 5 倍（第 144 炮 8/8 `Pass`）；第 145 炮钉死 c3 是 fp16 臂**'),
# ② 台账 145
('> 台账 **144 炮**（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 144 / 144`）。',
 '> 台账 **145 炮**（`shots_verify` ⇒ `OK 台账三要素: 145 / 145`）。'),
# ③ 订正 c3 归属（这是本文件里唯一一条**已被证伪**的硬事实）
('>    **c3 在 `seg` 标量臂上**（两发都没动，2043 µs / 37.9× 就是那条标量路）。',
 '>    **c3 是 fp16 臂，不是 seg 臂**（第 145 炮钉死：`v331-2dtile-fp32/NOTES.md:210` 记着 c3 `2589→2294` 是"加 fp16 臂"的当发兑现；`v328:168` 直接写"c3（fp16 d3）"；第 145 炮把 seg 臂编进真机跑，c3 一比不动=构造性 no-op）\n'
 '>    ⇒ **c3 卡在 37.98× 的真因 = 网格入口门 `!FP16` 把它挡在网格外**；seg 轴状态是**未测**（不是已闭）：c8 被 `gate322` 关 probe、c2 若 `n<256` 也不进。'),
# ④ g1 改派
('- **g1-2dtile → `ops/radius/v338-seggm/`**：`seg` 臂的 GatherMask，目标 **c3 = 2043 µs / 37.93×**（现排第三差）。',
 '- **g1-2dtile → `v346-gridfp16` / `v347-densefp16`**：把稠密向量扫搬到 **fp16 臂**，靶 **c3 = 2045.567 µs / 37.98×** 与 **c7 = 59.044 / 8.31×**（两个 fp16 格一起修）。'),
# ⑤ 额度
('> 剩余额度约 **42 发**（11-20 已用 8 发：137–144）。',
 '> 剩余额度约 **41 发**（11-20 已用 9 发：137–145；第 146 炮 = `v340-gridgm`，04:24:39）。'),
]
for o, n in REP:
    c = t.count(o)
    assert c == 1, 'COUNT %d for %r' % (c, o[:60])
    t = t.replace(o, n)

B1 = len(t.encode('utf-8'))
print('bytes %d -> %d (delta %+d), 限 65536' % (B0, B1, B1 - B0))
assert B1 <= 65536, 'OVER BUDGET'
io.open(p, 'wb').write(t.encode('utf-8'))
b = io.open(p, 'rb').read()
print('written', len(b), 'CRLF', b.count(b'\r\n'),
      'ctrl', [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'])
