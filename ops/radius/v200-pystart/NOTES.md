# v200-pystart —— 扫描起点 `px[b]` → `py[b]`（底座 **v115**，row1 仍是**全局号**）

> **本包 = `v115` + 2 行**：seg 分支里的扫描起点从 `a.px[b]` 换成 `a.py[b]`，并加一行钳位 `if (xb > a.n) { xb = a.n; }`。
> 它填的是「输出号坐标系 × 扫描起点」2×2 里**（全局号 + `py` 起点）**那一格——`v198` 是（局部号 + `px` 起点），
> 「全局号 + `py` 起点」以前一直是空格。**底座不是 `v198`**（那是 lead 18:30 发现的规格错误，已按指令重做）。

---

## 1. 唯一改动（逐行）

| 行（`v115` `op_kernel/radius.cpp`） | v115 | v200 |
|---|---|---|
| L222 | `xb = a.px[b];` | `xb = a.py[b];        // [v200] 起点 = 查询批起点 py[b]` |
| L223 | `xe = a.n;` | 不变 |
| （新增） | — | `if (xb > a.n) { xb = a.n; }`（插在 L222 之后、`xe = a.n;` 之前） |

- 位置：`RadiusRunRange` 的 seg 分支 `if (b < a.bx) { … }` 内，就是 `v115` 算后缀窗起点那一处；
  `RadiusScanQuery` 的签名 / 调用 / 循环体 / 尾填充 `(-1, -1)` / `op_host` / tiling **全未动**。
- **row1 保持全局号**：`RadiusScanQuery` 里那 5 处写入（4 处展开 + 尾段）仍然是
  `o1[slot + cnt] = j…`（直接用全局 `j`，**没有** `- xb`）。`v198` 的局部号改动**没有带进来**。
  `row0` 仍然是全局 `i`。
- `git diff --no-index --numstat`（`v115` → `v200`）：**`2 1`**（+2 −1），diff 体只有上表那三行；
  相对 `v115` 变化 2 个文件：`op_kernel/radius.cpp` + `NOTES.md`（后者是本文件）。
- 字节/md5：`v115` 14117 B `3d62a5844b0e1975d031aa4f318650dd` → `v200` 14209 B `eb30334fbaffdb10965d78f0473a0a12`；
  **LF、`\r\n` = 0**（`build\shapemeter\build_v200_v115.py` 用 `newline='\n'` 生成；AGENTS.md §7.1b 那个坑）。

## 2. 钳位那行为什么存在（原段落保留）

`py` 有 `by+1` 个元素，`b < by`（循环上界）⇒ 读取越界不会发生；但 `py[b]` 可以 **> `n`**（`m > n` 时）。
`xb` 被钳到 `n` 后 `xb == xe == n` ⇒ 扫描循环不进 ⇒ 该查询整段保持 `(-1, -1)`，是**安全退化**，不是错值。
**本地 17 条 `B>1` 用例里这条钳位一次都没触发**（`py[b] ≤ n` 恒成立）⇒ 它的正确性靠构造、不靠实测；
`tools/radius_ref.py` 的新格 `suffix-attrlocal-global-pystart` 里用 `min(py[b], n)` 复刻了它，
`check_pystart_cell` 专门造了一个 `py[b] > n` 的用例来盯这一支（`(4, 5)` 那两槽必须是 `(-1,-1)`）。

## 3. ⚠️ 必须写明：剔除基准随 `xb` 变成全局 `j == i`（**同一个变量的连锁变化**，不是另加一行）

`xb` 在 `RadiusScanQuery` 里被**两处**使用：①扫描起点（要改的那一件）；②自剔除判据 `((j + N) - xb) == (i - yb)`。

⇒ 把 `xb` 从 `a.px[b]` 换成 `a.py[b]` 后，判据变成 `(j - py[b]) == (i - py[b])` ⟺ **`j == i`（全局剔除）**，
即**顺带**把剔除基准从「批内号」换成了「全局号」。这不是另加的一行，是**同一个变量的连锁变化**，但确实变了两个语义：

| 变量 | v115 | v200 |
|---|---|---|
| 扫描起点 | `px[b]` | `py[b]`（钳到 `n`） |
| 剔除基准 | 批内 `(j−px[b]) == (i−py[b])` | 全局 `j == i` |

