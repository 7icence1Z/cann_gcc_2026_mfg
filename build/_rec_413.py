# -*- coding: utf-8 -*-
"""① 补 v169-fullscan/NOTES.md §5（它一直没记自己的 sid ⇒ 台账被 v220 抢注）
   ② 记第 6 炮 v219-wraplocal/NOTES.md §5
   ③ FIRE_1118.md 追加 §4.13
"""
import io
import os

SHOTS = {
    'v169-fullscan': dict(
        sid='6afbd25a6bd0f9be37bea969', t='2026-11-17 12:04:42',
        c1='Pass', c1t='49.904', c2='0.50625', c2t='10.677',
        note='全量窗 + 扫描序从 0 起（本包 = 底座只改一行 `args_.seg = false`）'),
    'v219-wraplocal': dict(
        sid='6afc9dc06bd0f9be37313a56', t='2026-11-18 02:32:32',
        c1='Pass', c1t='46.740', c2='0.325', c2t='17.513',
        note='环绕窗 + `row1 = j - ptr_x[b]`（批内局部号），相对 v218 唯一变量 = `row1` 坐标系'),
}


def patches_dir():
    """两个包的 NOTES 追加 §5。"""
    for pkg, d in SHOTS.items():
        p = 'ops/radius/%s/NOTES.md' % pkg
        assert os.path.isfile(p), p
        t = io.open(p, encoding='utf-8', newline='').read()
        assert '\r\n' not in t
        assert d['sid'] not in t, '%s 里已经有这个 sid 了' % pkg
        extra = (
            '\n## 5. 提交读数（三要素）\n\n'
            '| 项 | 值 |\n|---|---|\n'
            '| 变体 | `%s` |\n'
            '| sid | `%s` |\n'
            '| 提交时间（+08:00） | %s |\n'
            '| 用例 1 | **%s `%s µs`** |\n'
            '| 用例 2 | **WA `precision = %s`**（`%d/160`）`%s µs` |\n'
            '| 用例 3–8 | `Skipped`（判题遇首个失败即停） |\n\n'
            '语义：%s。\n\n'
            '> 本表由 `python tools/shots.py sync` 之外的手写补录产生（2026-11-18 02:5x），'
            '目的是让 sid 出现在**本包自己的** `NOTES.md` 里：'
            '`tools/shots.py collect()` 用 `NOTES.md` 的 sid 做第一步映射（`setdefault`、目录名字典序优先），'
            '缺 sid 的包会被**后来新建的、引用了该 sid 的包**抢注（`v169` 的 `6afbd25a…` 一度被记成 `v220-fulllocal`）。\n'
        ) % (pkg, d['sid'], d['t'], d['c1'], d['c1t'], d['c2'],
             round(float(d['c2']) * 160), d['c2t'], d['note'])
        t2 = t.rstrip('\n') + '\n' + extra
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t2)
        b = open(p, 'rb').read()
        assert b.count(b'\r\n') == 0
        s = b.decode('utf-8')
        assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
        print('  %s  %d -> %d B' % (p, len(t.encode('utf-8')), len(b)))


patches_dir()

