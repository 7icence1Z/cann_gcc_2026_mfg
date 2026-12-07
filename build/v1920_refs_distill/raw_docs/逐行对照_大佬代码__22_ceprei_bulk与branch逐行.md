# 22 · ceprei Bulk 引擎与 Branch 双分支逐行（swi_glu.cpp 533–884）

> 范围：`Align16`/布局常量(533–554)、`BulkPrefetch`(556–596)、`RunBasicTileBulk` 全文(598–728)、
> W 常驻变体的两个预取器 `BulkPrefetchAWp`/`BulkPrefetchWWp`(730–783)、`RunBranchOverlapK`/`RunBranchOverlap`(785–882)。
> 16 号文档只写了"调度树里 bulk 这一条分支的开与关"（`:1717-1719` 一句话）；本文是 bulk 引擎**本体**的第一份逐行。
> 事件 ID 分段（0/1、2/3、4/5、6/7）、unitFlag 分级（2 中段/3 尾段）、havePrev、fixPending 等纪律见 10/16 号，本文只写新增量。
> 变更日志对照：`tiling_key_swi_glu.h:58-80`（v129/v130/v131/v134）。
> 常量：`kBM=kBN=128`、`kBK=64`、`kCube=16`、`kFrac=256`（:508-514）。

---

## 一、实现方式

### 1.1 两套 L1 布局常量（:533-554）

**A. 双 set 版（v129/v131，`RunBasicTileBulk` 用）**：

```cpp
kBulkPanelElems = 32768U;      // :543  128x256 fp16 = 64KB
kBulkSet0 = 0U;                // :544
kBulkSet1 = 3 * kBulkPanelElems * sizeof(T);   // :545  192KB
```

每个 set 是三张面板：A@+0、W1@+64KB、W2@+128KB（:556-558 注释原话："A @ +0, W1 @ +64KB, W2 @ +128KB; each panel is <=128 rows x <=256 K columns, so panels stay 64KB for k up to 512"）。**整个 set（192KB）作为整体 ping-pong**——这是 v130 的"bulk 面板双缓冲 2x3x64KB = 同样的 384KB 预算"（头注释 :64-66）。

**B. W 常驻版（v-wp，`RunBulkTileWP` 用）**：

```cpp
kBulkW1Wp = 0U;                               // :551  64KB
kBulkW2Wp = kBulkPanelElems * sizeof(T);      // :552  64KB
kBulkAWp0 = 2 * kBulkPanelElems * sizeof(T);  // :553  128KB
kBulkAWp1 = kBulkAWp0 + kBulkPanelElems * sizeof(T);  // :554  192KB
```

W1/W2 固定在 0/64KB **不参与轮换**，只有 A 在 128/192KB 两个槽之间双缓冲。共 256KB。

### 1.2 `BulkPrefetch`（:559-596）：一次调用搬三张面板

- :560-568 tile 号 → mIdx/nIdx → mStart/nStart；出界返回 false；`mTake/nTake = min(singleCoreM/N, 剩余)`。
- :569 `kh = half * 256U`——K 按 256 一半切。
- :570-572 资格闸：`mTake>128 || nTake>128 || k>512 || kh>=k` → false（对应 v129 注释 "Extents > 128 (Nd2Nz layout not proven there) fall back to the slab path"，头注释 :62-63）。
- :573 `kt = min(k-kh, 256)`。
- :576-587 A 面板：`Nd2NzParams{ndNum=1, nValue=mTake, dValue=kt, srcDValue=k, dstNzC0Stride=mAl, dstNzNStride=1}`，`DataCopy` 到 `A1 setBase`。**GM 行距 srcDValue=tiling_.k（真实行宽），NZ 面板行距 dstNzC0Stride=Align16(mTake)（对齐行宽）——两个行距各管一头**。
- :588-590 `pb = pa` 后只改两个字段：`pb.nValue = nTake; pb.dstNzC0Stride = nAl;`——W 面板参数从 A 面板**拷贝修改**，三个 Nd2Nz 里的 7 个参数有 5 个相同。
- :591-594 W1、W2 各一发 `DataCopy` 到 `B1 setBase+64KB / +128KB`。
- 一次调用 = 3 条 MTE2，**只由调用方的一个 `SetFlag<MTE2_MTE1>(set&1)` 护住**（:623）。

### 1.3 `RunBasicTileBulk`（:598-728）全文骨架