可接受性依据（**是 lead 台账 `AGENTS.md` §0.1 的记录，不是我这一炮的实测**）：用例 2 上 `ign` 几乎不可见
（`v169` vs `v185` 只差 0.006）。⇒ 若本炮读出 1.0，**不能**据此断言"起点 = `py[b]`"**且**"剔除 = 全局"两件事同时成立；
只能断言"这两件里至少有一件是我们缺的"。要分开归因，须再补一发只改剔除的对照炮。
（这也是 `v199` 之后不许再"顺手多改一处"的原因，见 AGENTS.md 教训 10。）

## 4. 为什么需要这一枪（2×2 空格）

|  | 起点 `px[b]` | 起点 `py[b]` |
|---|---|---|
| **row1 全局号** | `v115`（同夜两次：0.70 / 0.5875） | **`v200`（本包，从未打过）** |
| **row1 局部号** | `v198`（队列 #1） | 未建（会同时动两个变量，暂不做） |

题面 L253 写"按 `j = x` 批内起始序号升序扫描"（= `px[b]`），但**生成式实现最典型的错就是拿错那份 `ptr`**：
查询批用 `ptr_y` 定位，扫描却拿 `ptr_y[b]`。这一格以前没人干净地打过（旧读数里"起点 `py[b]`"那几发都带着别的变量）。

## 5. 为什么 `by==1` 逐位不变（构造 + 实测）

- **构造**：`by==1 ⇒ b 恒为 0`。`seg` 关（本地的 `bx==1`）⇒ 整段不执行，`xb = yb = 0`；
  真机上若 `by==1 但 bx>1`（`seg` 开）⇒ `xb = py[0] = 0`（CSR 首元素恒 0），钳位 `0 > n` 不成立 ⇒ 减 0。
  ⇒ **不需要 `by>1` 门控**，用例 1（`by==1`）按构造零风险。
- **实测**：见 §8，`B==1` 的 501 条全等。

## 6. 预期（字面，写死）

| 平台读数（用例 2 的 `precision`） | 结论 |
|---|---|
| **`1.00000`** | **起点是 `py[b]`**（且/或剔除是全局）⇒ 用例 2 解开、用例 3–8 首次执行 |
| **`0.5–0.7`（与同夜 `v115` 同档）** | 起点 `py[b]` 也不是病根 ⇒ ② 被否，只剩 ③ 落批映射（`v192`） |
| 明显低于同档（≤ 0.4） | 起点 `py[b]` 比 `px[b]` 更差 ⇒ 同样是有效否证（方向性） |
| 其它中间值 | **不许解释**；中间值只能否证，且只能与**同一夜重交的 `v115` 对照炮**比方向 |

## 7. 读法（纪律）

1. **只有 `1.00000` 算成功。** 用例 2 每次提交都重新随机（同族散布 0.34–0.70），单发中间值不构成"方向对"的证据。
2. 本包**不能**推 `E`/`K`/`M`（那是 `v196b`/`v197` 的活；AGENTS.md §0 禁止绝对槽数换算）。
3. 若本包 `1.0` ⇒ 记住它是**双变量**命中（起点 + 剔除，见 §3）；若 `0.5–0.7` ⇒ `v192` 优先级上升。
4. 与 `v198` 的读数**不可混算**（不同夜的 golden 不同；同夜两炮才能配对比较）。
5. 本包唯一的本地证据是 **S6 PASS**（§10）——它证明"kernel ≡ 这一格语义"，**不证明**"这一格 = golden"。

## 8. 逐位同一性（实测 2026-11-17 18:26:02）

`python build\shapemeter\casediff.py --base ops\radius\v115-suffixlocal --cmp ops\radius\v200-pystart`
（`v115` 14117 B `3d62a5…`、`v200` 14209 B `eb3033…`；全文 `build\shapemeter\_casediff_v200_v115_new.txt`）
518 条用例 × 4 个核数（bn=1/3/7/40）= **2072 次 kernel 运行逐位比对**：

- **`B==1` 的 501 条：0 条不同**（2004 次运行全等）✓ ——与 §5 的构造论证一致。
- `B>1` 的 17 条：**5 条不同**，每条 4 个 bn 计数一致：
  `#482 B=4 差 65 / #494 B=2 差 47 / #486 B=2 差 27 / #488 B=3 差 21 / #500 B=2 差 2`；
  另 **12 条 0 差**。
