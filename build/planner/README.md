# 04 Radius —— 实验设计工具（`tools/experiment_plan.py` + `tools/semlib.py`）

> 生成时间：2026-11-17 22:4x（本机 Python 3.14.5 / numpy 2.5.3）
> 本目录所有 `_*.txt` 都是工具的真实输出（UTF-8 + LF），可以逐行对账。

---

## 0. 一句话

前 42 炮的问题**不是"实现对不上假设"**，而是**"假设本身错了、而且没有任何一道门能告诉你下一炮该打哪一格"**。
本工具把"判题 golden 的语义"显式枚举成 9 维 17280 个格子，用**已有的 42 条读数**把格子分成
`已被否 / 还活着`，再按"下一炮能把存活集合劈得多碎"给每个单行改动打分。

它不预测 `precision`，也不做任何绝对槽数换算（`semlib.slot_convert()` 会在代码层直接抛异常）。

---

## 1. 四个子命令（全部跑通）

```bash
# ① 枚举：把语义空间摊开，每格一句人话
python tools/experiment_plan.py enum                       # 全空间 17280 格（只打印统计）
python tools/experiment_plan.py enum --cell plausible      # 事实钉死后的活空间 1440 格
python tools/experiment_plan.py enum --cell reg12          # 12 个"窗×剔除"格（v115 族）
python tools/experiment_plan.py enum --cell c04176         # 按 id 取一格

# ② 否证：读数 × 候选 ⇒ 区间 + 判定（谁杀了它）
python tools/experiment_plan.py refute --cells plausible --gate-audit --replay
python tools/experiment_plan.py refute --cells reg12            # 12 格回归

# ③ 打分：下一发打哪个单行改动
python tools/experiment_plan.py plan --cell reg12 --family generic --topk 6
python tools/experiment_plan.py plan --cells plausible --family wide

# ④ 覆盖：本地用例能分开哪些格、分不开哪些格
python tools/experiment_plan.py coverage --cell plausible --top 4     # 约 2 分钟

# ⑤ 自检：34 条断言，FAIL 会使退出码非 0
python tools/experiment_plan.py selftest
```

`--cell/--cells` 接受 `all` / `plausible` / `reg12` / `c04176` / `slug` 五种写法。
公共参数：`--family {generic,wide,adversarial}`（默认 `wide`）、`--shotlog`、`--cells-tsv`、
`--out <文件>`（UTF-8 LF）、`--base <格>`、`--gate {bx,by,ign,none}`、`--no-mc`、`--topk`、`--top`。

---

## 2. 格表语义：9 个正交维

| 维 | 取值 | 含义 | 用例 1 上是否隐形 |
|---|---|---|---|
| `window` | `full` / `suffix` / `closed` / `pystart` / `clamped` | 每个查询扫 `[0,n)` / `[px[b],n)` / `[px[b],px[b+1])` / `[py[b],n)` / `[py[b],px[b+1])` | 否（`ptr[0]=0` ⇒ `full`≡`suffix`≡`pystart`，但 `closed`/`clamped` 会截断：`v173` 0.95854、`v153` 0.93604） |
| `batch` | `ptr_y` / `equal` / `left` / `ptr_x` | 查询 `i` 落哪一批：右查 `ptr_y` −1 / `i*By//M` / 左查 `ptr_y` / 右查 `ptr_x` | 否（`ptr_x` 在 `bx>1` 上必炸） |
| `excl` | `none` / `global` / `batchlocal` | 自剔除基准：不剔 / 全局 `j==i` / 批内 `(j−xf)==(i−py[b])` | **是**（`by==1 && ign==0` ⇒ 全塌） |
| `ign` | `off` / `on` | `off` = 剔除**无条件**生效；`on` = 剔除由 `ignore_same_index` 门控 | **是** |
| `frame` | `global` / `row1local` / `bothlocal` / `yframe` | 输出号：`(i,j)` / `(i, j−xf)` / `(i−yb, j−xf)` / `(i, (j−xf)+yb)` | **是**（`by==1 ⇒ yb=xf=0`） |
| `order` | `scan` / `distk` / `distorder` | 取 K：扫描序前 K（题面字面）/ 按 `d2` 升序 / 按 `d2` 升序再按距离输出 | 是（3.9 命中 ≪ K 时三者同集） |
| `crit` | `le` / `lt` | `d2<=r2` / `d2<r2` | 是（实测无关） |
| `zero` | `r` / `r2` | 零半径门控看 `r>0` / `r2>0` | 是（`to_ref()` 里置 `None` 让参照用固定阈值，避免把阈值缺失误判成语义差） |
| `fill` | `neg1` / `zero` / `none` | 未命中槽 `(-1,-1)` / `0` / 不写 | **否**（`v180` 全空探针 4218/4800 精确钉死 `(-1,-1)`） |

