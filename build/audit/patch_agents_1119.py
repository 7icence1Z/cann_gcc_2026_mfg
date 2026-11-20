# -*- coding: utf-8 -*-
"""AGENTS.md 11-19 校订：归档已作废的绿块、在最前面写进新现状、修正额度与炮数。

只改 AGENTS.md 与新建 build/overnight/ARCHIVE_AGENTS_1119.md。
每一处替换都先断言锚点，不匹配就整体不写。
"""
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
CAP = 65141
P = os.path.join(ROOT, 'AGENTS.md')
ARCH = os.path.join(ROOT, 'build', 'overnight', 'ARCHIVE_AGENTS_1119.md')


def blk(s):
    return s.strip('\n').split('\n')


HEADER = ('## 0. 一句话现状（**2026-11-19 00:3x 更新** —— 先读下面 🆕 块；'
          '🟢 绿块已归档、结论作废）')

NEW_TOP = blk(r"""
> # 🆕🆕 2026-11-19 00:3x **现状（最先读这一块）**
>
> **台账 94 炮**（`build/shotlog.tsv` 94 行；`python tools/shots_verify.py` ⇒ `OK 台账三要素 94 / 94`）。
> 用例 1 稳定 Pass；**用例 2 从未到 1.0**。
> **额度：11-18 用尽 50/50；11-19 发了 2 发（第 93、94 炮），剩 48。节奏下限 10 min。**
> **🛑 用户 2026-11-19 00:3x 决定：不再发炮，转文档阶段。** 下面 §五 是不发炮期间的活。
>
> ## 一、本轮唯一新增的硬知识：`row0` 的错误**按查询成块**，而且能用格点精确读出来
> 第 94 炮 `v279-halfsplit`（00:10:43，sid `6afdce0485ad43bbe0938a76`）：用例 1 **Pass** `51.122 µs`、
> 用例 2 **WA `0.225` = `9/40`（精确落在格点）**。
> 设计：`row0` 只在**前一半查询**（`i*2 < m`）写 `i`，其余槽写 `-2`（`∉ [-1,n) ∪ [-1,m)`，永不命中），`row1` 恒 `-2`
> ⇒ `matched = c1·K`、`E = m·K` ⇒ **`p = c1/(2m) = c1/40`，与 `K / E / n / D` 全部无关**。
> ⇒ **`c1 = 9`：前 10 个查询里 9 个的 `row0` 是对的，只有 1 个不对。**
> ① 落在 `1/40` 格点 ⇒ 抽签噪声没掺进来，且**块模型成立**；② `c1 = 10` 才是"全对"、`3` 才是"前 7 个错"
> ⇒ **分界在 `i ≈ 9`**；③ 昨天 `v274` 读 `0.65 = 13/20` ⇒ 两天"对的查询数"不同（13 → 9）
> ⇒ **异类集合随抽签变**。
> **两个候选尚未分辨**（下一发才分得开，现在不发）：
> **H-A 批结构** —— 批 0 对、批 1 起不对；批 0 恰是 `py[0] = px[0] = 0` 那一批，"加 ptr 基址"的写法在批 0 上退化成 `i`。
> **H-B 数据相关** —— 异类是逐查询的数据现象（0 邻居 / 顶满 `K` / 点重合），与批号无关。
>
> ## 二、连带订正：`v256`「`i − py[b]` 已被干净否掉」**不能当已知量用了**
> `v256` 写 `row0 = i − yb`（`yb = seg ? py[b] : 0`）。因为 `probe ⇒ kcap = 0 ⇒ cnt = 0`，
> 它确实把**全槽**都写成 `i − yb`，形式上仍是干净单变量表 —— 但它读 `0.0125`。
> 若 `yb` 真是 `py[0] = 0`，批 0 的查询会退化成 `row0 = i` ⇒ 至少该读到 `c1/40`。**两件事不能同时为真。**
> 出口三条：`py[0] ≠ 0` / `seg` 在用例 2 上其实是关的 / **host 传下去的 `py` 不是题面的 `ptr` 偏移量**。
> ⇒ 在 `yb`、`xb` 的真实内容被证实前：**别再说"批内局部号坐标系已被否掉"**，也别拿 `v219`（`row1 = j − xb`）
> 去否 `row1` 的局部号。⇒ 这条很可能意味着**我们批相关的代码一直在用错的数据**，
> 而 `v218` 的 `0.7125` 是唯一一个归因到"扫描起点"的读数。
>
> ## 三、第 93 炮的方法论教训（`v278-portfolio`，**预登记落空**）
> 用例 2 读 `0.05625`（`18/320`），**比预登记的最低值 `0.081` 还低**。病根是**单发多候选 = 单发零裁决力**：
> 4 个候选按 1/2、1/4、1/8、1/8 分给 4 个查询组，读数 = 四个贡献之和；真值不在候选集里就只能**落到两档之间**。
> ⇒ **纪律：一发一个候选，或者先证明候选集完备。**（与锚点尺 17 炮"不可裁决"是同一个病。）
>
> ## 四、③（ASK / 官方回放）**永久不可用**
> 用户 11-18 23:5x：「已知所有询问通道和选手交流都关闭」⇒ [`build/asks/`](build/asks/README.md) 那两问**发不出去**，别再等回放。
> 仪器只剩两样：**提交（每发一个标量）** + **本地/CPU 分析**。
>
> ## 五、不发炮期间该做什么
> 1. **把 94 炮收敛成可交接文档**（本轮已做：`AGENTS.md` 本节 + `build/overnight/FIRE_1119.md` + 各包 `NOTES.md`）；
> 2. **恢复 CPU UT（tikicpulib）是第一优先**——要把 §二 那条 `yb`/`xb` 查清，本地必须有能看见 `seg` 分支的仪器。
>    实例现已关机、核时停表，`/mnt/workspace/radius_ut` 留着；重启要花核时，**由用户决定**；
> 3. 若哪天恢复发炮，**第一发**：同一个探针打到**后一半**查询（`p = c2/40`）——
>    `c2 ≈ 9` ⇒ H-B 上位；`c2 ≈ 0` ⇒ H-A 上位、`py` 那条线立刻变成主线。
""")