- ⚠️ **12 条 0 差只作实测记录，不作证据。** 可自证的充分条件是：本改动只能影响「该批 `py[b] < px[b]` **且**新增前缀
  `[py[b], px[b])` 里有点进入 first-K」的查询；12 条里至少有一条不满足。**但"为什么不满足"我没有逐例证实**
  （本地 519 条用例的 `x/y` 在生成的 C++ 驱动里，`casediff` 的 DUMP 只带 `px/py` 和输出行）。
  ⇒ 不要用"12 条没变"去支持任何语义结论。
- 📌 **更正上一版本 NOTES 的一句错话**：上一版写"这 12 条 0 差是因为 `a.seg = c.ign = 0`"——**错了**，
  `#484` 的 `px=[0,0,0,21,23]` ⇒ `bx=4>1` ⇒ `seg=1`，它的 seg 分支是执行的。已删掉该句。

## 9. 门禁（`python tools\pre_submit.py ops\radius\v200-pystart --base ops\radius\v115-suffixlocal --semantics probe --ref none --cell suffix-attrlocal-global-pystart`，2026-11-17 18:26）

逐字（全文 `build\shapemeter\_gate_v200_new.u8.txt`）：

```
== 提交前门禁: ops\radius\v200-pystart (probe 语义, 参考 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23344 B
  OK   [S3] 相对 v115-suffixlocal 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S4] 本地偏差 64/519（probe 语义，允许；⚠️ 不代表题面语义）
  OK   [S5] NOTES.md 已声明预期与读法
  OK   [S6] 判定: cell=suffix-attrlocal-global-pystart -> 逐元素全等 PASS
RESULT: PASS 可以提交
```

不带 `--cell` 的默认 S6（`cell_diff.py --kernel … --strict-on-implemented`）也是 **rc=0**，
最近格就是新格：`suffix-attrlocal-global-pystart = 0`，第二名 263（`build\shapemeter\_s6_v200_default.txt`）。

⚠️ **`--base` 必须写全 `ops\radius\v115-suffixlocal`。** 写成 `v115` 时 `pre_submit.py` 里
`base = ROOT/'v115'` 不存在 ⇒ **S3 被静默跳过**（不报错、不打印），看起来像"没有差异"。
这不是本包的问题，是门禁的一个哑坑，交付里按全路径跑。

## 10. S6 归因：新增语义格 `suffix-attrlocal-global-pystart`（2026-11-17 18:2x）

`tools/radius_ref.py` 原来只有四个正交维度（窗 × 剔除 × row1 坐标系 × 发射序）＋ 4 个特例，
**"扫描起点用哪份 `ptr`"这个维度根本没有**（所有格的起点只能是 `ptr_x[b]` 或 `0`）
⇒ 上一版 `v200`（底座 `v198`）的 S6 必然 FAIL，最接近的是 `suffix-attrlocal-local-scan`（差 51）。
按 lead 18:30 指令，参照 `suffix-equalbatch-globalj`（`v192`）的先例**加了一格**：

- 新键 `start`（`STARTS = ('px', 'py')`，默认 `'px'` ⇒ **既有 49 格的语义逐位不变**）；
  `golden()` 与 `_golden_bruteforce()` 两套实现同步改，`--selftest` **24/24 通过**
  （含 `check_bruteforce_agreement`：4 个用例 × 全部 50 格，numpy 与标量实现逐元素相等）。
- 新格：`window='suffix', excl='attrlocal', jframe='global', order='scan', batch='py', start='py'`
  —— 除了起点，其余全是 `v115` 的开关。**剔除基准随之变成全局**（§3 的代数等价），
  所以这一格在 `ignore_same` 打开时**就是** `j == i`；`check_pystart_cell` 直接断言了
  `attrlocal + start='py'` ≡ `excl='global'` 这两者逐元素相同。
- **无回归证明**（`build\shapemeter\_s6_regress.py`，前值快照 `_cell_before_*.txt` 是 18:18 改工具**之前**取的）：
  `v115` / `v169-fullscan` / `v192-equalbatch` 三个包，**49 个既有格的错元素数逐个未变**，
  最近格名字与距离也未变（`suffix-attrlocal-global-scan = 0` / `= 0` / `suffix-equalbatch-globalj = 0`）。
- 新格本身是有判别力的（不是抄旧格）：`v115` **263**、`v169` 263、`v192` 263、`v198` 263、`v199` 504、**`v200` 0**。

⚠️ 归因的边界：S6 只能证明「kernel ≡ 这一格」，**不能**证明「这一格 = golden」。若本炮读出 0.5–0.7，
说明这一格也不是 golden —— 那时它是一张干净的否证单（且因为剔除同时变全局，见 §3 的双变量提醒）。
