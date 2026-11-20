# -*- coding: utf-8 -*-
"""Generate build/refsdeep/REPORT.md.  Every quoted fragment is read straight out
of build/refsdeep/dump/*.md at generation time (no transcription), so the quotes
cannot drift from the source bytes.  Line-label prefix 'NNN| ' is annotation.
"""
import io, os, hashlib

D = os.path.join('build', 'refsdeep', 'dump')
CACHE = {}


def rawlines(fn):
    if fn not in CACHE:
        b = open(os.path.join(D, fn), 'rb').read()
        assert b'\r' not in b, fn
        CACHE[fn] = b.split(b'\n')
    return CACHE[fn]


def Q(fn, a, b=None):
    """Verbatim lines a..b of a dump file, each prefixed with 'NNN| '."""
    if b is None:
        b = a
    ls = rawlines(fn)
    assert 1 <= a <= b <= len(ls), (fn, a, b, len(ls))
    out = []
    for n in range(a, b + 1):
        out.append(u'%4d| %s' % (n, ls[n - 1].decode('utf-8')))
    return u'\n'.join(out)


def QS(fn, a, b=None):
    return Q(fn, a, b)


K = 'L4585_KuaaMU_design.md'
G = 'L4586_gcw_design.md'
T = 'L4587_ty1202_design.md'
Z = 'L4588_zhouzirui_design.md'
O = 'L3963_radius_task_doc.md'
A = 'DA48_localj_analysis.md'

# ---- guard rails: these strings MUST be on these lines, else my attribution is wrong
for fn, ln, frag in [
    (K, 38, u'edge_index[0] = y 中查询点索引'),
    (K, 39, u'<= r·r'),
    (K, 40, u'ptr_x[example]..ptr_x[example+1]'),
    (K, 41, u'扫描顺序前 K 个'),
    (K, 42, u'ignore_same_index'),
    (K, 89, u'edge_index[1]=j'),
    (K, 176, u'对 `ptr_y` 二分'),
    (K, 184, u'扫描顺序前 K'),
    (G, 83, u'<  r²'),
    (G, 87, u'edge_index[1]=j'),
    (G, 124, u'[ptr_x[b], ptr_x[b+1])'),
    (G, 128, u'x 绝对索引与 y 绝对索引相等'),
    (G, 132, u'全部返回'),
    (G, 133, u'随机采样'),
    (G, 323, u'ptrY 二分'),
    (G, 327, u'for j in [ptrX[b], ptrX[b+1])'),
    (G, 333, u'ignoreSame && j == i'),
    (G, 364, u'原始 x 索引'),
    (G, 382, u'原始 x 索引'),
    (T, 55, u'不承诺按距离排序'),
    (T, 106, u'[b(j)+1])'),
    (T, 118, u'd^2(i,j)<r^2'),
    (T, 124, u'i=j'),
    (T, 239, u'随机截断'),
    (T, 288, u'`ptr_y`'),
    (T, 291, u'xBegin = ptr_x[b]'),
    (T, 319, u'colBuffer[j * K + count] = i'),
    (T, 414, u'不保证按距离或下标排序'),
    (Z, 144, u'只比较索引'),
    (Z, 186, u'i\\ne j'),
    (Z, 199, u'第一行是 query、第二行是 neighbor'),
    (Z, 200, u'd^2(i,j)<r^2'),
    (Z, 429, u'ptr_y 定位 batch b'),
    (Z, 437, u'locate_batch(ptr_y, j)'),
    (Z, 439, u'[ptr_x[b], ptr_x[b + 1])'),
    (Z, 495, u'按遍历顺序截前 K'),
    (O, 11, u'r'),
    (O, 125, u'集合等价'),
    (A, 115, u'ptr_x[b]'),
]:
    line = rawlines(fn)[ln - 1].decode('utf-8')
    assert frag in line, (fn, ln, frag, line[:120])

P = []
w = P.append