PTR_GREEN = blk(r"""
> # 🟢🟢🟢 2026-11-18 14:5x **"连续死区带 / 死槽几何"（整块已作废，原文已归档）**
> **原文全在** [`build/overnight/ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md) §A
> （锚点尺 7 炮全表、`0.025E` 冲突、H-A/H-B、"`20|m`"论证、"最坏情况上限"、"▸ 深度"五层表都在那里）。
> **为什么整块作废**：上面 🔴🔴🔴 16:2x 与 🔴 18:0x 两块已判定**锚点尺（`v255`–`v271`）不可裁决**
> （`F` 跨炮不稳定、三发互斥）⇒ 死槽的**几何形状不是可裁决对象**。
> **仍然成立、可以引用的只有四条**：
> ① 活槽总量 `0.85E`（`v255` 单发）；
> ② `m₂ = 20`（`v258` 顶满 ⇒ `4|m`，加 `v264` 容量反解 ⇒ 唯一解）；
> ③ `K` **零证据**（只知道 `K ∈ {4,8,12,…}`），禁止当已知量；
> ④ 死槽那 `15%` 里 golden 的 `row0` 既不是 `i` 也不是 `i − py[b]` —— **后半条现按本文 §二 降级**。
> ⚠️ 任何"按 `m = 20 / K = 8 / 固定 15% 死槽"去修正式算子"的动作仍然禁止。
""")

NEW_294 = ('**04 Radius 已连跑 94 炮（`build/shotlog.tsv` 94/94 三要素齐全，`python tools/shots_verify.py` exit 0）：'
           '用例 1 稳定 Pass（36–56 µs，tbest 9.163 ⇒ 约 4×），用例 2 从未到 1.0 ——')
NEW_296 = ('**额度：11-18 用尽 50/50；11-19 发了 2 发（第 93、94 炮：`0.05625` / `0.225`），剩 48。'
           '节奏下限 10 min（见下方 10:06 块）。🛑 11-19 00:3x 用户决定不再发炮。**')
NEW_305 = ('**现行依据只看三处**：本文顶部 🆕 块（11-19 现状与 `c1 = 9`）、'
           '[`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮台账）、'
           '`build/shotlog.tsv`（唯一台账）。'
           '\n**历史文档的地位**：`build/*/REPORT.md` 是**当时的知识快照，不再改写**；'
           '凡与本文冲突，以本文顶部 🆕 块为准。全仓文档体检见 `build/audit/DOC_AUDIT_1119.md`。')

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    txt = f.read()
assert '\r' not in txt, 'AGENTS.md 里有 CR'
orig_size = len(txt.encode('utf-8'))
lines = txt.split('\n')


def find(prefix, start=0):
    for i in range(start, len(lines)):
        if lines[i].startswith(prefix):
            return i
    raise AssertionError('锚点找不到: ' + prefix[:60])