```cpp
:599-601  mUse/nUse/kmax 缓存到局部
:602-605  if (((kmax+255)/256)==1U) { RunBulkTileWP(tileId, nextTileId); return; }
          // 单 K 半 ⇒ 直接走 W 常驻引擎（v-wp），bulk 双 set 版只管 k>256
:606-612  mTotalAl/nTotalAl=Align16；m1Total/n1Total=对齐后/16（fractal 数）
          c1/c2 = CO1 的 kC1Off/kC2Off 两块 fp32 累加器
:614      nHalves = ceil(k/256)
:615-616  gsub=0（跨 half 的全局 unit 计数器）；first=true

for h in [0, nHalves):                       // :617
:618      set = bulkSet_
:619-624  if (bulkReadyTile_ != tileId || bulkReadyHalf_ != h)   // 上一个 tile 预取的不是我
              if (!BulkPrefetch(tileId, h, set)) return;         // （出界/超限即退出）
              SetFlag<MTE2_MTE1>(set & 1)
:625      WaitFlag<MTE2_MTE1>(set & 1)       // 无条件等
:626      bulkReadyTile_ = -1                // 消费掉 ready 标记
:627-644  【预取下一半/下一 tile 的决策块】
              nTile/nHalf = (h+1 < nHalves) ? 本 tile 的 h+1 : nextTile 的 0
:639          if (valid && nHalves==1U && BulkPrefetch(nTile, nHalf, set^1))
                  SetFlag<MTE2_MTE1>((set^1)&1); bulkReadyTile_/Half_ = nTile/nHalf
:646-651  三张面板的 LocalTensor（A1/B1 按 setBase 取）
:653-655  kh、halfK=min(k-kh,256)、kUnits=ceil(halfK/kBK)
for u in [0, kUnits): ++gsub               // :656
:657-659      kt、kAlU=Align16(kt)、l0slot = gsub & 1    // ★ 全局计数器取模
:660-662      if (gsub >= 2) WaitFlag<M_MTE1>(6 + l0slot)  // 该 L0 槽上一发 Mmad 已读完
:663-665      a2 = A2[kL0A_0/1]；l0w1/l0w2 = B2[kL0B_10/11、kL0B_20/21]
:666-676      A 装载：m1Total 次 LoadData，每次 repeatTimes=kAlU/16、srcStride=m1Total
              （A1 是 NZ 面板，按 fractal 行走：aPanel[aBase + i*kFrac]）
:677-685      W 装载：lb.repeatTimes = n1Total*(kAlU/16)、srcStride=1，
              l0w1/l0w2 各**一条** LoadData（B 面板 fractal 连续，无需逐行）
:686-691      if (fixPending_) { WaitFlag<FIX_M>(EVENT_ID0); fixPending_=false; }
              // v-ovl2：放在 L0 装载之后、第一个 Mmad 之前
:692-693      SetFlag/WaitFlag<MTE1_M>(4 + l0slot)   // 装载→Mmad 的同槽 fence
:694-701      MmadParams：m=mTotalAl, n=nUse, k=kt,
              cmatrixInitVal=first, cmatrixSource=false,
              unitFlag = (h+1==nHalves && u+1==kUnits) ? 3U : 2U   // c113
:702-703      Mmad(c1, a2, l0w1, mp);  Mmad(c2, a2, l0w2, mp);   // 同 A2 配两份 W
:704-705      if (mp.unitFlag != 3 && (mp.m/16)*(mp.n/16) < 10) PipeBarrier<PIPE_M>()
:706          SetFlag<M_MTE1>(6 + l0slot)     // 释放 L0 槽
:707          first = false
:709  bulkSet_ ^= 1U                       // 每 half 换一次 L1 面板 set
:711-716  尾部：等回最后两个 gsub 槽的 M_MTE1（(gsub-1)&1、(gsub-2)&1）
:717-725  Fixpipe fp{nSize=nUse, mSize=mUse, srcStride=mTotalAl, dstStride=workspacePitch_,
          quantPre=F322F16, unitFlag=3}    // c113：硬件消费最后一发 Mmad 的 unit flag
          Fixpipe(zBase_[PlaneOffset(0,0)], c1);  Fixpipe(zBase_[PlaneOffset(1,0)], c2)
:726-727  SetFlag<FIX_M>(EVENT_ID0); fixPending_=true   // 延到下一 tile 第一次 Mmad 前
```

### 1.4 W 常驻变体的两个预取器（:730-783）

