# 04 Radius: v203-equalbatch —— **唯一变量**：查询 → 批号 从 `searchsorted(ptr_y)` 改成均分

底座：`v202-faithful`（9 个文件逐字节拷，**只改** `op_kernel/radius.cpp`）。
本包不是新假设的堆叠，而是把 v202 里剩下的**唯一一个**"题面没说死、但影响用例 2 全部读数"的自由度换一种读法。

## 0. 为什么在 v202 之后还要有这一包

`v202` 把 v115 的三处偏离题面改回字面（闭窗 / 全局剔除 `j == i` / 门控看 `r`）。改完之后，**题面里还剩一处歧义**：

> L254：「同一 batch 内即 `j = i - ptr_x[b]`」

这句话的括号是拿 **`ptr_x[b]`** 写的，而 v115/v202 决定"查询 `i` 属于第几批"用的是 **`ptr_y`** 上的 `searchsorted`。
两种读法在题面上都读得通：

| 读法 | 查询 → 批号 | 依据 |
|---|---|---|
| **A（v202，底座）** | `b = 最后一个满足 py[b] <= i 的 b`（`searchsorted(ptr_y, i, 'right') - 1`，钳到 `By-1`） | L253「按 `j = x` 批内起始序号升序扫描」+ `ptr_y` 是 y 的批划分 ⇒ 查询落在哪个 y 批就用哪个 x 批 |
| **B（本包）** | `b = min(By-1, i * By / M)`，即第 `b` 批负责查询区间 `[b*M/By, (b+1)*M/By)` | L254 括号写的是 `i - ptr_x[b]` ⇒ 说话人脑子里 `i` 是**按查询区间均分**落批的 |

`v192-equalbatch` 打过读法 B，但它的底座是 v115（带着窗 / 剔除 / 门控三处偏离），读数无法归因到落批映射。
本包把读法 B 单独放到**已证明合规的 v202 底座**上 ⇒ 读数第一次可以只归因到"落批映射"这一件事。

## 1. 改动（教训 10：唯一变量是哪一行）

```cpp
// 底座 v202：
//   int64_t b = 0;  + 二分起头（12 行）+ 循环内单调前进 while((b+1)<by && py[b+1]<=i) ++b;
// 本包 v203：整段换成
int64_t b = 0;
if (a.by > 1 && a.m > 0) {
    b = i * a.by / a.m;
    if (b > a.by - 1) { b = a.by - 1; }   // i < m ⇒ 恒成立，留着防越界
    if (b < 0) { b = 0; }
}
```

- `git diff --no-index --numstat` vs v202：**`12 19`**（新增 12 行 = 6 行注释 + 6 行代码；删除 19 行 = 二分起头 14 行 + 单调前进 4 行 + 标题注释 1 行）。
  **删掉的 19 行只做一件事——算 `b`**，没有别处引用它们；删完 `b` 的三种用法（`yb` / `b < a.bx` 判断 / `px[b]`、`px[b+1]`）一字未动。
- **一个字都没动的**：闭窗 `xb = a.px[b]; xe = a.px[b + 1];`、全局剔除 `!(ignSame && (j+N) == i)`（5 处）、门控 `if (r > 0.0f || r2 > 0.0f)`、`(-1,-1)` 补齐、`RadiusCoreArgs`/`RadiusTilingData`/`op_host`。
  `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与 v202 **逐字节相同**（preflight `[3]` 全是 `0/0`）⇒ 没有新的 host/ABI 风险。
- `by == 1` 时 `b` 恒 0（`by==1` 直接跳过整段），与 v202 的"二分给 0、while 前进不了"完全同值 ⇒ 用例 1 **按构造**逐位不变。

## 2. 本地验证（零炮成本）

| 检查 | 命令 / 脚本 | 结果 |
|---|---|---|
| 提交面 + S6 | `python build\shapemeter\preflight.py` | CRLF **0**（上传 4 文件）、上传 **22561 B**（悬崖 399360）、`md5(op_kernel/radius.cpp)=152e64c470e6787932566b82d3bda1f6`、workspace **严格 0**、无 `PRINTF/getenv/printf`、`[3] op_kernel/radius.cpp 30 29`（= v202 的 18/10 再叠本包的 12/19）。S6 **FAIL**，见 §2.1 |
| 语义对拍（本包的主证据） | `python build\shapemeter\verify_v203.py` | **12 条 S6 用例：kernel == ADHOC(闭窗+均分) 逐元素 0 差**；判别用例 `ptr_y=[0,2,8], M=8, By=2` 上 `i=2,3` 两说分岔，kernel 跟**均分**、不跟 `searchsorted`；`by==1` 用例上两说金标逐位相同且 kernel 与两者都逐位相同 |
| 用例 1 构造性安全 | `python build\shapemeter\casediff.py --base ops\radius\v202-faithful --cmp ops\radius\v203-equalbatch` | **`B==1` 逐位不同 0 / 501 条**（× 4 bn = 2004 次运行）；`B>1` **7 / 17 条**不同：`#482` 36 元素、`#484` 34、`#486` 9、`#488` 31、`#492` 6、`#494` 25、`#500` 6（每个用例 4 个 bn 读数完全相同） |