事实钉死（`crit=le, zero=r, fill=neg1`）后，活空间 = `1440` 格；`reg12` 是其中"窗×剔除"的 12 个代表格。
每格有 `id`（`c04176`）、`slug`（`suf-py-bloc-i1-fg-sc-le-zr-n1`）和一句 `desc()`。

---

## 3. 判据：五条规则，强度从硬到软

| 规则 | 内容 | 是否需要知道 `E₂` |
|---|---|---|
| **R1 `self`** | 某炮的格子**就是**这个候选 ⇒ 该炮读数必须 `1.0`（`Pass`）；实测 <1 ⇒ 否 | 否（刻度无关，最硬） |
| **R2 `fill`** | `v180-allempty` 用例 1 读 `4218/4800=0.87875` ⇒ 空槽必为 `(-1,-1)` | 否（用例 1 刻度已知） |
| **R3 `bound`** | 候选窗 ⊂ 我们窗（起点同、其余全同）⇒ 空槽数 ≤ `Z=E/160` ⇒ `p ≥ 1−1/320 = 0.99688` | 否（只用比例 159/160） |
| **R4 `mc`** | 在声明族上算 `[lo,hi]`；实测落在区间外 ⇒ 否 | 否（族内、纯比例） |
| **R5 `grid`** | 用例 1 读数必须落在 `1/4800` 网格上 | 否（守恒检查，只记录不否格） |

两条防自杀设计：

1. **`mc_min = 0.02`**：R4 判"否"必须超出区间 ≥0.02；只差 <0.02 的记录成 `weak`（存疑，不杀）。
   原因：族内模型不可能精确到 0.008 还站得住（早期版本正是用 0.4938~0.5109 vs 0.51875 这种 0.008 的差把
   候选误杀成"全否"，那是模型噪声，不是证据）。
2. **填充率过滤**：若某族形状下**候选 golden 的填充率** < `1−2/160`，该形状本身已被实测比例否掉 ⇒ 不进区间。

> ⚠️ 纪律：`precision` 只有 `1.0` 是有效值；中间值只能**否证**，不能证明方向。
> 而"否证"的可信度 = 区间的宽度 − 0.02。所以本工具从不把 `0.51` 与 `0.52` 的差别当结论。

---

## 4. 回归：`--selftest` 34 条全过

```
== selftest == 独立复算（每条都会打印，FAIL 会让退出码非 0）
  [ok] ① 全空探针命中 = 2×空槽 = 2×2109 = 4218
  [ok] ① 4218/4800 = 0.87875（v180 实测 0.87875）
  [ok] ① F+Z=2400=E1，D1=2E1=4800
  [ok] ② v169 用例 2 = 0.50625 = 162/320（162.0）
  [ok] ③ v115 用例 2 = 0.70000 = 224/320（两次读数 [0.7, 0.5875]）
  [ok] ④ slot_convert() 三次都抛异常（含显式传 E2=320/160 的那两次） ⇒ 用例 2 的绝对换算被代码层禁止
  [ok] ⑤ 全空间 17280 格、无重复 / 活空间 1440 格、12 格是子集 / id+slug 全唯一
  [ok] ⑥ run() 与 radius_ref.golden() 逐位一致：2880 次比较、0 处不同（360 格 × 8 用例）
  [ok] ⑦ 闭合窗在用例 1 上被否 / 后缀窗安全 / bx>1 门控挡不住闭合窗 / ign 门控能躲过但不许当挡箭牌
  [ok] ⑧ 三族（generic 10 例 / wide 18 例 / adversarial 8 例）12 格 ⇒ 自指否 7、存活 5，名单一致
  [ok] ⑨ shotlog 42 炮，sid/用例1/用例2 三要素齐全，41 行归属、19 行含未证维度且都写了 basis
  [ok] ⑩ 31 条用例 2 读数 < 0.5（列入「矛盾清单」）
  [ok] ⑪ plan 能给出打分项（14 个单维改动，被否 5 个）；推荐项自身过用例 1 门禁
  [ok] ⑫ 本地可分性：fill=zero 与 fill=none 永远同类；局部剔除+全局号 与 全局剔除+局部号 可分辨

通过 34 条，失败 0 条
```

**必须过的四条硬断言**（用户指定）：`4218/4800=0.87875`、`162/320=0.50625`（v169）、`224/320=0.70`（v115）、
以及"故意传具体 `E2` 必须抛异常"（用例 2 禁止绝对换算）——全部在 ①~④ 行，且是**独立复算**，不读任何缓存。

