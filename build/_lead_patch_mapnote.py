import io

MAP_NOTE = '''> ## 📍 题面行号口径（2026-11-17 20:3x，**读任何引文前先看这条**）
> 本仓 `data/statements.md` 里 **04 Radius 段实际在 `L470–L605`**。
> 仓库里二十多份早期文档（含 `AGENTS.md` 自己、`build/literalist/`、`build/goldenhunt/`、`build/cellrank/`、
> `ops/radius/v202*/NOTES.md`）引用的 `L242–L311` 这类编号**在本仓对不上**（那段是 **02 FurthestPointSample**）。
> 已逐字核对：**引用的原文内容全部正确**，错的只是行号 ⇒ 此前结论不受影响。
> 换算表 + 逐条合同（16 条、27 个可执行断言）见 [`data/STATEMENT_MAP.md`](data/STATEMENT_MAP.md)，
> 复核脚本 `python build/_lead_stmtmap_check.py`（现 **PASS**）。
> 其中**最关键的一条新证据**：属性表 **L543** 写「`ignore_same_index` … 跳过 `j == i` 的索引对」
> —— 它把 L493 括号「同一 batch 内即 `j = i - ptr_x[b]`」的歧义**直接钉死为全局号**，正是 `v202` 的实现。
'''


def patch(path, old, new, count=1):
    s = io.open(path, encoding='utf-8').read()
    assert s.count(old) == count, (path, s.count(old), old[:60])
    s = s.replace(old, new)
    io.open(path, 'w', encoding='utf-8', newline='\n').write(s)
    return len(s)


# ---- 1) AGENTS.md：§0 开头插横幅
a = patch('AGENTS.md',
          '## 0. 一句话现状（2026-11-17 15:55）\n',
          '## 0. 一句话现状（2026-11-17 15:55）\n\n' + MAP_NOTE +
          '\n> ⚠️ 本节以下所有 `L2xx/L3xx` 引用的行号都是旧编号，**查证请用 `data/STATEMENT_MAP.md` 的新行号**。\n')

# ---- 2) FIRE_1118.md：§1 前插同一横幅
b = patch('build/overnight/FIRE_1118.md',
          '## 1. ',
          MAP_NOTE + '\n## 1. ', count=1)

# ---- 3) v202/NOTES.md：三处表格引用补真实行号
c = patch('ops/radius/v202-faithful/NOTES.md',
          '| 1 | 扫描窗右端写 `a.n`（后缀窗，扫到数组末尾） | L252「禁止跨 batch 配对」；L253 只说"从 `px[b]` 开始" |',
          '| 1 | 扫描窗右端写 `a.n`（后缀窗，扫到数组末尾） | **L605**「禁止跨 batch 配对」（旧编号 L252）；**L491** 只说"按 j = x 批内起始序号升序扫描"（旧编号 L253） |')

d = patch('ops/radius/v202-faithful/NOTES.md',
          '| 2 | 剔除判据写 `(j-xb)==(i-yb)`（两份 ptr 的批内偏移相减） | L254「剔除条件 = x 的**全局**序号等于查询全局序号 `i`」 |',
          '| 2 | 剔除判据写 `(j-xb)==(i-yb)`（两份 ptr 的批内偏移相减） | **L493**「剔除条件 = x 的**全局**序号等于查询全局序号 `i`」（旧编号 L254）；权威定义 **L543**「跳过 `j == i` 的索引对」 |')

e = patch('ops/radius/v202-faithful/NOTES.md',
          '| 3 | 门控写 `r2 > 0`（用平方判断半径是否为正） | L271「`r = 0` 时无命中」——判据是 `r`，不是 `r²` |',
          '| 3 | 门控写 `r2 > 0`（用平方判断半径是否为正） | **L527**「`r = 0` 时无命中」（旧编号 L271）——判据是 `r`，不是 `r²` |')

# ---- 4) v202/NOTES.md：在 A12/A6/A11/A10 那张表上方加一条 L543 证据
f = patch('ops/radius/v202-faithful/NOTES.md',
          '`literalist` 只读 `data/statements.md` L242–311',
          '`literalist` 只读 `data/statements.md`（旧编号 L242–311；**真实区间 L470–L605**，见 `data/STATEMENT_MAP.md`）')

print('ok', a, b, c, d, e, f)