### 2.1 关于 S6 FAIL（要说清楚，不是"坏了"）

`[7] S6: FAIL(最近=closed-attr-global-scan, 距离=3 元素)；次近=closed-attrlocal-global-scan(34)`

- 语义矩阵（`tools/radius_ref.py`）里**没有**「闭窗 + 均分落批」这一格：均分落批只有一个老格
  `suffix-equalbatch-globalj`（v192 用的后缀窗 + 批内剔除），而 v203 是**闭窗 + 全局剔除**。
- 按 lead 的写盘范围（只许 `ops/radius/` 与 `build/shapemeter/`），我**没有**去改 `tools/radius_ref.py` 加格，
  而是在 `build/shapemeter/verify_v203.py` 里现场构造 ad-hoc 格字典（`radius_ref.golden()` 明确支持传 dict）：
  `dict(window='closed', excl='attr', jframe='global', order='scan', beyond='empty', batch='equal')`
  ⇒ 12 条 S6 用例 **0 差**。**这个 0 差才是本包"实现的就是设计语义"的证据。**
- S6 报的"最近格差 3 元素"恰好等于**落批映射**在 12 条用例上的可见差（只在 `case10` bx=5/by=5/k=3 上出现 3 个元素）
  ⇒ 换句话说：**S6 的 12 条用例几乎分辨不出两种落批规则**（合计仅 3 个元素），单看 S6 的 PASS/FAIL 对本包没有判别力。
- ⇒ 按现有严重度表，本包属"矩阵里没有对应格"的情形（同 v199/v200），S6 FAIL **不阻断**，但必须连同上面的归因一起读。

### 2.2 一个必须记住的本地盲点：`seg` 绑在 `ignore_same` 上

`B>1` 的 17 条里只有 **7 条**变了，而且变/不变是**严格交替**的：`#482`变 `#483`不变 `#484`变 `#485`不变 …
原因不是 kernel 有分支，而是 `casediff.py` 的驱动把 `a.seg` 注入成 `a.seg = c.ign;`，而 hostsim 的多批用例
`case_multi(..., ign = rep % 2 == 0, ...)`（`tools/radius_hostsim.py:526`）——即 **`ign=false` 的用例 `seg=0` ⇒ 窗是全量 `[0,n)`
⇒ 批号根本不进结果**，落批映射当然看不见。
⚠️ 平台上 `args_.seg = (td.bx > 1u)`（`SetTiling`），与 `ign` 无关 ⇒ **用例 2（`bx>1`）上落批映射一定是活的**。
这条盲点对 v202 同样成立（`B==1 0/501` 也一样覆盖不到窗与落批），不许当成"本地已经验过"。

## 3. 预期与读法（发炮前登记，不许事后改写）

前提：**只有 v202 不是 1.0 才发本包**（v202 = 1.0 则用例 2 已解开，本包作废）。

| 读数 | 结论 |
|---|---|
| **`1.0`** | golden 的落批是**按查询区间均分**，题面 L254 括号就是字面实现 ⇒ 用例 2 解开，用例 3–8 打开 |
| **`0.5–0.7`（与同夜 v202 对照炮同带）** | 落批映射**不是**用例 2 的缺陷 ⇒ 与 v202 一起把"落批"这一维关掉 |
| **明显低于同夜 v202** | 均分落批是错的方向 ⇒ `ptr_y` 落批被这次对照**第一次正面支持**（v192 的 0.0x 读数带三处偏离，不算） |