- `BulkPrefetchAWp`（:731-755）：只搬 A，`dValue = tiling_.k` **整 K 一发**（该路径 k≤256），进 `kBulkAWp0/1` 双缓冲；闸门 `mStart>=m || nIdx>=nBlocks_` 与 `mTake>128`。
- `BulkPrefetchWWp`（:758-783）：列块变化时才重搬 W1/W2 到固定槽 0/64KB；闸门 `nStart>=n` 与 `nTake>128`。
- 设计依据 :546-550 注释：连续 tile 通常共享同一列块 ⇒ W 每 tile 重搬浪费 ~2/3 的 bulk MTE2 流量。

### 1.5 `RunBranchOverlapK<BK>`（:785-874）：单 tile 双分支实验（R124）

"Branch" = SwiGLU 的两份权重 W1/W2 各自与同一份 A 做一次完整 GEMM。骨架：

```cpp
:787      ma=Align16(mUse_), na=Align16(nUse_)
:788-797  三张面板 Nd2Nz 参数；w1/w2/ap 直接复用 v-wp 的 L1 常量槽
          （kBulkW1Wp/kBulkW2Wp/kBulkAWp0——两套引擎共享同一张 L1 地图）
:798-802  DataCopy(w1)；pa.nValue=mUse_, dstNzC0Stride=ma 后 DataCopy(ap)；
          SetFlag<MTE2_MTE1>(EVENT_ID0)          // W1+A 先就绪
:804-805  DataCopy(w2)；SetFlag<MTE2_MTE1>(EVENT_ID1)  // W2 晚一拍挂旗
:806      WaitFlag<MTE2_MTE1>(EVENT_ID0)         // 只等 W1+A
:808-813  槽尺寸：BK==64 时沿用固定槽地址（kL0A_1/kL0B_11，与常规引擎布局兼容）；
          更宽的 BK 按实际对齐 extent 打包（aSlotBytes = ma*BK*sizeof(T)）
for branch in [0,2):                        // :815
:816-817      branch 1 先 WaitFlag<MTE2_MTE1>(EVENT_ID1)   // 这里才等 W2
:818-819      wp = w1/w2；cp = CO1 的 kC1Off/kC2Off          // 两分支各有自己的 C
for u in [0, units):                        // :820
:822-823          if (u >= 2) WaitFlag<M_MTE1>(6 + slot)
:824-825          kt、ka=Align16(kt)、kk=u*(BK/16)
:828-836          ★ if (!(branch==1 && u==0 && units==1)) 才做 A 的 LoadData——
                  注释："With one K unit, branch 1 reuses the A2 slot branch 0
                  filled; both Mmads are ordered on the same M pipe."
:837-840          W 的 LoadData：repeatTimes=(na/16)*(ka/16)、srcStride=1，一条搬完
:841-842          SetFlag/WaitFlag<MTE1_M>(4 + slot)
:843-851          MmadParams：m=ma, n=nUse_, k=kt,
                  cmatrixInitVal = (u==0U)，           // 两分支的首次 Mmad 都覆盖
                  unitFlag = (u+1==units) ? 3 : 2      // c112：0b10 中段 / 0b11 尾段
:852              Mmad(cp, a2, b2, mp)
:853-854          小 tile（(m/16)*(n/16)<10）且非尾发 ⇒ PipeBarrier<PIPE_M>
:855              SetFlag<M_MTE1>(6 + slot)
:857-859  等回最后两个 slot 的 M_MTE1
:860-869  Fixpipe：quantPre=F322F16、fp.unitFlag=3（c112 注释："consume the last
          Mmad's unit flag (replaces the explicit M_FIX set/wait pair; catlass
          copyL0CToGm pattern, case 29/56)"）
          Fixpipe(zBase_[workspaceOffset_ + branch*planeElements_], cp, fp)
:870-871  if (branch==0 && UsePlaneSplit()) CrossCoreSetFlag<2, PIPE_FIX>(planeFirstFlag_)
          // 第一个平面算完就放行 AIV
:873      注释："Single tile per core: no subsequent L1/L0 overwrite."
```

### 1.6 入口分派（:876-882）

```cpp
RunBranchOverlap() {
    if (branchWideK_) RunBranchOverlapK<128U>();   // :877-878
    else              RunBranchOverlapK<64U>();    // :879-881
}
```

`branchWideK_` 来自 host：`branchWideK_ = (tiling.reserved & 128U) != 0U`（:83）——**用一个 tiling 保留位当布尔开关**，host 不加新 key 就能切引擎形态。:884 起是 `RunBulkTileWPK`（v-wp 引擎本体，下一轮范围）。

