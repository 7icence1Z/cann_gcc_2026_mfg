# v26 —— 切批，但批号 b 用 ptr_x 判定（b = max{b : ptr_x[b] <= i}）

> 本目录 = **v22 的完整拷贝**（8 个上传文件 + NOTES.md），只改了 `op_kernel/radius.cpp` 的少数几行。
> 基线 `ops/radius/v22` = 全量窗（非 ign）/ 批内窗（ign）/ `r*r` / first-K / ign 分支**不剔除**。
> 本档 = 探针（probe）语义：**允许本地对拍有偏差，但必须事先写清预期与读法**。
> 本档 kernel 源文件 12054 B。

## 0. 与 v22 的差异（一句话 + 落点）

窗口仍取 `[ptr_x[b], ptr_x[b+1])`、仍不剔除（与 v22 同构）；唯一改动是 **b 的来源从 ptr_y 换成 ptr_x**。直觉：golden 若用 `np.searchsorted(ptr_x, i)` 偷懒把查询全局序号 i 当 x 的全局序号用，批归属在"两套点集长度不等/批划分不同"的用例上会整体错位一档。

**代码落点**：`RadiusRunRange()` 里新增 `bp`：起始二分改成在 `px[0..bx-1]` 上求 `max{b : px[b] <= q0}`，循环内 `while (bp+1 < bx && px[bp+1] <= i) ++bp`；窗口用 `px[bp]`、`px[bp+1]`；`yb = (bp < by) ? py[bp] : 0`（`bp >= by` 也安全）。ptr_y 只保留给非 ign 分支（那里 yb 恒 0）。

## 1. 本地对拍读数（`python tools/radius_hostsim.py --all --kernel ops/radius/v26/op_kernel/radius.cpp`）

    命令: python tools/radius_hostsim.py --all --kernel ops/radius/v26/op_kernel/radius.cpp
    读数: 519 用例, 64 处不一致
    基线 v22 同一读数: 519 用例, 64 处不一致（逐位相同）
    fp16 位变换: 0/65536 不一致；题面样例: PASS；CANARY 越界写: 无
    生成时间: 2026-11-16 19:39:48（本会话采样）
    kernel md5: 2fd4f78101f81a305548e5e2b731102a（14195 B）
    ⚠️ 本次并发环境里有别的 agent 占着 `build/radius_sim.exe`（实测 Permission denied），
       所以读数由 `build/grid/hostsim.py` 产出：它 = `tools/radius_hostsim.py` 只改 `BUILD` 一行
       （源文件 md5 `e6f7dc98b554f119801f4f6dba398d03`），原始输出存 `build/grid/logs/hostsim_v26.log`。

⚠️ **这些偏差不是本变体引入的**：与 v22 基线逐位相同，全部来自"参考实现用批内窗口、非 ign 分支用全量窗"这一既有差异
（`LEDGER.md` 第三轮 §1），不是回归。


### 为什么这个读数不能当证据

本地模拟器由 `tools/radius_hostsim.py` 直接构造 `RadiusCoreArgs`，**不经过 `SetTiling`**，
而本档所有新语义都挂在 `a.seg`（或新增的、默认 false 的 `a.coordEq`）之下：
`seg = false` ⇒ 本地永远走"全量窗 + `j == i` 剔除"这条 v12 老路径，**新分支一行都执行不到**。
所以本档的本地偏差数**必须与 v22 逐位相同**；它只能证明"没把老路径改坏、CORE 段还能编译、哨兵没抓到越界写"，
**不能**证明新分支的语义对错。新分支的真证据只有真机 8 格读数（尤其是用例 2 的 precision 移动方向）。

## 2. 预期

**用例 1：Pass 1.0，逐位不变**（ign=false 走全量窗，与 b 的来源无关）。
**用例 2：三种可分辨的落点**
- **> 0.56875**（哪怕只 +0.01）⇒ golden 的批号**就是查 x 的**，"i 当 x 全局序号"这条偷懒成立了，方向对，下一档应顺着它去查 `yb` 与槽位布局。
- **= 0.56875（逐位相同）** ⇒ 用例 2 的 `ptr_x` 与 `ptr_y` 恰好相等（同一点集、同批划分），这一档**不可观测**，
  后面所有"ptr_x vs ptr_y"的变体都不必再试；这本身是一条硬信息（省下至少 2 次提交）。
- **< 0.56875**（比如掉到 0.49–0.52）⇒ golden 用的是 ptr_y，v22 的 b 是对的；把批号来源固定回 ptr_y，转去打 first-K/槽位布局。

## 3. 读法

1. 用例 1 Pass 是硬门（这批变体共用非 ign 路径，掉了就是 `seg` 判据/属性位读错，不是本档的问题）。
2. 用例 2 只看相对 0.56875 的方向与**是否逐位相等**。逐位相等的信息量比"高一点"还大：它说明 `ptr_x == ptr_y`（逐元素），
   于是 v27/v28 这类"只动窗口端点"的档位就变成唯一可动的自由度。
3. 如果读数上升但没到 1.0，用它和 v22 的差值估"错位一档"影响的槽位规模：差值 / 0.56875 就能反推有多少查询的批号被改正了。

## 4. 风险与备注

`bp` 用 `px`，而 `px[0]` 必须为 0 才能保证二分从 0 起（题面契约如此）。`bx != by` 时 `yb` 可能越界，已用 `bp < by` 钳位；`yb` 在本档不参与判据（不剔除），故只看窗口。

## 5. 提交记录

| 时间 | SID | 总分 | 用例 1 | 用例 2 precision | 备注 |
|---|---|---|---|---|---|
| | | | | | |
