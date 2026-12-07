# -*- coding: utf-8 -*-
"""Second trim pass: get headroom >=400 B, and fix the 'four disciplines' count to five."""
import hashlib
import io
import os
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'AGENTS.md')

E = []

# 1) header 体例说明 -> compact
E.append(("""> ## ⚠️ 2026-11-23 17:4x 全量重写（本版体例说明）
> 上一版 `AGENTS.md` 膨胀到 **84 266 B**，超出工作区注入预算 **≈65 140 B** ⇒ 尾部被**静默截断**，
> §1–§10 的纪律**根本读不到**。本次把 1-based 45–656 行（第 173 炮 / 11-20 两个截面 / 11-19 / 11-18 / 11-17 各块）
> **逐字搬进** [`build/overnight/ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md)，
> 本文件只剩四块：**§0 现状 → 远端规则 → 仪器 → 下一步 → §1–§10 跨赛事纪律**。
> 更早的两份归档：[`ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md)、
> [`ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md)。
> **全仓 200+ 个 `.md` 哪份算数：[`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md)**（含今日作废的 8 条旧说法）。
""",
"""> ## ⚠️ 体例说明（2026-11-23 17:4x 全量重写，2026-11-26 又增补）
> 上一版膨胀到 **84 266 B**、超出注入预算 **≈65 140 B** ⇒ 尾部被**静默截断**。旧截面已整块搬进
> [`ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md)（更早：[`1119`](build/overnight/ARCHIVE_AGENTS_1119.md)、[`1118`](build/overnight/ARCHIVE_AGENTS_1118.md)）。
> 本文件只剩：**§0 现状 → 远端规则 → 仪器 → 下一步 → §1–§10 纪律**。全仓哪份 `.md` 算数见 [`DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md)。
"""))

# 2) §0.0 bullet 1 -> compact
E.append(("""- **最高分包 = `v735-qcells-ncby-n`**（cells 臂、格数按 `n` 自适配 40/80）：官方那一发
  c4 `757.915` / c5 `367.914` / c6 `423.495` ⇒ 当前 `tbest` 下衍生 **32.74**；同一内核另一发（c4 `636.3` / c5 `312.7`）⇒ **33.10**。
  **衍生均分随 `tbest` 跑步机漂 ⇒ 比包一律逐格比 µs。**
""",
"""- **最高分包 = `v735-qcells-ncby-n`**（cells 臂、格数按 `n` 自适配 40/80）：c4 `757.915` / c5 `367.914` / c6 `423.495` ⇒ 衍生 **32.74**；另一发（`636.3` / `312.7`）⇒ **33.10**。**衍生分随跑步机漂 ⇒ 比包一律逐格比 µs。**
"""))

# 3) the 'four disciplines' heading is now five
E.append(("9. **🔴 2026-11-26 闭门研究的四条新纪律（每条都对应一次当天犯的错，见 `FACTS.md` §57）**",
          "9. **🔴 2026-11-26 闭门研究的五条新纪律（每条都对应一次当天犯的错，见 `FACTS.md` §57–§60）**"))

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())
for i, (old, new) in enumerate(E, 1):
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