---

## 二、好在哪里

1. **W 的搬运频率按"复用范围"分级，而不是一刀切**：三档——
   - 双 set 版：W 每 K-half 随 set 重搬（:586-594，三面板一起）；
   - W 常驻版：W 每列块才重搬（`BulkPrefetchWWp`，:757-783），A 每 tile 双缓冲（:730-755）；
   - 依据是实测注释 :548-549："refetching W per tile wastes ~2/3 of the bulk-path MTE2 traffic (16Kx256 profile: mte2 16.8us + MTE1 arrivals gated on it)"，对照 v129 版的 :542 "mte2 32.4us + L0-arrival stalls dominated the tile"——**同一个 16Kx256 profile，32.4us → 16.8us**，靠的就是把 W 从"每 tile"降到"每列块"。
2. **单 K 半直接改道**（:602-605）：`k≤256` 时 `RunBasicTileBulk` 一进门就把活转给 `RunBulkTileWP`。因为单半没有"半间接力"可做，W 常驻版省掉的 MTE2 更纯粹。**引擎内部还有第三层分派**（host key → RunBasicTile → 引擎内再分）。
3. **跨 half 的 L0 ping-pong 用全局计数器**（:659 `l0slot = gsub & 1U`，gsub 跨 half 累加不重置）：K 拆成两半后，第一半最后一个 unit 和第二半第一个 unit 依然各占一个 L0 槽，**半边界上没有气泡**。若写成 `u & 1`，每半开头都得等自己槽上的旧 Mmad。
4. **一个 MTE2 flag 护三张面板**（:623 对 :586-594 的三条 DataCopy）：三条 MTE2 在同一管道上按序完成，`SetFlag<MTE2_MTE1>` 在其后即代表"三张全部落地"。省掉两个事件，事件 ID 也只占 set&1 一个。
5. **参数拷贝改字段**（:588-590 `Nd2NzParams pb = pa; pb.nValue=nTake; pb.dstNzC0Stride=nAl;`）：三张面板的 Nd2Nz 参数只差 2 个字段，拷贝结构体再改，比三次独立赋值少犯错面。
6. **branch 引擎的旗分两拍**（:803/:805）：W1+A 先 `SetFlag(EVENT_ID0)`，W2 后 `SetFlag(EVENT_ID1)`；主循环 :806 只等 EVENT_ID0，W2 的等待推迟到 :817（branch 1 进口）。**W2 的 DMA 与 branch 0 的整段计算重叠**——这就是函数名 "Overlap" 的含义。
7. **W1/W2/A 面板的 L1 槽在三套引擎间复用同一张地图**（:795-797 直接用 `kBulkW1Wp/kBulkW2Wp/kBulkAWp0`）：branch 引擎不用重新设计 L1 布局，也不用在两引擎间搬数据。
8. **单 tile 尾部免清尾**（:873 注释 "Single tile per core: no subsequent L1/L0 overwrite."）：R124 声明这是单任务实验，每核只算一个 tile，L0C 之后没人覆盖 ⇒ 不需要 `SetFlag<FIX_M>`/残留旗清理。**收尾义务的范围取决于"后面还有没有人"**，不是无条件的。
9. **`c112` 的 Fixpipe 硬件消费**（:866-868）：`fp.unitFlag=3` "replaces the explicit M_FIX set/wait pair; catlass copyL0CToGm pattern, case 29/56"——把 `SetFlag<M_FIX>+WaitFlag` 两行换成 `Fixpipe` 参数里的一个位，还标了出处（catlass case 29/56）。
10. **`BK==64` 时沿用常规引擎的固定槽地址**（:810-813 注释 "Keep the original fixed-slot addresses for the 64-wide fallback"）：宽块按 `ma*BK` 打包、窄块退回 `kL0A_1/kL0B_11`——**同一个模板函数里两种 L0 布局共存**，64 宽路径的布局与其他引擎逐字节一致，出错面最小。

## 三、不容易想到的