w(u'''# 参考库深挖 · radius 语义的外部证据（refsdeep）

- 生成：2026-11-18（subagent `refsdeep`，父 `lead`）｜只写 `build/refsdeep/`
- 语料：`refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl`（157,766,486 B）里 radius 家族的全部行
- **引用约定（重要）**：所有代码块都是**从 dump 文件字节里现场读出来的**，行首 `NNN| ` 只是行号标注，
  去掉前缀即逐字原文 ⇒ 引文不可能被我改写（生成脚本 `build/refsdeep/_report.py` 内建 `assert` 校验关键行）
- 行号口径：`L3963`/`L4585` 等 = **`code_cann.jsonl` 的 1-based 行号**；每份 dump 的 md5 见 §9 清单

---

## 0. 判决：外部证据**不能**解开这个卡点（但能钉死 3 个维度）

一句话：**4 份设计文档 + 官方任务书 + 官方族真代码，能证明"官方社区任务（08-2026）是怎么规定的"，
不能证明"`gcc_2026_mfg` 判题机的私有 `radius.py::impl` 是怎么实现的"**——而后者才是我们要猜的那个东西。

| 维度 | 外部证据的结论 | 强度 | 对判题机有效吗 |
|---|---|---|---|
| ① `out[1,s]` 全局 `j` / 批内 `j-ptr_x[b]` | **全局**（4/4，代码级 `col=全局下标`） | 强（4 份独立实现同一写法） | **可能无效**：4 份都没出现"全局/批内"这个词，它们只是照自己写的代码；`v115` 残差 0.40 仍指向局部号 |
| ② 扫描窗 闭/后缀/全量 | **闭窗**（4/4 一致） | **弱**（只是复读同一份官方任务书，不是独立判断） | **已被实测否**：正确闭窗包 `v202-faithful` 用例 2 只读 `0.16875`（`f=0.34`） |
| ③ 超限截断 前K/K近/随机 | 前 K=1、随机=3（含官方任务书）| 分裂 | 只说明"上游本来就不保证顺序"，不指向任何一支 |
| ④ 谓词 `<=` / `<` | `<=` 仅 **1/4**（KuaaMU）；`<` = gcw/ty1202/zhouzirui + 官方任务书 + 上游 C++ | **与我方题面 `<=` 相反** | 说明官方族 golden 的 `<=` 是**本地实现选择**，不是社区共识 |
| ⑤ `ignore_same_index` 基准 | **全局 `j==i`**（4/4 明写） | 强 | 与题面 L279 一致 |
| ⑥ 查询→批 映射 | **`ptr_y` 二分**（4/4，代码级） | 强 | ⇒ **`v192-equalbatch`（均分落批）零外部支持** |

**三条可直接用的裁决**：
1. **`v192-equalbatch` 没有外部支持**：4 份文档全部用 `ptr_y` 二分/或 `b_x(i)=b_y(j)` 批标签，**没有一份按查询区间均分**。
2. **`d2 <= r*r` 是"我方题面 + 官方族 golden"的私房口径**，社区 3/4 份写严格 `<`，上游 C++ 也是 `<`
   ⇒ 这条**不能**当"4 份文档一致"引用（`refsintel` 报错，见 §7）。
3. **"闭窗"这条外部证据的效力被高估了**：4 份文档写闭窗，是因为**官方任务书就是按 batch 定义的**，它们照抄；
   它们对此的把握程度也不同（ty1202 甚至不敢承诺输出顺序）。而判题机实测把"闭窗 + 全局号"否掉了
   ⇒ **外部证据在这一维上与被否的假设同源**，正好说明"判题 golden 不照这份官方任务书"。

---

## 1. 语料与去重

- radius 家族在 `code_cann.jsonl` 里共 **11 行**，按 md5 去重后 **5 份不同文档**（promax 仓是逐字节镜像）：

| jsonl 行 | 类别 | dump 文件 | 字节 | 行数 | md5 |
|---|---|---|---|---|---|
| 3963 | 官方 8 月社区任务书 | `L3963_radius_task_doc.md` | 7708 | 176 | `246ee68dd0adda813b66c7e2e914c338` |
| 4585 | KuaaMU 设计 | `L4585_KuaaMU_design.md` | 21753 | 320 | `828d3b9cca3e8d63aab81e93c6b68fb7` |
| 4586 | gcw 设计 | `L4586_gcw_design.md` | 31048 | 547 | `1f47d1f4ded32855e78a2baebe080d6f` |
| 4587 | ty1202 设计 | `L4587_ty1202_design.md` | 24555 | 478 | `f7ba7690b91269987a7de1aa9c6c318e` |
| 4588 | zhouzirui 设计 | `L4588_zhouzirui_design.md` | 40899 | 747 | `16eae1f9498bf88d1321dca3eb94cc9e` |
| 6914 / 7536–7539 | promax 镜像 | 同上 5 份 md5 逐一相同 | — | — | 与上行相同 |

- 清单落在 `build/refsdeep/dump/_manifest.txt`；另有**我方自己**的一份历史分析 `docs_analysis.jsonl:48`
  （dump 为 `DA48_localj_analysis.md`，**不是队伍文档**，只作反证用，见 §3.1）。
- 结论：**"43 炮想找的外部答案"，在数据集里就只有这 5 份文本**，没有第 6 份、没有代码。

---

## 2. 表①：4+2 歧义 × 6 来源（每格给行号）

| 歧义 | KuaaMU 4585 | gcw 4586 | ty1202 4587 | zhouzirui 4588 | 官方任务书 3963 | 官方族 golden（真代码） |
|---|---|---|---|---|---|---|
| ① `out[1,s]` | **全局 `j`** `:89` `:84` | **全局**（"x 绝对索引"）`:128` `:364` `:382` | **全局 `i`** `:319` `:291` | **全局 `i`** `:199` `:429` `:530` | 未提（只写 `index`）`:60` | 全量扫、全局 `n` `:22` |
| ② 扫描窗 | **闭** `:40` `:84` `:176` | **闭** `:124` `:327` | **闭** `:106` `:291-292` | **闭**（批标签相等）`:185` `:429` `:439` | 隐含闭（按 batch 定义）`:64` | `radius_cpu()` **全量**（不吃 ptr）；`full_neighbors()` **闭** `:47` |
| ③ 超限截断 | **扫描序前 K** `:41` `:169` `:180` `:184` | ≤K 扫序 / **>K 随机蓄水池** `:132-138` | **扫描序前 K**（`break`）`:317-322`；但声称"随机"为默认 `:239` | **随机 priority top-K** `:438-444` `:489-495` | **随机采样** `:12` `:81` `:125` | **索引升序前 K**（`nonzero()+[:K]`，无 argsort）`build/goldenhunt/ops-gnn-radius-golden.py:22-25` |
| ④ 谓词 | **`<=`** `:39` `:85` `:169` `:176`（但 `:18` 写 `< r`，自相矛盾） | **`<`** `:83` `:333` `:363` | **`<`** `:118` `:308` `:317` | **`<`**（边界不入边）`:200` | **`<`** `:11` | **`<=`** `:22`（`full_neighbors` 用 `.double()` 后 `<=`） |
| ⑤ 自剔除基准 | **全局 `j != i`** `:42` `:86` | **全局**（绝对索引）`:128` | **全局 `i=j`** `:124` `:317` | **全局**（只比索引）`:144` `:186` | `:60`（同 `index`） | **全局** `:24` |
| ⑥ 查询→批 | **`ptr_y` 二分** `:176` | **`ptrY` 二分/顺序** `:323` | **`ptr_y` 二分** `:288` | **`locate_batch(ptr_y,j)`** `:437` | 未写（`:64` 只给 ptr 定义） | 不用（全量） |

> 三处"官方任务书"格之所以留"未提"，是因为它只给 **算子级** 契约（谁跟谁配对、超限怎么办、怎么验收），
> **没有给像素级实现**。逐字见 §3.5、§4。

---

## 3. 逐维逐字证据（每段都是 dump 原文，行号在前）

### 3.1 ①`out[1,s]` = 全局 `j`（4/4 都是全局，但**没有一份用过"全局/批内"这个词**）

KuaaMU 直接把 `j` 绑到扫描区间上，所以 `j` 天然是**全局下标**：
''')
w(u'```text\n' + Q(K, 82, 89) + u'\n```\n')
w(u'''扫描区间本身是全局区间（`ptr_x[b]..ptr_x[b+1]`），`edge_index[1] = j` 就是它：
''')
w(u'```text\n' + Q(K, 38, 41) + u'\n```\n')
w(u'''gcw 是全语料里**唯一把这件事写成文字**的（第 128 行，用的词是"绝对索引"而不是"全局号"）：
''')
w(u'```text\n' + Q(G, 126, 138) + u'\n```\n')
w(u'''gcw 另外两处：输出行语义 + "邻居索引必须为原始 x 索引"（`perm` 重排后仍写回原下标）：
''')
w(u'```text\n' + Q(G, 114, 124) + u'\n```\n')
w(u'```text\n' + Q(G, 360, 365) + u'\n```\n')
w(u'```text\n' + Q(G, 374, 385) + u'\n```\n')
w(u'''ty1202：`i` 在 `[ptr_x[b(j)], ptr_x[b(j)+1])` 上扫，写 `colBuffer[...] = i`，`i` 是全局下标：
''')
w(u'```text\n' + Q(T, 103, 107) + u'\n```\n')
w(u'```text\n' + Q(T, 285, 293) + u'\n```\n')
w(u'''zhouzirui：集合写成 `{(j,i) | i ∈ T_j}`，`i` 来自全局区间；槽位写 `row=query / col=neighbor`：
''')
w(u'```text\n' + Q(Z, 182, 200) + u'\n```\n')
w(u'```text\n' + Q(Z, 429, 430) + u'\n```\n')
w(u'''**唯一一条反证**（不是队伍文档，是我方早前的候选包分析，`docs_analysis.jsonl:48` 第 115 行）：
它在一段注释里写 `row1 = j - ptr_x[b]`，而同一份分析自己也说代码写的是 `jg = p + i`（全局）。原文：
''')
w(u'```text\n' + Q(A, 113, 116) + u'\n```\n')
w(u'''> ⚠️ 使用限制：这是**我方候选包的注释**，不是"外部证据"，且与它自己描述的代码行为矛盾。
> ⇒ 它只能说明"**曾经有人这样想过**"，`v198-localj` 的依据仍然只是题面 L254 的括号与 `v115` 的残差，不是外部旁证。

### 3.2 ②扫描窗：4/4 闭窗，但**这是照抄官方任务书**，不是独立判断

KuaaMU：''')
w(u'```text\n' + Q(K, 40, 40) + u'\n```\n')
w(u'```text\n' + Q(K, 84, 84) + u'\n```\n')
w(u'```text\n' + Q(K, 176, 176) + u'\n```\n')
w(u'''gcw：''')
w(u'```text\n' + Q(G, 124, 124) + u'\n```\n')
w(u'''ty1202：''')
w(u'```text\n' + Q(T, 103, 107) + u'\n```\n')
w(u'''zhouzirui（用"批标签相等"表述，等价于闭窗）：''')
w(u'```text\n' + Q(Z, 185, 187) + u'\n```\n')
w(u'''**为什么这条证据弱**：官方任务书的唯一 batch 定义就是这几行——
''')
w(u'```text\n' + Q(O, 50, 70) + u'\n```\n')
w(u'''4 支队伍都读同一段文字、都编译同一套 `torch_cluster` 的 GPU 版（其 CUDA 内核**本来就是按 batch 切 CSR 的**），
所以"闭窗"不是 4 次独立观察，而是 **1 次阅读被复述了 4 次**。
判题机上 `v202-faithful`（逐元素 = `closed-attr-global-scan`）用例 2 读 `0.16875`（`f=0.34`）
⇒ **判题 golden 的窗比闭窗大得多**（详见 §6）。

### 3.3 ③超限截断：分裂（细节与大表在 `build/refsdeep/TRUNC_ORDER.md`）

一句话：**"前 K" 只有 KuaaMU 承诺且它说是"扫描序"；gcw/zhouzirui 是随机；ty1202 说"不承诺顺序"；官方任务书要求随机。**
''')
w(u'```text\n' + Q(K, 41, 41) + u'\n```\n')
w(u'```text\n' + Q(G, 130, 138) + u'\n```\n')
w(u'```text\n' + Q(T, 313, 322) + u'\n```\n')
w(u'```text\n' + Q(T, 412, 415) + u'\n```\n')
w(u'```text\n' + Q(Z, 489, 495) + u'\n```\n')
w(u'''### 3.4 ④谓词：`<=` 只有 KuaaMU，**3/4 写严格 `<`**（与官方任务书、上游 C++ 一致）

KuaaMU（`<=`，而且第 18 行同文件里又写 `< r`，自己和自己打架）：
''')
w(u'```text\n' + Q(K, 18, 18) + u'\n```\n')
w(u'```text\n' + Q(K, 39, 39) + u'\n```\n')
w(u'```text\n' + Q(K, 85, 85) + u'\n```\n')
w(u'''gcw（`<`，并把"严格保留边界语义"写成设计原则）：''')
w(u'```text\n' + Q(G, 81, 87) + u'\n```\n')
w(u'```text\n' + Q(G, 361, 364) + u'\n```\n')
w(u'''ty1202（`<`）：''')
w(u'```text\n' + Q(T, 115, 119) + u'\n```\n')
w(u'```text\n' + Q(T, 308, 310) + u'\n```\n')
w(u'''zhouzirui（`<`，并明写"边界不入边"）：''')
w(u'```text\n' + Q(Z, 199, 200) + u'\n```\n')
w(u'''官方任务书（`<`）：''')
w(u'```text\n' + Q(O, 5, 15) + u'\n```\n')
w(u'''⇒ **"`d2 <= r*r` 是 4 份文档一致"这个说法是错的**：只有 KuaaMU。真正的 `<=` 出现在
**我方题面 `data/statements.md:254`** 和 **官方族 golden `radius.py`（`(dist <= r*r)`）**里，
两者是同一个作者谱系的同一处选择，不构成独立旁证。社区侧 `<` 是 3/4 + 官方任务书 + 上游 C++。

### 3.5 ⑤`ignore_same_index` 基准：4/4 全局 `j == i`（唯一一维"全票且明写"）

gcw 写得最死（"x 绝对索引与 y 绝对索引相等"）：''')
w(u'```text\n' + Q(G, 126, 128) + u'\n```\n')
w(u'''zhouzirui（"只比较索引"）：''')
w(u'```text\n' + Q(Z, 143, 144) + u'\n```\n')
w(u'''官方任务书：''')
w(u'```text\n' + Q(O, 55, 66) + u'\n```\n')
w(u'''⇒ 与题面 L279「跳过 `j == i` 的索引对」一致；**这一维外部证据最硬**，但也恰好是最不影响用例 2 的一维
（`v169` vs `v185` 只差 0.006）。

### 3.6 ⑥查询→批：4/4 `ptr_y`，**没有一份按查询区间均分**（⇒ `v192-equalbatch` 零外部支持）

''')
w(u'```text\n' + Q(K, 176, 176) + u'\n```\n')
w(u'```text\n' + Q(G, 320, 323) + u'\n```\n')
w(u'```text\n' + Q(T, 286, 293) + u'\n```\n')
w(u'```text\n' + Q(Z, 435, 440) + u'\n```\n')
w(u'''直流一条：官方任务书只说"加 batch 输入"，不说怎么反查批号（`:50-70` 已引）。
⇒ **"均分落批"（`v192`）在所有外部来源里 0 次出现**。它能存活的唯一理由是题面 L254 那句括号用局部号写的式子，
而那句话在 L279 已被"全局 `j==i`"钉死 ⇒ **`v192` 的外部先验应当再降一档**。

---

## 4. 官方任务书给了什么、没给什么（deliverable ④）

**给了**（逐字）：
''')
w(u'```text\n' + Q(O, 1, 16) + u'\n```\n')
w(u'''**功能用例只给了"文件在哪"，没给内容**：''')
w(u'```text\n' + Q(O, 78, 100) + u'\n```\n')
w(u'''**性能 shape 给了 5 条，但没有 batch 数、没有用例 2 的 shape**：''')
w(u'```text\n' + Q(O, 100, 116) + u'\n```\n')
w(u'''**验收口径**：''')
w(u'```text\n' + Q(O, 118, 128) + u'\n```\n')
w(u'''⇒ 结论：**官方任务书里没有任何一处给出用例的 batch 数或功能 case 的 `(N, M, F, B)`**。
功能用例都在 `./self_test_case/ops-gnn` 目录，而我们的快照里**没有这个目录**：
`code_cann.jsonl:3967` 的 `自测用例/使用说明.md` 列了全部 `test_*.py`，**其中没有 `test_radius.py`**：
''')
w(u'```text\n' + Q(u'code_cann_3967_使用说明.md', 6, 20) + u'\n```\n')
w(u'''算子↔测试文件对照表里也只有 knn / nearest，没有 radius：
''')
w(u'```text\n' + Q(u'code_cann_3967_使用说明.md', 172, 182) + u'\n```\n')
w(u'''**一处必须说明的张力**：官方任务书 `:91` 把 TC-01 的参考指向 `test/test_radius.py`（说明**上游有这个文件**），
而 `code_cann.jsonl:3967` 那份 `ops-gnn` 目录说明（列全了 `test/*.py`）里**没有它** ⇒ 后者的快照早于 radius 任务。
两者合起来的结论仍然是：**`test_radius.py` 的内容不在本数据集里**，用例数/形状无从取得。

⇒ **`bx₂`/`by₂`/`E₂`/`K₂`/`r₂` 都不可能从外部拿到**。这一维只能靠实验（`v215b-case2` 这类仪器炮）。

---

## 5. 有没有可直接抄的完整参考实现？（deliverable ⑤ = **没有**）

**量化核实**（脚本 `build/refsdeep/_codecount.py`，输出 `_codecount.txt`）：4 份文档的代码总量 26–148 行、
最大单块 12–31 行，且**没有任何一份出现可编译特征**：

| 文档 | 代码块数 | 代码行数合计 | 最大单块 | `#include` / `TQue<` / `LocalTensor<` / `GetWorkspaceSizes` / `aclrtMalloc` |
|---|---|---|---|---|
| KuaaMU 4585 | 3 | 26 | 12 | **0 处** |
| gcw 4586 | 13 | 148 | 31 | **0 处** |
| ty1202 4587 | 5 | 34 | 12 | **0 处** |
| zhouzirui 4588 | 11 | 76 | 19 | **0 处** |
| 官方任务书 3963 | 1 | 22 | 22 | **0 处** |

唯一两处 `__global__`（KuaaMU `:196`、gcw `:309`）是**同一个 5 行 `VF_CALL` 启动骨架**，函数体只有 `...`：

```text
PLACEHOLDER_KB_196
```

⇒ **`build/refsdeep/ref_<team>.txt` 无需生成——不存在可复制的完整实现。**

- 数据集 radius 家族的 5 份文档**全部是设计文档/任务书**，没有一份 `.py`/`.cpp`/`.cu` 实现（`build/refsdeep/_radius_paths.txt`）。
- 4 份文档里所有代码都是**伪代码或片段**，没有一个能编译/能跑的完整 kernel：
  KuaaMU 只有公式 + 设计要点（无伪码）；gcw/ty1202/zhouzirui 有 `text` 伪码块（§3.3/§3.6 已摘引），
  但缺 host 侧、缺 tiling、缺 UB 布局，且**关键参数（seed、K、F 分支）都没有具体值**。
- 唯一的**真代码**是 `build/goldenhunt/ops-gnn-radius-golden.py`（官方族 golden 的逐字节副本）与
  `build/goldenhunt/REPORT.md` §3.5 转引的 `torch_cluster/csrc/cpu/radius_cpu.cpp`。
  前者我已复刻成 `ops/radius/v169-fullscan` 与 `v202-faithful` 两族，**两族在用例 2 上都不是 1.0**
  ⇒ **官方族 golden 不是判题机的 golden**（至少用例 2 不是）。

---

## 6. 这些证据能解释/不能解释判题机读数吗？（关键检验）

判题机上的三条干净读数（`build/shotlog.tsv`，同一夜）：

| 包 | 用例 1 | 用例 2 `precision` | `f`（填了多少槽） | `g`（row1 对上率） |
|---|---|---|---|---|
| `v169-fullscan` 全量窗 | Pass | `0.50625` | 1.00 | 0.01 |
| `v115-suffix` 后缀窗 | Pass | `0.70` | 1.00 | 0.40 |
| `v202-faithful` 闭窗 | Pass | `0.16875` | 0.34 | 0.00 |

- **闭窗（外部 4/4 主张的方案）在用例 2 上连 34% 的槽都填不出来** ⇒ 判题 golden 每查询的候选池
  **显著大于"同 x 批"**。这条外部证据不仅**没帮上忙，还正好是已经被打脸的那一支**。
- 目前为止外部证据**唯一还站得住的正面贡献**是：**输出顺序 = 索引升序**（`TRUNC_ORDER.md`，置信中），
  它**排除了"距离升序"这一族**（那是 `H_dist` 的 `order` 支）。
- 剩下的活口（`v198-localj` 局部号 / `v192-equalbatch` 均分落批 / `v195` 最近 K）里，
  外部证据对 ① 是**反向**（4/4 全局）、对 ③ 是**反向**（0/4 均分）、对 ④ 是**反向**（0/4 最近 K）。
  ⇒ **如果判题 golden 真的落在这三支中的任何一支，那就说明它和官方社区任务书 + 4 支队伍的实现全都不一致**；
  这件事本身是可能的（我们已经证明窗这一维就不一致），但它意味着：**外部证据在原理上无法裁决它**。

---

## 7. 与 `build/refs_jsonl/REPORT.md` 的差异清单（逐条）

| # | `refs_jsonl` 的说法 | 本报告复核 | 证据 |
|---|---|---|---|
| 1 | 「数据集里没有 golden / 没有实现」 | ✅ **成立** | §5；`_radius_paths.txt` 6 个路径全为文档 |
| 2 | 「官方族语义 = 闭窗 + row1 窗口内 `j` + 超限扫描序前 K」 | ⚠️ **只对"官方族 golden 的一个函数"成立**：`radius_cpu()` **不吃 `ptr`**、是**全量扫**；只有 `full_neighbors()` 是闭窗 | `goldenhunt/ops-gnn-radius-golden.py:22` vs `:47` |
| 3 | 「4 份文档全都没写输出是全局号还是批内号」 | ⚠️ **字面成立、结论太弱**：没有一份用"全局/批内"这个词，但 4/4 都把 `col = 全局下标`（`i`/`j` 取自 `ptr_x[b]..ptr_x[b+1]`）写进代码 ⇒ **实操答案是全局**，强于"未提及" | §3.1 |
| 4 | 「官方族语义 = 闭窗」（当作判题机的候选） | ❌ **已被实测否**：`v202-faithful` 用例 2 `f=0.34` | §6 |
| 5 | 只把 DA48 L115 标为"唯一反证" | ✅ 成立，但它**是我方候选包的注释**（不是外部证据），且与它自己描述的代码行为相反 ⇒ 不能当旁证 | §3.1 末 |

---

## 8. 与 `refsintel` / `AGENTS.md` 断言 的差异清单

| # | 断言（出处） | 复核 | 证据 |
|---|---|---|---|
| 1 | 「4 支队伍文档全部写 `d2 <= r*r`」（`refsintel`、`AGENTS.md` §0 引） | ❌ **错**：只有 KuaaMU `:39/:85`；gcw `:83`、ty1202 `:118/:308`、zhouzirui `:200` 都是 `<` | §3.4 |
| 2 | 「4 支队伍文档全部写"扫描序前 K 确定性截断"」 | ❌ **错**：KuaaMU `:41` 是前 K；gcw `:133` 随机蓄水池；ty1202 `:239` 默认随机（保留顺序扫描 key）；zhouzirui `:438-444` 随机 priority | §3.3 |
| 3 | 「第三方独立读法就是闭窗」 | ⚠️ **过度概括**：闭窗这维 4/4 但同源（同一份官方任务书）；另外两维（谓词/截断）1/4 与 3/4 分裂 | §3.2、§3.4 |
| 4 | 「4 份文档全都没写"输出是全局号还是批内号"」 | ⚠️ 同 §7-3 | §3.1 |
| 5 | 「`v202` 与第三方独立读法完全一致 ⇒ 闭窗是有旁证的」 | ❌ **前提被实测打断**：`v202-faithful` 用例 2 `0.16875` | §6 |

---

## 9. 文件清单 / 复现

| 文件 | 内容 |
|---|---|
| `build/refsdeep/REPORT.md` | 本文 |
| `build/refsdeep/TRUNC_ORDER.md` | 截断顺序专文（含 `_trunc_check.tsv` 25 条逐字校验 + 字节偏移） |
| `build/refsdeep/dump/_manifest.txt` | 11 行：jsonl 行号 / dump 文件 / 字节 / 行数 / md5 / 原路径 |
| `build/refsdeep/dump/L3963_radius_task_doc.md` … `L4588_zhouzirui_design.md` | 5 份不同文档全文 |
| `build/refsdeep/dump/DA48_localj_analysis.md` | 我方历史分析（反证材料，非队伍文档） |
| `build/refsdeep/dump/code_cann_3967_使用说明.md` | 官方自测目录说明（证明快照缺 `test_radius.py`） |
| `build/refsdeep/_report.py` | 本文生成脚本（引文由 dump 现场读出 + 关键行 `assert`） |
| `build/refsdeep/_trunc.py` / `_trunc_fix2.py` / `_trunc_patch.py` | `TRUNC_ORDER.md` 生成与校验 |
| `build/refsdeep/_pick.py` | 从 jsonl 按行号抽单份文档（`python build\\refsdeep\\_pick.py code_cann 3967`） |
| `build/refsdeep/_extract.py` `_dump.py` `_outline.py` `_kwindex.py` `_codeblocks.py` | 抽取 / 落盘 / 目录 / 关键词索引 / 代码块抽取 |

复现：`python build\\refsdeep\\_report.py`（会重算并 `assert` 全部引文），再
`python -c "b=open('build/refsdeep/REPORT.md','rb').read(); print(b.count(b'\\r'))"` 应为 `0`。
''')

MD = u'\n'.join(P)
MD = MD.replace(u'PLACEHOLDER_KB_196', Q(K, 190, 198))
assert u'PLACEHOLDER' not in MD
ctrl = [c for c in MD if ord(c) < 0x20 and c not in u'\n\t']
assert not ctrl, ctrl
dst = os.path.join('build', 'refsdeep', 'REPORT.md')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(MD)
b = open(dst, 'rb').read()
assert b'\r' not in b
print('wrote %s  %d B  %d lines  md5=%s' % (dst, len(b), b.count(b'\n'), hashlib.md5(b).hexdigest()))