---

## 5. 42 炮重放（`refute --replay`）

只用两条**不需要建模**的规则：① 用例 1 门禁（构造性必然 WA 的格）② 与已打过的格逐位等价（白打）。

```
小结：放行 10 发，拦下 7 发（其中同格重复 6 发），无归属 5 发（+ 仪器 20 发不计入拦截）
```

| 判定 | 炮 | 工具给的理由 |
|---|---|---|
| **拦下（同格重复，6 发）** | `v168-lastxwin`、`v171-gattr`、`v170-hostwin`×2、`v115`(重交)、`v191-localj` | 与 `v115-suffixlocal` / `v114-suffixskip` / `v183-fullwinlocal` 是同一格 ⇒ 白打 |
| **拦下（用例 1 必炸，1 发）** | `v173-closedattrg` | 闭合窗在用例 1 的 `bx>1` 上于 `px[1]` 截断（实测 0.95854） |
| **无归属（5 发）** | `v111`、`v125`、`v148`、`v134`、`v182` | 归属表里有未证维度（`window`/`frame`）⇒ 读数不可归因，先做成单变量 |
| **仪器（20 发）** | `v118/v128/v117b/v133/v135/v142/v150/v153/v163~v167/v175/v177/v180/v184/v186/v187/v190` | 不承载语义假设，只出刻度，不计入拦截 |
| **放行（10 发）** | `v114`、`v116`、`v120`、`v115-suffixlocal`、`v151`、`v169`、`v183`、`v185`、`v188`、`v189` | 单变量、用例 1 构造性安全 |

### 5.1 `queue-audit`：队列里的包，工具预检

```
包                语义格                              工具判定
v202-faithful    clo-py-glob-i1-fg-sc-le-zr-n1      拦下：用例 1 就会 WA（闭窗在 bx>1 截断）
v207-* / v208-* / v209-*   同上                    拦下：建在 v202 上，继承闭窗 ⇒ 门控在 bx>=2 上必然打开
v210-*           同 v202 / v173                    拦下：**同一个格**（闭窗+全局号+全局剔除），打三次只会得到同一类读数
v192-equalbatch  suf-eq-glob-i1-fg-sc-le-zr-n1     用例 1 安全；但 by==1 ⇒ i*1//M==0 ≡ ptr_y ⇒ **该分支在用例 1 上从未执行**
v198-localj      suf-py-bloc-i1-f1-sc-le-zr-n1     用例 1 安全；后缀窗+局部号这一格此前**从未干净地打过**
v195-nearestk    suf-py-bloc-i1-fg-dk-le-zr-n1     用例 1 安全（3.9 命中 ≪ K ⇒ 与扫描序同集）
v211-b0probe     （仪器）                           只出刻度：p=(4218+2S)/4800，1.0 ⇒ by==1，0.87875 ⇒ by>=2
```

三条硬事实（用户指定必须复现）：
1. **`v207/v208/v209` 的门控在 `bx>=2` 上必然打开**（用例 1 实测 `bx>1`）⇒ 它们和 `v173` 一样在用例 1 就掉 199 槽，**一发都到不了用例 2**。
2. **`v210` / `v202` / `v173` 是同一个格**（闭窗 + 全局号 + 全局剔除）⇒ 打三次得到的是同一类读数。
3. **`v192` 的均分落批分支在用例 1 上从未执行**（`by==1 ⇒ i*By//M ≡ 0 ≡ ptr_y`）⇒ 用例 1 全 Pass 对"落批"这一维**零信息**。

---

## 6. 12 格：从"全否"到 **7 否 5 未打**（本工具对既有结论的修正）

`refute --cells reg12`（三族一致，名单不随族变）：

| 判定 | 格 | 谁杀的 |
|---|---|---|
| 否 | `full-py-none-i0-fg`（全量窗+不剔除+全局号） | `v185-naivefull` 0.5125 ≠ 1.0 [self] |
| 否 | `full-py-glob-i1-fg`（全量窗+全局剔除） | `v169-fullscan` 0.50625 ≠ 1.0 [self] |
| 否 | `full-py-bloc-i1-f1`（全量窗+批内剔除+局部号） | `v183` 0.55625 / `v191` 0.45 [self] |
| 否 | `suf-py-none-i0-fg`（后缀+不剔除） | `v189-suffixnoign` 0.6125 [self] |
| 否 | `suf-py-none-i0-f1`（后缀+不剔除+局部号） | `v116-suffixlocalj` 0.43125 [self] |
| 否 | `suf-py-glob-i1-fg`（后缀+全局剔除+全局号） | `v114` 0.51875 / `v171` 0.6375 [self] |
| 否 | `suf-py-bloc-i1-fg`（**v115 自己**） | `v115` 0.70 / `v168` 0.64375 [self] |
| **活** | `full-py-none-i0-f1`、`full-py-glob-i1-f1`、`full-py-bloc-i1-fg`、`suf-py-glob-i1-f1`、`suf-py-bloc-i1-f1` | **没人打过** |