1. **L1 预算"整 set 轮换"而非"逐面板轮换"**（:544-545）：双 set 版把 A+W1+W2 共 192KB 当一个原子在两个 set 间换（`bulkSet_ ^= 1U`，:709）。v130 头注释 :64-66："the bulk panels are double buffered (2x3x64KB = the same 384KB) and the next task's panels are prefetched while the current task is consumed, so the once-serial prologue disappears"——**把"预取下一个任务的三张面板"做成一个原子动作，序言就消失了**，代价只是 384KB（和 slab 布局同预算，:538-539）。
2. **跨任务预取与跨 half 预取互斥**（:631-643）：`nHalves==1U` 才允许预取**下一个 tile**（:639）；k>256 时预取的是**本 tile 的下一个 K half**（头注释 v131 :70-71："k>256 tasks prefetch their next K-half within the task, cross-task prefetch stays enabled for single-half shapes"）。一个 set 一次只能"欠"一张未来面板，两种预取抢同一个 `bulkReadyTile_/bulkReadyHalf_`（:619、:641-642），不能同时挂。
3. **`bulkReadyTile_` 是"跨调用欠条"**（:619-626）：上一 tile 预取的面板可能正是本 tile 要用的——`bulkReadyTile_ == tileId && bulkReadyHalf_ == h` 时**跳过 BulkPrefetch 与 SetFlag，直接 WaitFlag**。预取的收益按"命中率"兑现，代码里表现为一个 int64 成员变量跨 tile 存活。16 号 :55 提过"进入通用引擎前显式复位"，本文补上它的另一面：**bulk 引擎内部靠这张欠条吃到跨 tile 预取的红利**。
4. **A 面板逐 fractal 行装载、W 面板一条装载**（:674-676 vs :684-685）：A1 是 `dstNzC0Stride=mAl` 的 NZ 面板，fractal 之间不连续，必须 `for i in m1Total` 逐行 LoadData（每行 `aPanel[aBase + i*kFrac]`）；W 面板 `srcStride=1`（fractal 连续）一条 LoadData 搬 `n1Total*(kAlU/16)` 个 repeat。**Nd2Nz 的 dstNzC0Stride 决定了后面 LoadData 的循环形态**——搬进 L1 时怎么排，决定从 L1 搬到 L0 时要不要 for。
5. **branch 1 单 K unit 时复用 branch 0 的 A2**（:828-836）：`units==1` 时 branch 1 跳过 A 装载，直接用 branch 0 刚装好的 A2 槽。安全性论证写在注释里："both Mmads are ordered on the same M pipe"——两个 Mmad 在同一 M 管道上先后执行，branch 0 的 Mmad 读完 A2 之后 branch 1 的才会读。**省一次 L1→L0，省的理由是管道串行性**。
6. **Mmad 的 `m` 用对齐值、Fixpipe 的 `mSize` 用真实值**（:695 `mp.m = mTotalAl` vs :719 `fp.mSize = mUse`）：Cube 硬件按 fractal 算，必须给 16 对齐的 m；Fixpipe 写 GM 按 `dstStride=workspacePitch_` 落行，真实 m 就够。**同一个 m 有两个口径，各处各取所需**——用错一个就是越界或脏数据。
7. **`RunBranchOverlapK` 的两分支各自 `cmatrixInitVal = (u==0)`**（:847）：branch 1 的第一发 Mmad 也覆盖 C（不是累加），因为 c2 是另一块 CO1。注意它与 `RunBasicTileBulk` 的 `cmatrixInitVal = first`（:698，跨 K-half 全程只覆盖一次）**粒度不同**：单 tile 双分支 ⇒ 每分支各自覆盖；跨半累计 ⇒ 全局只覆盖一次。
8. **host 用 `tiling.reserved` 的一个 bit 当引擎开关**（:83 `(tiling.reserved & 128U) != 0U`）：不加新 tiling key、不改 key 枚举，就能从 host 传一个布尔进 kernel。实验性引擎（R124 注释："single-task experiment; no persistent or cross-task state changed"）用保留位开关，正主引擎才值得占 key。

## 四、容易想错的

