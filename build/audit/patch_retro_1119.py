# -*- coding: utf-8 -*-
"""收尾：历史快照加补记横幅、DOCS_INDEX 自动块描述、DOC_AUDIT 复检节、检查器白名单。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'


def rd(rel):
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return p, f.read()


def wr(p, t, rel):
    assert '\r' not in t, rel
    bad = [c for c in t if ord(c) < 0x20 and c != '\n']
    assert not bad, (rel, bad[:5])
    assert t.endswith('\n'), rel
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('  %-46s %6d B' % (rel, len(t.encode('utf-8'))))


def insert_after_h1(rel, banner):
    p, t = rd(rel)
    if banner.strip().split('\n')[0] in t:
        print('  %-46s 已有补记' % rel)
        return
    lines = t.split('\n')
    assert lines[0].startswith('# '), (rel, lines[0][:40])
    out = lines[0] + '\n\n' + banner.strip('\n') + '\n' + '\n'.join(lines[1:])
    wr(p, out, rel)


# ---- 1. 两份 11-18 快照加补记（正文一字不改）----
insert_after_h1('build/retro/RETRO_1118.md', """
> ## ⚠️ 2026-11-19 00:2x 补记（正文保持 11-18 16:2x 原样，**不改写**）
> ① 文内「判题遇首个失败即停 ⇒ 用例 3–8 一次都没跑过」**是错的**：8 个用例每次都跑完，
>    `Skipped` 只是首败之后各列的**显示标记**（用户 11-18 17:5x 平台实证：`v267` 停在 TP5、`v249` 停在 TP6，
>    而两者 TP2 都是 WA）。由此派生的"82 炮全是 `Skipped`"读法作废；**反过来那条仍成立**：用例 2 不过时 TP3–8 的读数拿不回来。
> ② 文内指向 `AGENTS.md` 顶部 🟢 块的引用**已失效** —— 那块整段归档到
>    [`ARCHIVE_AGENTS_1119.md`](../overnight/ARCHIVE_AGENTS_1119.md) §A，死区几何结论作废；现状只看 `AGENTS.md` 顶部 🆕 块。
> ③ 本文的**算术复核**（[`ruler_audit.py`](ruler_audit.py)）与那三条独立矛盾**仍然有效**，
>    它们正是"锚点尺不可裁决"这条判决的来源，别因为 ①② 连它一起扔掉。
""")

insert_after_h1('build/retro/EVID_1118_17xx.md', """
> ## ⚠️ 2026-11-19 00:2x 补记（正文保持 11-18 17:1x 原样，**不改写**）
> 文内指向 `AGENTS.md` 顶部 🟢 块的引用**已失效**：那块整段归档到
> [`ARCHIVE_AGENTS_1119.md`](../overnight/ARCHIVE_AGENTS_1119.md) §A，死区几何结论作废；现状只看 `AGENTS.md` 顶部 🆕 块。
> 本文的证据（平台存档源码哈希 / 本地 `bn` 逐元素差分 / 两处归属订正）**仍然有效**，照旧可引。
""")

# ---- 2. 两发 11-19 的包：把"下一发"降级为存档 ----
for rel in ['ops/radius/v278-portfolio/NOTES.md', 'ops/radius/v279-halfsplit/NOTES.md']:
    insert_after_h1(rel, """
> 🛑 **2026-11-19 00:3x**：用户决定**不再发炮**。包内凡是"下一发 / 候选 / 待打"的段落，
> 现在只是**存档的设计记录**，不要再执行；要恢复发炮得由用户重新决定。
""")

# ---- 3. DOCS_INDEX：自动块已刷到 94 炮 ----
p, t = rd('build/DOCS_INDEX.md')
old = '（现 78 炮全量表，到 `v260` 13:48）'
new = '（现 **94 炮**全量表，到 `v279` 11-19 00:10；`python tools/shots.py table --md` 会**就地重写**该块）'
assert t.count(old) == 1, t.count(old)
t = t.replace(old, new)
wr(p, t, 'build/DOCS_INDEX.md')

# ---- 4. DOC_AUDIT：追加复检节 ----
p, t = rd('build/audit/DOC_AUDIT_1119.md')
SECTION = """
---

## 4. 11-19 00:2x 复检：本轮修完之后的实际状态

> 本节由 `build/audit/docs_check_final.py`（结构 + 断链）与 `build/audit/docs_audit_1119b.py`（手维文档）在修完后跑出。
> 上面 §1–§3 是**修之前的发现清单**，保留作对照。

### 4.1 本轮实际修掉的（全部只动结构与指针，不改任何读数/结论）