⚠️ 仍然是：中间值只能**否证**不能证明；用例 2 每次提交重新随机（同族散布 0.34–0.70），
**只允许与同一夜、同一底座的对照炮比方向**，不许与历史台账的绝对值比。

## 4. 这一包**没有**验证的东西（别当成已查）

1. **真机**：本地只有 hostsim / 入口对拍（纪律 4.6「本地绿 ≠ 真机不炸」）。
2. **`r` 门控在本地是死代码**：`radius_hostsim.py:326` 构造 `RadiusCoreArgs a;` 后只赋值 `m,k,bx,by,n,q0,q1,r2,ignSame,seg,x,y,px,py,o0,o1`，**从不写 `a.r`**
   ⇒ NSDMI `float r = 0.0f` 生效，门控退化成 `r2 > 0`。实测：`r=1e-30` + 全重合点的用例走 io 模式，kernel 输出全 `(-1,-1)`，而 `radius_ref` 给 8 个命中（脚本 `build/shapemeter/_probe_ar_stub.py`）。
   ⇒ 本包第三处修正（继承自 v202）的**唯一**本地证据是 `tools/contract_oracle.py --strict`（它走真 `__global__` 入口 + `SetTiling`，`#35 ex_r_underflow PASS`）。
3. **均分与 `searchsorted` 在"每批大小相同"的 `ptr_y` 上恰好同值** ⇒ 若真实用例 2 的 `ptr_y` 是均匀划分，本包与 v202 **数学上等价**，读数相同不能说明"落批映射无关"。
   含空批时也不分岔（`i*By/M` 仍落在某个批号上），真正分岔要求 `ptr_y` 的批大小不等且查询落在错位区间。
4. `verify_v203.py` 的 ad-hoc 格是我按"闭窗 + 均分 + 全局剔除"直接写的，**它与 kernel 是两个人写的**，但都基于同一份题面读法 ⇒ 若读法本身错了，两边会一起错（这正是要发炮的原因）。

## 5. 提交记录

**2026-11-18 03:32:45 已发（第 8 炮）。**

| 项 | 值 |
|---|---|
| 变体 | `v203-equalbatch` |
| sid | `6afcabdf6bd0f9be3745edcf` |
| 用例 1 | **Pass `57.002 µs`** |
| 用例 2 | **WA `precision = 0.21875`**（`35/160`）`15.460 µs` |
| 用例 3–8 | `Skipped` |

语义 = `closed-equalbatch-globalj`（闭窗 + **查询按 `By` 等分**落批 + 全局剔除 + 全局 `row1`）。
门禁 `S6` 精确命中该格、`cell_diff` 12/12 `mism=0`；同一格的第二份独立实现 `v223-closedequal`
（kernel `53D875B3`，本包 `152E64C4`）也是 `cell_diff` 0 差、且在判题可达输入上与本包输出完全相同
⇒ **本读数可归因到"落批映射"这一维**，不是脏包读数。

**读法（发炮前 §3 已登记）：`1.0` ⇒ 谜底解开；`0.17–0.22` ⇒ 闭窗池本身不是 golden 的池。**
实测 `0.21875` 落在后者 ⇒ 与 `v202-faithful` 的 `0.16875` 一起，把"池 = 同 x 批闭窗"这一支关掉
（推理与漏洞见 `build/overnight/FIRE_1118.md` §4.15b/§4.15c）。


## 6. 证据出处（provenance）

```
casediff  2026-11-17 19:02:00
python    3.14.5
base      ops\radius\v202-faithful  (14809 B, md5 747c4f980c3046aff3a94e1daa0fb836)
cmp       ops\radius\v203-equalbatch  (15099 B, md5 152e64c470e6787932566b82d3bda1f6)
B==1 逐位不同：0 条     B>1 逐位不同：7 / 17 条
```

- `build\shapemeter\build_v203_v204.py`（生成脚本，`newline='\n'` 显式写入，写完数 `\r\n` = 0）
- `build\shapemeter\_build_v203_v204.txt`（numstat / md5 / CRLF 原始输出）
- `build\shapemeter\verify_v203.py` → `_verify_v203.txt`（12 用例 0 差 + 判别用例）
- `build\shapemeter\_casediff_v203_v202.txt`、`build\shapemeter\_preflight_new.txt`
