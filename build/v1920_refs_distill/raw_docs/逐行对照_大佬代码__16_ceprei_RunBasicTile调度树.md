# 16 · ceprei `RunBasicTile`：Cube 引擎总调度树 + 多 slab 通式（1733–1954 逐行）

> 这是 10/13/15 号文档的收口：**ceprei 全部 Cube 引擎的入口**。逐行读完。

---

## 一、实现方式：kernel 内部还有一棵"引擎选择树"

```cpp
if (combined_)                        RunCombinedTile<128/64>(tile, next);   // 拼宽引擎
if (residentK_)                       RunResidentTile<128>();                // L1 常驻
if (mUse<=128 && nUse<=128 &&
    (k<=256 || (k<=512 && m>=4096)))  RunBasicTileBulk(tile, next);          // bulk（半K 只给 huge-M）
if (单K slab && 单N块 && mBlocks>=2)  RunSlabPipelineM(...);                 // M 流水
else  →  下面的通用多 slab 通式
```

★ host 的 key 负责"选路径"，**kernel 里还有第二棵树负责"选引擎"**——两棵树都是
按实测划界：bulk 的半 K 形态 `k<=512 && m>=4096` 才开（v134 注释：中 M 的 k=512
在 bulk 上慢 ~15%，回落 slab）。

## 二、好在哪里（本轮新读出的 5 条）

1. **slab 宽度必须给 ping-pong 留两个槽**（v128，`:1763-1768`）：
   `slabW = (k>=512) ? 256 : 128`。原文："a 256-wide partition would leave a single
   slab with no double buffering (2048x256 +11%)"——
   ** slab 宽不是越大越好，宽到只剩 1 个 slab 就没有双缓冲了**。
2. **W 面板跳过条件内联**（`:1815-1823`）：
   `if (mb==0 || nBlocks!=1 || nSlabs!=1)` 才重搬 W——单 N 块单 K slab 时 W 对所有 M 组不变，
   且"group 排空时读者已结束，只有 A 被覆盖"。这是 `RunResidentTile` 的**条件内联版**。
3. **跨组 fence 只在 N 组之间**（`:1785-1787`）：`if (nb!=0) PipeBarrier<PIPE_ALL>()`——
   同 N 组内靠事件链，跨 N 组才全流水栅栏。
4. **fixPending_ 的等待点放在 L0 装载之后**（`:1896-1901`）：
   原注释："L0 loads above already run while the previous tile's Fixpipe drains; only the C
   write must wait"——**WaitFlag 的位置决定谁能和 Fixpipe 重叠**：放 Mmad 前 = L0 装载被卡；
   放装载后、Mmad 前 = 只有 C 写被卡。
5. **`unitFlag=3` 只在整个 tile 的最后一个 K unit 发**（v204，`:1910-1914`）：
   ```cpp
   mp.unitFlag = (gsub + 1U == totalUnits) ? 3U : 2U;
   // Signalling 3 at the end of every slab let the Fixpipe start before the
   // later slabs landed (the multi-slab race behind the large-d hangs/corruption).
   ```
   ★ **这是用 WA/挂死换来的教训**：每个 slab 末尾都发 3 ⇒ Fixpipe 提前启动 ⇒ 大 d 挂死/数据坏。
   10 号文档说"中段 2 / 尾段 3"是 **Mmad 链级**；这里是 **tile 级（跨 slab 累计 totalUnits）**——
   同一个宏，两个粒度，混用就是事故。

## 三、不容易想到的

1. **两棵调度树并存**（host key → 路径；kernel 内 → 引擎）。同一份 kernel 里
   5 台引擎（combined/resident/bulk/slab-M/通用）按 `m,n,k` 区间选择，
   **区间边界全部来自实测**（v128/v129/v131/v134 的百分比都写在注释里）。
2. **尾部清旗按"最后两个"**（`:1926-1937`）：`MTE1_MTE2(2+(nSlabs-1)&1)` 和 `(nSlabs-2)&1`、
   `M_MTE1(6+(gsub-1)&1)` 和 `(gsub-2)&1`——**双缓冲深度是 2，所以要等回两个**，
   写成循环反而难读，直接展开两条。
3. `bulkReadyTile_/bulkWIdx_` 在进入 slab 通式前**显式复位**（`:1761-1762`）——
   两套引擎共享成员变量，切换路径时必须把对方的状态清掉。

## 四、容易想错的

| 陷阱 | 后果 |
|---|---|
| 每个 slab 末尾发 `unitFlag=3` | Fixpipe 提前消费 ⇒ **大 d 挂死/数据坏**（他们真实踩过） |
| slab 宽一味取大 | 只剩 1 个 slab ⇒ 无 ping-pong ⇒ 反而慢 11% |
| `fixPending_` 的 WaitFlag 放在 L0 装载前 | 上一 tile 的 Fixpipe 排空会卡住本轮 L0 装载 ⇒ 重叠消失 |
| 换引擎不清对方的 pending/ready 成员 | 残留状态在另一套事件编号下错配 |
| host key 选对了路径就万事大吉 | kernel 内第二棵树还有 5 个分支，**边界错了照样走错引擎** |

## 五、至此 ceprei Cube 全景（10/13/15/16 四份拼完）

```
host key → 路径 → RunBasicTile 引擎树
   ├─ combined：B 拼宽 [W1|W2]，n=2N 一发 Mmad，Fixpipe ndNum=2 拆两平面
   ├─ resident：W 整 task 常驻（residentColumn_ 判断），A 双缓冲
   ├─ bulk：    m,n≤128 且 k 合格，半 K 单元（huge-M 专属）
   ├─ slab-M：  单 K slab 单 N 列，M 组流过 L1，W 常驻
   └─ 通用：    多 slab 双缓冲（slabW 128/256）+ 多 K 单元 havePrev
   共同纪律：EVENT_ID 分段（0/1、2/3、4/5、6/7 + FIX_M 单独）
             unitFlag 分级（2 中段 / 3 仅 tile 末尾）
             cmatrixInitVal 首块覆盖
             (m/16)(n/16)<10 补 PIPE_M
             尾部等回最后两个 slot
```