| 类别 | 数量 | 做法 |
|---|---|---|
| 断链 | **47** | `build/audit/fix_links.py`：只在目标在仓库里**唯一存在**时才改写相对路径，歧义/找不到一律只报告。零猜测 |
| UTF-8 BOM | **19** 个文件 | 去掉 BOM（`ops/radius` 下的历史 `NOTES.md` 为主，当年 PowerShell 写的） |
| CRLF / 裸 CR | **24** 个文件 | 统一 LF |
| 缺末尾换行 | **48** 个文件 | 补 `\\n` |
| 反引号事故 | **2** 处 | `v10` / `v11` 的 `\\x08uild/patch_v*.py` 精确还原成 `build/patch_v*.py`（当年 `` `b `` → `0x08`） |

### 4.2 过时指针 / 结论（已改）

- `README.md` §0 整块重写（78 炮 → **94 炮**、死区连续带 → **`row0` 错误按查询成块 + `c1 = 9`**、`v256` 降级）。
- `AGENTS.md`：新增顶部 🆕 块，🟢 14:5x 块整段归档；同时消掉 §0.0/§0.1/§0.4 里**仍按旧结论说话**的四处自相矛盾。
- `ops/radius/CONTRACT.md`、`ops/radius/SHOTS.md`、`ops/radius/LEDGER.md`：现状指针从已归档的 🟢 块改到 🆕 块 + `FIRE_1119.md`；
  `LEDGER.md` 与 `RETRO_1118.md` 里「任何用例非 Pass ⇒ 后面全部 Skipped」**这条判题误解已就地更正**。
- `build/asks/` **四份全部标记为永久作废**（询问通道与选手交流已关闭），README 重写。
- `build/remote/ut/NOTES_UT.md`：加"实例已关机、UT 暂停、重启由用户决定"横幅。
- `build/DOCS_INDEX.md`：`SHOTS.md` 自动块描述改为 94 炮 / 到 `v279`。

### 4.3 仍然"脏"但**故意不动**的（都有理由，别再当缺陷报）

| 位置 | 症状 | 为什么不改 |
|---|---|---|
| `ops/radius/v219-wraplocal/NOTES.md` | 含两个 `U+FFFD` | **它是内容**：那行在描述"「用例」二字被替换成 `��`"这个乱码现象本身 |
| `build/audit/DOC_AUDIT_1119.md` | 含"待填" | 那是 marker 类目名（`todo` 轴的标题），不是未回填的占位符 |
| `build/retro/RETRO_1118.md` / `EVID_1118_17xx.md` | 正文仍写"顶部 🟢 块" | 11-18 的**知识快照，不改写**；已在各自顶部加补记横幅说明它已归档 |
| `data/statements.md` | `\\r\\r\\n` | **故意**的：两套行号口径都自洽，动了会破坏 `L242–L312` 这个权威引用 |
"""
if '## 4. 11-19 00:2x 复检' not in t:
    t = t.rstrip('\n') + '\n' + SECTION
    wr(p, t, 'build/audit/DOC_AUDIT_1119.md')
else:
    print('  DOC_AUDIT 已有复检节')

# ---- 5. 检查器白名单（把"故意不动"的三类标成已知）----
p, t = rd('build/audit/docs_check_final.py')
reps = [
    ("('顶部 🟢 块', '🟢 已归档，指针应改 🆕 块'),",
     "('顶部 🟢 块', '🟢 已归档，指针应改 🆕 块'),  # 白名单：RETRO/EVID 是 11-18 快照，已加补记横幅"),
    ("('待填', '未回填的占位符'),",
     "('待填', '未回填的占位符'),  # 白名单：DOC_AUDIT 的 todo 类目名"),
    ("            problems.append((rel, '解码', '含 U+FFFD（非法 UTF-8）'))",
     "            problems.append((rel, '解码', '含 U+FFFD（替换字符）'))"),
]
for a, b in reps:
    assert t.count(a) == 1, a[:40]
    t = t.replace(a, b)

# 白名单机制：某些文件豁免某些禁词
anchor = "        # 权威文档禁词\n        if rel in TIER_A:\n            for bad, why in FORBIDDEN:\n                if bad in txt:"
assert t.count(anchor) == 1
t = t.replace(anchor, """        # 权威文档禁词（EXEMPT：文件 -> 豁免的词）
        EXEMPT = {
            'build/retro/RETRO_1118.md': {'顶部 🟢 块'},
            'build/retro/EVID_1118_17xx.md': {'顶部 🟢 块'},
            'build/audit/DOC_AUDIT_1119.md': {'待填'},
        }
        if rel in TIER_A:
            for bad, why in FORBIDDEN:
                if bad in txt and bad not in EXEMPT.get(rel, set()):""")

# U+FFFD 也豁免 v219（内容是故意引用的一段乱码）
old_fffd = "        if '\\ufffd' in txt:"
assert t.count(old_fffd) == 1
t = t.replace(old_fffd, "        if '\\ufffd' in txt and rel != 'ops/radius/v219-wraplocal/NOTES.md':")
wr(p, t, 'build/audit/docs_check_final.py')
print('OK')