| 陷阱 | 后果/他们的做法 |
|---|---|
| 把 L0 ping-pong 写成 `u & 1`（每 half 重置） | 半边界上同槽连续两次装载挤在一起 ⇒ 等 M_MTE1 的气泡；他们用 `gsub & 1`（:659），gsub 跨半累加 |
| 三张面板各挂一个 MTE2_MTE1 旗 | 事件浪费、ID 吃紧；MTE2 同管道按序完成 ⇒ 一个旗护三条（:623） |
| `BulkPrefetch` 返回 false 当错误处理 | 它是**资格闸**不是错误：mTake>128/k>512 等超限时返回 false，:620-622 直接 `return` 放弃本 tile（引擎选择树已保证正常情况不会走到这）——把资格检查和错误处理混为一谈就会写出"回退重算"的多余代码 |
| 预取旗无条件挂 | :619 先查 `bulkReadyTile_/bulkReadyHalf_`，已就绪就**只等不设**；否则 SetFlag 计数器多记一次，后面错配 |
| W 面板也逐 fractal 行 LoadData | 白白多个 repeat 循环；W 的 NZ 面板 fractal 连续（`srcDValue=k, dstNzNStride=1` 排布），一条 LoadData 即可（:684-685） |
| 两分支共用了 A2，branch 1 再装一次 A（或都不装） | units>1 时 branch 0 的 A2 会被 branch 1 的 u 覆盖 ⇒ 必须各自装载；units==1 才能复用（:830 的三重条件 `branch==1 && u==0 && units==1` 缺一不可） |
| 尾部只等最后一个 slot | 双缓冲深度 2，倒数第二个槽可能还在飞 ⇒ :711-716 / :857-859 展开等回两个（16 号 §三.2 同款纪律，这里是它在 bulk/branch 两引擎的落点） |
| 单 tile 引擎也照抄全套收尾 | branch 引擎没有 `SetFlag<FIX_M>` 尾巴（:873）：每核单 tile，L0C 之后无人覆盖。**收尾是为"下一个写者"服务的，没有下一个写者就不收** |
| `mp.m` 与 `fp.mSize` 取同一个值 | 取对齐值给 Fixpipe 会把 padding 行写进 workspace；取真实值给 Mmad 则 fractal 补不齐。两个口径（:695/:719） |
| k≤512 的面板"想当然"按 128 行排 | 面板是 **≤128 行 × ≤256 K 列**（:557-558），64KB 封顶的前提是 k≤512；k>512 时 `BulkPrefetch` 在 :570 直接拒绝——预算公式和资格闸必须成对出现 |

## 五、与我方对照

| 项 | ceprei（本段） | 我方 |
|---|---|---|
| L1 利用 | 384KB 预算内做"整 set 轮换"（:544-545）或"W 常驻+A 双缓冲"（:551-554），槽位常量手算 | A/W 每次计算从 GM 现搬，L1 只有单缓冲，没有"面板"概念 |
| W 搬运频率 | 三档分级（每 half / 每列块 / 每任务），注释给出 32.4us→16.8us 的实测差（:542/:549） | W1/W2 每 tile 全量重搬，无复用 |
| 跨 tile 预取 | `bulkReadyTile_/bulkReadyHalf_` 欠条 + set 双缓冲，序言消失（v130：16384x256 56.6 vs 61.1、8192x256 36.5 vs 42.1、32768x128 48.4 vs 52.2，头注释 :67-68） | 无跨 tile 预取，每 tile 从 MTE2 冷启动 |
| K>256 | 半 K 接力（nHalves 循环 + 跨半全局 gsub ping-pong），v131 实测 4096x512: 46 vs 67、8192x512: 75 vs 105（~-30%，头注释 :72-73） | K 一次进 L0 的假设（或整 K 循环但无半间预取） |
| 引擎开关 | kernel 内三层分派（:602-605）+ host 一个 reserved bit（:83） | host 一个 key 定路径，kernel 内不再二次分派 |
| 双输出（W1/W2） | 同 A2 配两份 B2、两块 CO1，两发 Mmad 一条链（:702-703）；branch 引擎则两分支串行、W2 DMA 藏进 branch 0（:804-817） | 同样两次 Mmad，但无"分支重叠"概念，W2 就绪才算 |
| Fixpipe | `fp.unitFlag=3` 硬件消费 Mmad 尾旗 + `F322F16`（:722-723/:866-868），标了 catlass case 29/56 出处 | Mmad 后 Cast，无 unitFlag 链 |
| 实验纪律 | R124 注释声明"单任务实验，不改持久/跨任务状态"（:785）+ reserved bit 开关 + 免收尾论证（:873） | 实验代码常直接挂在正主路径上，没有"实验不影响正式状态"的声明习惯 |

**可以直接搬的四条**（按改动从小到大）：

1. `Nd2NzParams` 拷贝改字段（:588-590）——零风险，纯少写。
2. `fp.unitFlag = 3` 替掉 M_FIX set/wait 对（:866-868）——10 号 §7.1 已列，本段给出 catlass 出处。
3. W 按"复用范围"分级搬运：先做最简单的"同列块连续 tile 不重搬 W"（对应 :757-783 的 Wp 思路），16Kx256 profile 有 32.4→16.8us 的参照收益。
4. 跨 half 的全局 ping-pong 计数器（:659）：如果做半 K 接力，ping-pong 槽号必须跨半累加。