# ---------- 1. 底部：额度 / 出炮依据 ----------
i294 = find('**04 Radius 已连跑 90 炮')
assert lines[i294 + 1].startswith('索引类输出只有 precision = 1.0 算 Pass'), lines[i294 + 1][:40]
assert lines[i294 + 2].startswith('**额度：11-18 当日已用 48/50'), lines[i294 + 2][:40]
i305 = find('**现行出炮依据只看三处**')
assert i305 > i294
lines[i305] = NEW_305
lines[i294 + 2] = NEW_296
lines[i294] = NEW_294

# ---------- 2. 归档绿块 ----------
i_g = find('> # 🟢🟢🟢 2026-11-18 14:5x')
i_after = find('> # 🧾 2026-11-18 13:5x', i_g + 1)
assert i_after > i_g + 20, (i_g, i_after)
archived_green = lines[i_g:i_after]
lines[i_g:i_after] = PTR_GREEN

# ---------- 3. 顶部：改标题 + 插入新现状块 ----------
i0 = find('## 0. 一句话现状')
assert lines[i0 + 1] == '', repr(lines[i0 + 1])
lines[i0] = HEADER
lines[i0 + 2:i0 + 2] = NEW_TOP + ['']

# ---------- 4. 容量检查：超了就压缩 ask 块（并入归档 §B） ----------
out = '\n'.join(lines)
size = len(out.encode('utf-8'))
archived_ask = []
if size > CAP:
    i_ask = find('> # 🔵 2026-11-18 18:5x')
    i_ask_end = find('> # 🟣 19:5x 反证轮', i_ask + 1)
    assert i_ask_end > i_ask + 5
    archived_ask = lines[i_ask:i_ask_end]
    lines[i_ask:i_ask_end] = blk(r"""> # 🔵 2026-11-18 18:5x **撤回 `v272-ptrend`（原文归档 §B）**
> 理由（仍然有效）：`ptr` 末项与张量 shape 在合规输入下**恒等**（题面 L267），且 `M` 在核里身兼两职
> （`o1 = o0 + m*k` 必须用输出 shape；只有 `q0 = m*bid/bn` 可以换）⇒ 换过去读出的 WA 无法归因。
> **那两问（`ASK_1` 端点 / `ASK_2` 语义回放）已永久发不出去**（见🆕块 §四），`build/asks/` 只作存档。
""")
    out = '\n'.join(lines)
    size = len(out.encode('utf-8'))

bad = [c for c in out if ord(c) < 0x20 and c != '\n']
assert not bad, '控制字符: %r' % bad[:5]
assert size <= CAP, '仍超上限: %d > %d' % (size, CAP)
assert out.endswith('\n')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)

# ---------- 5. 写归档 ----------
AL = ['# AGENTS.md 归档（2026-11-19 00:3x）', '']
AL.append('> 这个文件只收 **AGENTS.md 里被整段移出的大块**。移出的原因写在每节抬头；')
AL.append('> 正文仍引用它，是为了"追溯"而不是"生效"——**引用前先看它的状态标记**。')
AL.append('')
AL.append('## §A 2026-11-18 14:5x「连续死区带 / 死槽几何」（整块作废）')
AL.append('')
AL.append('移出理由：锚点尺（`v255`–`v271`，17 炮）已判**不可裁决**；')
AL.append('保留价值：它是"为什么不能用 4 槽精度做几何推理"的完整现场记录。')
AL.append('仍然成立的四条见 `AGENTS.md` 顶部指针块。')
AL.append('')
AL.extend(archived_green)
AL.append('')
if archived_ask:
    AL.append('## §B 2026-11-18 18:5x 撤回 `v272-ptrend` 与两问全文（作废：询问通道已关闭）')
    AL.append('')
    AL.extend(archived_ask)
    AL.append('')
atxt = '\n'.join(AL) + '\n'
bad2 = [c for c in atxt if ord(c) < 0x20 and c != '\n']
assert not bad2
with io.open(ARCH, 'w', encoding='utf-8', newline='\n') as f:
    f.write(atxt)

print('AGENTS.md  %d B -> %d B  (cap %d, 余 %d)' % (orig_size, size, CAP, CAP - size))
print('  归档绿块 %d 行, 归档 ask %d 行' % (len(archived_green), len(archived_ask)))
print('  归档文件 %s  %d B' % (ARCH, len(atxt.encode('utf-8'))))
print('  行数 %d' % out.count('\n'))