# ---------------------------------------------------------------------------
F = 'build/overnight/FIRE_1118.md'
t = io.open(F, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## 4.13' not in t

SEC = r"""
## 4.13 第 6 炮（`v219-wraplocal`，02:32:32）**实测**：`0.325` —— `H_local` 没有得到支持

**读数**：sid `6afc9dc06bd0f9be37313a56`，用例 1 **Pass `46.740 µs`** / 用例 2 **WA `0.325`（`52/160`）`17.513 µs`** / 用例 3–8 `Skipped`。
台账 **48/48**（`python tools/shots_verify.py`）。

### 4.13a 先记一条**我自己的账本 bug**（比读数更重要）

`tools/shots.py collect()` 的第一步是「扫 `ops/radius/*/NOTES.md`，用 `SID_RE` 抓 sid ⇒ `m.setdefault(sid, dirname)`」，
目录按字典序、`setdefault` 先到先得。`v169-fullscan` **自己的 NOTES 里从来没记过它的 sid**，
于是今晚新建的 `v220-fulllocal`（其 NOTES 引用 `v169` 那一行做证据）**把 `6afbd25a…` 抢注了**：
`python tools/shots.py sync` 之后，`2026-11-17 12:04:42` 那一炮的包名从 `v169-fullscan` 变成 `v220-fulllocal`。
⇒ 已在本炮记账时**同时补上 `v169/NOTES.md` §5**（含 sid），复跑 sync 后名字已复原。
⇒ **教训（新增纪律）**：**任何被当作对照基线的包，必须在自己的 NOTES 里写下自己的 sid**；
否则台账的包名会被后来者劫持，而 `setdefault` 是静默的、不报错。
⇒ 顺带发现第二条同类问题：`2026-11-17 12:49:41` 那行的包名是 `v115`，而 `ops/radius/v115` **目录不存在**
（`Get-ChildItem -Directory -Filter 'v115*'` 只有 `v115-suffixlocal`）。它是否是同一个 8 文件包**无法证明** ⇒
「同一包两次读数 `0.70` vs `0.5875` 之差 = 0.1125」这条**噪声直测不能引用**（纪律 11：恒等式/巧合先算概率）。
⇒ 全仓 `kernel md5` 分组已扫完（187 个 `radius.cpp`），唯一一组同 md5 是
`3d62a584…`（`v115-suffixlocal` / `v175-spinprobe` / `v180-allempty` / `v216-rzero`），
但其中 3 个的差异在 **`op_host`**（探针/自旋/清零），**不是同语义** ⇒ 依然拿不到干净的噪声直测。
⇒ **结论：截至第 6 炮，"用例 2 每炮重随机"这句话仍然只有间接支撑，没有直测**。这直接限制了下面的一切判断。

### 4.13b `0.325` 怎么读（两件事都要说，不许只挑对自己有利的）

**① 它不构成对 `H_local` 的干净否证，但确实把 S3 的先验打掉了。** 跨炮比较不受保护（`f` 与 golden 填充率都随 shape 变），
所以严格讲只有「没到 1.0」这一条是硬的。可是 `0.325` 距 `0.7125` 的落差是 `0.3875`，
而 `H_local` 的**先验预测是 `1.0`**（`v218` 已经是"池覆盖满分 + 起点正确 + 只差坐标系"）——
一个"只差坐标"的改动把读数**打低而不是打高**，与 S3 的机制方向相反。⇒ **S3 降级为"未兑现"，`row1 = 全局 j` 保留。**

**② 但 `0.325` 与 `0.7125` 在槽级恒等式下**不能**同时成立** —— 这是一个必须写下来的硬矛盾：

记 `E` = 槽数、`u` = 两边都非空的槽、`r` = 其中两元素都相等的槽、`e` = 两边都空的槽，`p = (u + r + 2e)/(2E)`。
`v218` 与 `v219` **只在 `row1` 写什么上有差别** ⇒ 两者的填充掩码逐位相同 ⇒ 在**同一 shape** 下 `u`、`e` 必须相同。
`v218`：`u + r + 2e = 1.425E`，且 `r ≤ u ≤ E`、`e ≤ E/160` ⇒ **`u ≥ 0.706E`**。
`v219`：`u + r + 2e = 0.65E` ⇒ 至少要 `u ≤ 0.65E`，与上一行冲突。
⇒ **两个读数不可能来自同一 shape**；而同一 shape 又必须成立（因为我们只改了 `row1` 的值）。
⇒ 唯一自洽的出路：**`e` 与 golden 填充率在判题机上逐炮变化**，即 `v186` 的 `1/160` 只是**它那一炮**的比例。
⇒ 这条一旦成立，**"`u ≈ 1`、`r ≥ 0.4125`"这两条我在 §4.10/§4.12 反复引用的硬界全部降级为"某一炮的性质"**。
⇒ 我把这一条**按最坏情况**记账：**不再用 `r ≥ 0.4125` 做任何排序依据**（此前凭它推的 S3/S2/S4 先验偏高，现撤回一半）。

### 4.13c 那么今晚还剩什么站得住

1. **池必须覆盖全数组**（`v169`/`v218` 两炮独立支持，且 `v202` 闭窗覆盖只有三成）——这条跨炮也稳，因为它只需要"我们填得比 golden 少 ⇒ `u` 被压"。
2. **`row1 = 全局 j`、`row0 = i`**（`v219` 打低；`row0` 从 `v169` 的 159/159 起就满分）。
3. **起点在 `ptr_x[b]` 附近**（`v169` 从 0 起 `r ≈ 0`；`v115`/`v218` 从 `px[b]` 起都明显更高）。
4. **剩下的缺口只在"取哪 K 个、按什么顺序落槽"**——这一维在**满覆盖率**上只测过一个取值（扫描序/环绕序）。
   官方族真代码是 `nonzero()` + `[:K]`（天然索引升序）⇒ **`distidx`（K 近 + 索引升序）在满覆盖池上从未打过**，
   而 `v195` 那一炮是打在**后缀窗**上的（覆盖率不满，读数不可归因）⇒ **这是当前先验最高的未打格**。

### 4.13d 之后两炮（预登记）

- **03:02 第 7 炮 = `v221-wrapsorted`**（已建、门禁 `PASS`、`S6 = wrap-attrlocal-global-scanidx`、kernel md5 `e973ac79fd88`、`+11/−0` 单 hunk）：
  环绕扫描 + **输出前按 `j` 升序**。预登记：`1.0` ⇒ S4 定案；`≈0.71` ⇒ S4 与 `v218` 等价（说明跨环绕点的查询极少）；`<0.5` ⇒ 排序把左右邻接关系彻底打散（说明 golden 的顺序既非环绕也非升序）。
- **03:33 第 8 炮候选 = `v222-wrapdistidx`**（在建）：池 = 全数组（与 `v218` 同覆盖）+ **取距离最近的 K 个、按 `j` 升序落槽**（= 官方族 `nonzero()`+`argsort` 读法，`wrap-attrlocal-global-distidx` 格）。
  这是"`v195` 的正确做法"——**同覆盖下的单变量**，也是 §4.13c ④ 指出的最高先验格。

### 4.13e 一条纪律补充（今晚第三次踩同一类坑）

`v169` 的 sid 被劫持、`v115` 那行对不上目录、`0.325`/`0.70` 的"重复读数"用生日悖论一算完全在随机范围内——
**三次都是"引用了没有独立来源支撑的台账字段"**。⇒ 今后写任何"同一包/同一 shape"的话之前，先跑一遍：
①`ops/radius/<v>/op_kernel/radius.cpp` 的 md5 是否真的相同；②该 sid 是否写在该包自己的 `NOTES.md` 里。
"""

marker = '\n## 5'
i = t.index(marker)
t = t[:i] + SEC + t[i:]
with io.open(F, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(F, 'rb').read()
assert b.count(b'\r\n') == 0
s = b.decode('utf-8')
assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md', len(b), 'B', s.count('\n'), 'lines')