⇒ 仓库旧结论写的是"**12 格全否**"。工具复现出的是"**7 否 5 未打**"：
那 5 格从来没有被单变量打过（`v191` 是 `v169` 底座 + `row0` 未改的脏包）。
"全否"把"没打过"算成了"否掉"——**这就是 42 炮里最贵的一笔记账错误**。
其中 4 格是 **row1 局部号**，正好是"用例 1 全 Pass 对它零信息"的那一维。

---

## 7. 下一发（`plan` 的输出，不是拍脑袋）

### 7.1 存活集合 = 5 格（12 格里的活口）——信息增益榜单

```
#   变体格子                              熵bit  类数  行数  改动
1   full-py-bloc-i1-fg-sc-le-zr-n1        1.922   4    2    全量窗 [0,n)
2   suf-py-bloc-i1-f1-sc-le-zr-n1         1.371   3    5    row1 改成批内局部号 j−px[b]      ← v198
3   suf-py-bloc-i1-fb-sc-le-zr-n1         1.371   3    5    row0/row1 都改局部号             ← v199
4   suf-py-bloc-i1-fy-sc-le-zr-n1         0.722   2    5    row1 改成 (j−px[b])+py[b]        ← 无人打过
5   suf-py-none-i1-fg-sc-le-zr-n1        -0.000   1    1    关掉剔除（劈不开 ⇒ 零信息）
6   suf-py-bloc-i0-fg-sc-le-zr-n1        -0.000   1    1    剔除去门控（同上）
```

**结论（工具口径）：下一发 = `full-py-bloc-i1-fg`（全量窗 + 批内剔除 + 全局号，相对 v115 只改 2 行），
预期把 5 格劈成 4 类，若读 ≈1.0 则直接收工；若读 ≈0.51 类则留 {后缀窗 × 局部号 那三格}。**
⚠️ 但它的**信息增益高 ≠ 它最可能到 1.0**：全量窗这一族的历史读数都在 0.506~0.556 ⇒ 它的主要价值是**排除**。
若目标是"一炮到 1.0"，就该打第 2/4 名（`row1` 坐标系），而那需要先知道 `by`。

### 7.2 存活集合 = 1440 格（全活空间）

```
--family generic   #1 row1=(j−px[b])+py[b] 1.054bit / #2 落批改 ptr_y 左查 1.037 / #3 关掉剔除 1.027
--family wide      #全部塌成 1 类（熵 0）⇒ 在这个族下**任何单行改动都劈不开存活集合**
```

**`wide` 族全塌是一个真结论，不是程序 bug**：族里 `f₀`（批 0 占的查询比例）与 `s_b/K` 都未知 ⇒
每个候选的预测区间互相重叠 ⇒ **在不知道 `by`、`K`、`f₀` 之前，任何语义改动都读不出可判定的差别**。
⇒ **第 1 发必须是尺子**（`v211-b0probe` 量 `by`），这与仓库队列 #1 一致，而且这里是从"劈不开"推出来的。

### 7.3 一票否决（`plan` 拒绝推荐的改动，及理由）

| 改动 | 为什么不能发 |
|---|---|
| 闭合窗 / 钳到末批 | 用例 1 的 `bx>1` ⇒ 在 `px[1]` 截断（`v173` 0.95854 / `v153` 0.93604） |
| 落批改 `ptr_x` | `bx>1` 时把 `i>=px[1]` 的查询挪到别的批（`v111` 只能靠 `ign` 门控躲过用例 1） |
| 补 0 / 不补 | `v180` 4218/4800 精确证明空槽是 `(-1,-1)` |
| `crit=lt` / `zero=r2` / 落批均分 | **在本地整族上输出逐位不变** ⇒ 这一炮读不出信息（隐形维度） |
| 与已打过格子逐位等价 | 白打（`v168`/`v170`/`v171`/`v191` 就是这么废掉的） |

---

## 8. `coverage`：本地门禁抓不到的维度

`coverage --cell plausible`：1440 格 ⇒ **478 个本地等价类**（平均 3.0 格/类）。

