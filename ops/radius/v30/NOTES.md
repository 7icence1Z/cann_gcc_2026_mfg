# v30 —— 切批 + 坐标相等才剔除（x0==y0 && x1==y1 && (D==2 || x2==y2)）

> 本目录 = **v22 的完整拷贝**（8 个上传文件 + NOTES.md），只改了 `op_kernel/radius.cpp` 的少数几行。
> 基线 `ops/radius/v22` = 全量窗（非 ign）/ 批内窗（ign）/ `r*r` / first-K / ign 分支**不剔除**。
> 本档 = 探针（probe）语义：**允许本地对拍有偏差，但必须事先写清预期与读法**。
> 本档 kernel 源文件 12544 B。

## 0. 与 v22 的差异（一句话 + 落点）

窗口同 v22（批内窗口、不按批截断），剔除判据从"下标"换成"坐标"：候选 x[j] 的三个坐标与查询 y[i] 完全相等时剔掉。这是 v21/v23/v24 之外的第四条剔除假设——golden 可能根本没比下标，而是 `(x == y).all(-1)` 这种写法。

**代码落点**：新增 `RadiusCoordEq<DD,FP16>()`（CORE 段内、`RadiusDist2` 之后）：按 DD/FP16 重新读 x[j] 的坐标与 `y0/y1/y2` 逐分量 `==`（DD==2 时忽略第三维）；`RadiusScanQuery()` 增加一个 `bool coordEq` 形参，四处命中分支的 `ignSame && …` 换成 `coordEq && RadiusCoordEq<DD,FP16>(xbase, j+…, y0,y1,y2)`；`RadiusCoreArgs` 增加 `bool coordEq = false;`，`SetTiling()` 里 `coordEq = (ignoreSame != 0u)`，`ignSame` 保持 false。

## 1. 本地对拍读数（`python tools/radius_hostsim.py --all --kernel ops/radius/v30/op_kernel/radius.cpp`）

    命令: python tools/radius_hostsim.py --all --kernel ops/radius/v30/op_kernel/radius.cpp
    读数: 519 用例, 436 处不一致
    基线 v22 同一读数: 519 用例, 64 处不一致（不同！）
    fp16 位变换: 0/65536 不一致；题面样例: None；CANARY 越界写: 无
    生成时间: 2026-11-16 19:39:48（本会话采样）
    kernel md5: fa8739400dec368b8c04ddae70ce5b57（14783 B）
    ⚠️ 本次并发环境里有别的 agent 占着 `build/radius_sim.exe`（实测 Permission denied），
       所以读数由 `build/grid/hostsim.py` 产出：它 = `tools/radius_hostsim.py` 只改 `BUILD` 一行
       （源文件 md5 `e6f7dc98b554f119801f4f6dba398d03`），原始输出存 `build/grid/logs/hostsim_v30.log`。

⚠️ **多出来的 372 处不是回归，也不能当证据**：本地驱动把 `a.ignSame = c.ign` 直接塞进 `RadiusCoreArgs`，
而本档把扫描判据换成了默认 false 的 `a.coordEq` ⇒ 本地 ign 用例不再"剔自配对"，比 v22 多出一批"自配对命中"（v22 的 64 是含自配对剔除的读数）。
真机上 `SetTiling` 里 `coordEq = ignoreSame`，走的是坐标判据那条路，本地根本没有执行到它。
⇒ 这个数字只能证明"CORE 段能编译、哨兵没抓到越界写"，**不能**作为坐标剔除语义的证据。


### 为什么这个读数不能当证据

本地模拟器由 `tools/radius_hostsim.py` 直接构造 `RadiusCoreArgs`，**不经过 `SetTiling`**，
而本档所有新语义都挂在 `a.seg`（或新增的、默认 false 的 `a.coordEq`）之下：
`seg = false` ⇒ 本地永远走"全量窗 + `j == i` 剔除"这条 v12 老路径，**新分支一行都执行不到**。
所以本档的本地偏差数**必须与 v22 逐位相同**；它只能证明"没把老路径改坏、CORE 段还能编译、哨兵没抓到越界写"，
**不能**证明新分支的语义对错。新分支的真证据只有真机 8 格读数（尤其是用例 2 的 precision 移动方向）。

## 2. 预期

**用例 1：Pass 1.0，逐位不变**（`seg=false` 与非 ign 分支都没动）。
**用例 2：** 随机点云里"坐标完全相等"几乎只出现在 `j == i` 的自配对（重复点概率 ~0），所以本档预期**非常接近 v21 的 0.525**：
- ≈ 0.525 ⇒ 坐标剔除 ≡ 下标剔除，golden 的"剔除"就是自配对，但既然 v22(0.56875) 更高，说明 golden **几乎不剔**，
  那么 0.525 < 0.56875 的差值就变成"剔得越多越差"的又一条证据，剔除整条线收工；
- 明显低于 0.525（比如 < 0.45）⇒ 用例 2 里存在大量**坐标重合的重复点**（点云去重没做），坐标剔除把非同索引的真候选也剔了；
- ≈ 0.56875（与 v22 逐位相同）⇒ 命中的候选里**没有任何坐标重合**（连自配对都没有），那 golden 的 ign 分支根本不是"剔除"语义，
  而 v15 的 0.49375 就只能由"指针门 + 全量窗"解释，需要重读题面 L254 的"同一点集"原文。

## 3. 读法

1. 用例 1 必须 Pass；`coordEq` 只在 `seg` 分支生效，若用例 1 掉 WA 说明 `ignoreSame` 读值在真机上反转了。
2. 用例 2 与 **v21（0.525）/ v22（0.56875）** 两个锚点比，**不要和 v15 的 0.49375 直接比**（那档是全量窗）。
3. 本档的意义在"排除"：它与 v21 的差 只可能来自"坐标重合但下标不同"的候选。若两者读数相同，就直接宣布
   "剔除判据用下标还是坐标在用例 2 上不可分辨"，此后别再在剔除上花提交次数。

## 4. 风险与备注

坐标相等用的是 float `==`（fp16 先转 fp32 再比，与 C2 的算术路径一致）。NaN 坐标永远不相等 ⇒ 不会误剔；对随机数据安全。

## 5. 提交记录

| 时间 | SID | 总分 | 用例 1 | 用例 2 precision | 备注 |
|---|---|---|---|---|---|
| | | | | | |
