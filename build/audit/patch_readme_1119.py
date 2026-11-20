# -*- coding: utf-8 -*-
"""README.md §0 重写：78 炮 -> 94 炮；死区连续带 -> 按查询成块 + c1=9；v256 降级。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
P = os.path.join(ROOT, 'README.md')

NEW = """## 0. 一句话现状（**2026-11-19 00:3x 更新**；§0.1 起是 11-17 的历史原文，别再引用）

**04 Radius 已连跑 94 炮**（`build/shotlog.tsv` 94/94 三要素齐全，`python tools/shots_verify.py` exit 0）：
用例 1 稳定 **Pass**（36–56 µs，tbest 9.163 ⇒ 约 **4×**），用例 2 **从未到 1.0**。
索引类输出只有 `precision == 1.0` 算 Pass；**判题不会在首个失败处停**（8 个用例每次都跑完），
`Skipped` 只是首败后各列的**显示标记**；用例 2 不过时 TP3–8 的读数拿不回来，总分被第一处失败压住。
额度：11-18 用尽 **50/50**；**11-19 发了 2 发（第 93、94 炮），剩 48**。
**🛑 用户 2026-11-19 00:3x 决定：不再发炮，转文档阶段。**

| 项 | 现状 | 依据 |
|---|---|---|
| `row0` 错误的空间结构 | **按查询成块**，不是随机散布 | 第 94 炮 `v279-halfsplit` 读 `0.225 = 9/40`（精确落在 `1/40` 格点） |
| 前多少个查询是对的 | **前 10 个里对 9 个**；昨天读 `0.65 = 13/20` ⇒ **异类集合随抽签变** | `v279` / `v274` |
| `row0` 的正确值 | **大多数槽就是全局查询号 `i`**；`i − py[b]` 那条否证**已降级**（`v256` 的 `0.0125` 与 `py[0] = 0` 不能同时为真） | [`AGENTS.md`](AGENTS.md) 顶部 🆕 块 §二 |
| 两个候选 | **H-A 批结构**（批 0 对、批 1 起不对）/ **H-B 数据相关**（0 邻居、顶满 `K`、点重合）—— **尚未分辨** | 需一发"只打后一半查询"的探针；今晚不发 |
| 活槽总量 | `136/160 = 0.85E`（`v255` 单发） | 锚点尺族的**唯一**幸存结论 |
| 锚点尺几何 | ⛔ **不可裁决**（`v255`–`v271` 共 17 炮，三发互斥） | 死槽形状一律不许再用 |
| `row1` 坐标系 | 全局号 `j` 已收口（局部号 `j−px[b]` 的读数都 ≤0.33） | `v218` vs `v219` 同占用对 |
| 结构天花板 | `p_max = 296/320 = 0.925`（通用）；`v247` 的 `0.81875` 距它差 34 个元素 | §11.1 有推导 |

⇒ **现行依据**：[`AGENTS.md`](AGENTS.md) 顶部 🆕 块（11-19 现状）·
[`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮）· [`build/shotlog.tsv`](build/shotlog.tsv)（唯一台账）。
⇒ **③（ASK / 官方回放）已永久不可用**（用户 11-18 23:5x：所有询问通道和选手交流都关闭）⇒ [`build/asks/`](build/asks/README.md) 只作存档。
⇒ **哪些文档是活的、哪些只是历史**：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)·全仓体检 [`build/audit/DOC_AUDIT_1119.md`](build/audit/DOC_AUDIT_1119.md)。
"""

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    txt = f.read()
assert '\r' not in txt

i0 = txt.index('## 0. 一句话现状')
i1 = txt.index('### 0.1 以下为 2026-11-17 10:30 的原文')
old = txt[i0:i1]
assert '78 炮' in old and 'DOCS_INDEX' in old and len(old) < 4200, (len(old), old[:80])

txt = txt[:i0] + NEW + '\n' + txt[i1:]
assert txt.count('## 0. 一句话现状') == 1
bad = [c for c in txt if ord(c) < 0x20 and c != '\n']
assert not bad

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('README.md §0 重写  %d -> %d B' % (len(old.encode('utf-8')), len(NEW.encode('utf-8'))))

for rel in ['build/DOCS_INDEX.md', 'build/overnight/FIRE_1119.md', 'build/asks/README.md',
            'build/audit/DOC_AUDIT_1119.md', 'build/shotlog.tsv']:
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    print('  %-42s %s' % (rel, 'OK' if os.path.exists(p) else '!! 缺失'))
