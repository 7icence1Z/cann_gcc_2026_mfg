# -*- coding: utf-8 -*-
"""Trim AGENTS.md back under the effective injection ceiling. Target >=400 B headroom."""
import hashlib
import io
import os
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'AGENTS.md')

EDITS = []

# 1) (e) block -> 3 lines
EDITS.append(("""   **(e) 摊销的分母里必须同时有「几条查询」和「几次块访问」，只出现一个是 100% 会错的。**
   块② 的 `11 op × 73 + 10 × 1.04 = 813.4` 是**一个 slab** 的价；一格 10 slab 服务 322 查询 ⇒ 每查询 `10 × 813/322 = 25.2`
   （我两次写成 813 与 2.5）。反向更隐蔽：**反解出的乘数对自己的假设永远有效，不能当证据**（它吸收一切未命名项）。
   同理 **`nq` 不是旋钮**：律 2′ 下 `al` 怎么变都是 73 ⇒ `Exact` 恒 511，而 `nq` 减半 ⇒ 块② `25+32→50+64` ⇒ **净 −57/查询**。
""",
"""   **(e) 摊销的分母里必须同时有「几条查询」与「几次块访问」，只有一个就必错。** 块② 的 `11 op × 73 + 10 × 1.04 = 813.4` 是**一个 slab** 的价；
   一格 10 slab 服务 322 查询 ⇒ 每查询 `10 × 813/322 = 25.2`（我两次写成 813 与 2.5）。**反解出的乘数对自己的假设永远有效 ⇒ 永不能当证据**。
   **`nq` 也不是旋钮**：`al` 怎么变都是 73 ⇒ `Exact` 恒 511，而 `nq` 减半 ⇒ 块② `25+32→50+64` ⇒ **净 −57**。
"""))

# 2) §0.1 the reversed-c2 aside -> 2 lines
EDITS.append((""">    ⚠️ **原文「今天的 c2 = 7.240，比这个"什么都不判"的还慢」写反了**：`7.240 < 7.293`，是**更快**。
>    而且两者跨不同窗口，**`c2` 本身就是窗口计**（§0.6：同码在 v648/v663 之间漂 +18%）⇒ **这个比较无效**。
>    正确读法：c2 与我们自己的最小内核**只差 0.7%，余量确实几乎为零**，但那不叫"净退化"。
""",
""">    ⚠️ **原文「今天的 c2 = 7.240，比"什么都不判"的还慢」写反了**：`7.240 < 7.293` 是**更快**；且跨窗口（`c2` 本身是窗口计，同码可漂 +18%）⇒ **该比较无效**。
>    正确读法：c2 与最小内核**只差 0.7%，余量确实几乎为零**，但那不叫"净退化"。
"""))

# 3) §0.1 the struck-through gatherb bullet
EDITS.append(("""- **3.05 µs 里能删的已经删完**：① 算术链 ≈0（`v637` 已判）；② ~~`gatherb ≈1.5 µs/核`~~ **`[UNVERIFIED-与后续测量对不上]`**（`v836` 8 次 drain 只花 8 cycle，此价无出处）；④ 填充/建立/落盘 ≈0.5 已被 `v626`（向量化预填）＋ `v639`（只填 `[pf, al)`）吃掉。
""",
"""- **3.05 µs 里能删的已经删完**：① 算术链 ≈0（`v637` 已判）；② ~~`gatherb ≈1.5 µs/核`~~ **`[UNVERIFIED]`**（`v836` 8 次 drain 只花 8 cycle）；④ 填充/落盘 ≈0.5 已被 `v626`＋`v639`（只填 `[pf, al)`）吃掉。
"""))

# 4) §0.2 opening two lines
EDITS.append(("""c4 `13.81×`、c5 `13.38×`、c6 `10.64×`（v648），三格分只有 13.38 / 13.52 / 14.64。
**⚠️ 别用局部斜率 `0.0032 分/µs` 决策**：c4 从 1348 µs 压到 200 µs 是 **+21.8 分（+2.7 均分）**，近似线性的只是"深坑底部"。
""",
"""c4 `13.81×`、c5 `13.38×`、c6 `10.64×`（v648），三格分只有 13.38 / 13.52 / 14.64。**⚠️ 别用局部斜率决策**（`0.0032 分/µs` 只在深坑底部近似成立）。
"""))

# 5) (c) trailing sentence
EDITS.append(("""   `wfloor` 那 41 次 UB 标量读 **311.7 是虚数**（`v838`/`v867` 判免费）。**两处误差恰好抵消 ⇒ "闭环"不等于"单价对"。**
""",
"""   `wfloor` 那 41 次 UB 标量读 **311.7 是虚数**（`v838`/`v867` 判免费）。**两处误差抵消 ⇒ "闭环"≠"单价对"。**
"""))

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())
for i, (old, new) in enumerate(EDITS, 1):
    assert txt.count(old) == 1, 'edit %d anchor count %d' % (i, txt.count(old))
    txt = txt.replace(old, new, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s  crc32=%08X  headroom(vs 65140)=%d'
      % (hashlib.md5(raw).hexdigest().upper(), zlib.crc32(raw) & 0xFFFFFFFF, 65140 - len(raw)))