| 维 | 本地可分辨 | 读法 |
|---|---|---|
| `order` | 2880/2880 = **100%** | 本地一定抓得到 |
| `window` | 90.0% | 抓得到 |
| `fill` | 85.0% | 抓得到 |
| `batch` | 83.3% | 抓得到 |
| `excl` | 81.1% | 抓得到 |
| `frame` | 70.0% | **有一部分抓不到** |
| `ign` | 66.7% | **有 1/3 抓不到** |
| `crit` / `zero` | **0%** | 本地完全隐形 ⇒ 只能靠真机读数（而真机也读不出） |

最大的等价类是 24 格一组（`ptr_x` 落批 + `ign=off`）：类内只在 `window/excl/frame` 上不同 ⇒
**本地读数根本没法给它们排序**。这份表就是"哪些维度只能靠真机打"的答案。

---

## 9. 矛盾清单（工具撞出来的、必须由实验裁决的四条）

1. **31 条用例 2 读数 < 0.5，而 `p>=0.5` 在"row0=i + 两边填充数相当"下是恒等式。**
   `v111` 0.3875、`v120` 0.38125、`v151` 0.16875、`v187` 0.15、`v177` 0.000625 …
   ⇒ 这些读数说明"`row0=i` 满填"至少有一个前提不成立（要么 golden 的 `row0` 也是局部号，要么我们的填充数远小于 golden 的）。
   ⚠️ AGENTS §0.0① 写的是"`row0=i` 已是满分"，**与本条冲突**，冲突的裁决只能靠一发干净的单变量炮。
2. **12 格"全否"其实是"7 否 5 未打"**（§6）。而"5 格未打"里有 4 格正是 `row1` 局部号。
3. **`by` 至今没钉死**：`v151`（`by>1` 门控）用例 1 Pass ⇒ 推 `by<=1`；`v188`（`x=py[0]`）用例 1 WA 0.95771 ⇒ 推 `py[0]>0`；
   `v173`（无条件闭窗）WA 0.95854。三条在 `ptr[0]=0` 下互不兼容 ⇒ **在 `by` 定下来之前，任何 `by>1` 门控都不许用来保用例 1**。
4. **`v202` 派生的整条链在用例 1 就死**（`queue-audit` 第 1~5 行）：闭窗语义 = `v173` 同构，而 `bx>1` 使门控必然全开。

---

## 10. 复现命令 + 文件卫生

```bash
python tools/experiment_plan.py selftest                    # 34 ok / 0 fail
python tools/experiment_plan.py enum   --cell reg12         --out build/planner/_enum12.txt
python tools/experiment_plan.py refute --cells plausible --gate-audit --replay --out build/planner/_refute.txt
python tools/experiment_plan.py plan   --cell reg12 --family generic --out build/planner/_plan5.txt
python tools/experiment_plan.py plan   --cells plausible --family wide --out build/planner/_plan.txt
python tools/experiment_plan.py coverage --cell plausible --top 4 --out build/planner/_cov.txt
```

* 所有落盘文件都是 **UTF-8 + LF**：`semlib`/`experiment_plan` 里一律 `open(..., newline='\n')`。
  校验：`python -c "b=open(p,'rb').read(); print(b.count(b'\r\n'))"` 必须是 `0`。
* 归属表 `build/semantics_cells.tsv`（41 行）：`variant window batch excl ign frame order crit zero fill gate probe basis`，
  未证维度留空 + `probe=1` + `basis` 写出处；**未证的就是未证，不猜**。

---

## 11. 已知局限（别把工具的输出当 oracle）

1. **工具不知道 `E₂`**，所以它永远只谈比例与区间，不谈槽数。
2. **族（family）是建模，不是事实**：`generic` 假设均衡批 + `K≪s_b`；`wide` 铺开 `f₀` 与 `s_b<K`。
   两个族给出**不同**的排名 ⇒ 排名只在同一族内可比，跨族不可比。
3. **`mc` 层已经被 `mc_min=0.02` 收紧到几乎不杀格**（1440 格里只否掉 18 格，其中 14 格是 `self`）。
   ⇒ 当前"能杀"的其实只有 `self`/`bound` 两条硬规则。这不是缺陷，是**读数太少的诚实反映**：
   42 炮只打到了 12 格里 7 个有干净读数的格。
4. **`coverage --cell plausible` 需要约 2 分钟**（26k 次逐位比较），可接受但别在循环里调。
5. 本地用例的 `a.r` 不填（`casediff`/`hostsim` 口径），所以 `crit`/`zero` 两维在本地 100% 隐形。
