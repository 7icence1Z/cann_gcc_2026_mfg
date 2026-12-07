# v2196-c2c8-bcastsub —— c2/c8 的「广播 `Sub` + `Mul` + `PairReduceSum`」最小形态

> **一句话**：v2194 已经在 c2/c8 上把「解交错」整段删掉了，但剩下的距离算法仍是
> **pE/pO 两块倍长模板 + 每查询 5 条向量 op / 29·al lane**；本包把这一段换成
> **广播 `Sub` + `Mul` + `PairReduceSum` = 每查询 3 条向量 op / 15·al lane、零模板**，
> 形态逐字取自**本仓真机跑过的** `v769-retaincells` L2190–2192。
> `d2` 与父包**逐位相同**（64 档 × 2 拓扑 A/B 已证），UB **新增 0 字节**，`uEnd` 一字不动。
>
> **`sid` = 未发。**

---

## 1. 血统与文件账

| 项 | 值 |
|---|---|
| 基线（血统）包 | `ops/radius/v2192-ms-tail3del`（8/8 Pass，38.92 均分） |
| 同族前驱 | `ops/radius/v2194-c2c8-pairreduce`（同闸门、pE/pO 形态；本包与它只差「距离算法」一段） |
| 形态来源（真机先例） | `2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp` **L2190–L2192** |
| 本包 | `ops/radius/v2196-c2c8-bcastsub` |

```
op_kernel/radius.cpp            329195 B  CRLF=0  noinline=5  md5 9E2C9AF8620EA029D08DA00428F9CAE4
op_kernel/radius_tiling.h         1562 B  CRLF=0  noinline=0  md5 1036A15004028CF2B3069319C56A7618
op_kernel/tiling_key_radius.h     3430 B  CRLF=0  noinline=0  md5 AFADA4AE46BF3485043760DD0BD40BDE
op_host/radius.cpp               22801 B  CRLF=0  noinline=0  md5 3A9117F4CBEC71B55C9DC38203ABCD38
---- 4 文件合计 356988 B（上限 390000，余量 33012 B）----
```

* 后 3 个文件与 `v2192`（也等于 `v2194`）**逐字节相同** ⇒ `workspace` 仍严格 0、host 侧零改动。
* 生成方式：`build/v2196_make.py`（新建脚本，**不碰** `build/v2194_verify.py`；用 `newline='\n'` 写出，逐处 `assert count == 1`）。
* `noinline` 守恒 5 个（体积税的闸门，见 AGENTS §0.5 第 2 条）。

---

## 2. 唯一变量

**文件**：`op_kernel/radius.cpp`
**行**：`else` 分支 `L2763–L2808`，三条 op 在 **L2801 / L2803 / L2805**
（`if (!pairMode)` 一侧是父包原样的 5-op 链，`L2746–L2762`）

`d2[i] = (x_i − qx)² + (y_i − qy)²` 在交错域 `[x0,y0,x1,y1,…]` 上的算法：

| | v2194（pE/pO 倍长） | **v2196（本包）** |
|---|---|---|
| 每查询向量 op | 6 个：`Muls(c0,pE,qx)` / `Muls(c1,pO,qy)` / `Add(c0,c0,c1)` / `Sub(c0,raw,c0)` / `Mul(c0,c0,c0)` / `PairReduceSum` | **3 个**：`Sub(c0,raw,qpair)` / `Mul(c0,c0,c0)` / `PairReduceSum` |
| 每查询 lane 访问 | **29·al** | **15·al** |
| 查询图案 | 每核一次建好的 **2 × 8192 B** 模板（16 个 `SetValue` + 8 轮倍长 `Adds`，16256 lane /核） | 每批按查询写 **32 float = 128 B**（`rem ≤ 4` 条查询 × 8 float） |
| `pipe` 事件 | 5 × `PipeBarrier<PIPE_V>`；无 `S_V` | 3 × `PipeBarrier<PIPE_V>` + **每批 1 道 `S_V`** |
| 死区占用 | `oIXF`(148096) + `oIXB`(156288) 共 16 KB | `oIXF` 前 **128 B** |

**唯一变量的三行**（本包 `L2801–L2805`）：

```cpp
                Sub(c0, raw, qpair[t * 8], (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});
                PipeBarrier<PIPE_V>();
                Mul(c0, c0, c0, l2);
                PipeBarrier<PIPE_V>();
                PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);
                PipeBarrier<PIPE_V>();
```

`l2 = al << 1`（`L2781`）。`qpair` 每批只写一次（`L2789–L2795`）：

```cpp
            for (int32_t t = 0; t < rem; ++t) {
                const uint32_t qo = (uint32_t)t << 3u;
                for (int32_t c = 0; c < 8; c += 2) {
                    qpair.SetValue(qo + (uint32_t)c,      yy0[t]);
                    qpair.SetValue(qo + (uint32_t)c + 1u, yy1[t]);
                }
            }
            SetFlag<HardEvent::S_V>(0);                       // L2798：全批只此 1 道
            WaitFlag<HardEvent::S_V>(0);
```

### 为什么这样写就等价（不是近似）

`BinaryRepeatParams{1,1,0,8,8,0}` 的语义：`src1BlkStride = src1RepStride = 0`
⇒ **每一次 repeat 都从同一个 32 B 基块取数**，即 `src1` 恒为 `[qx,qy,qx,qy,qx,qy,qx,qy]`。
`dstRepStride = src0RepStride = 8` ⇒ 每 repeat 前进 8 个 32 B 块 = 64 lane，与 `mask = 64` 对齐。
`repeatTimes = al/32` ⇒ 覆盖 `64·al/32 = 2·al` lane，正好是 `raw` 的 `[0, 2·al)`。

于是 lane 偶 `2i` 得 `x_i − qx`、lane 奇 `2i+1` 得 `y_i − qy`；`Mul` 平方后
`PairReduceSum(dst, src, rep, 64, 1, 1, 8)`（`dstRepStride = 1` ⇒ 输出连续）把相邻两 lane 相加，
`d2[i] = (x_i−qx)² + (y_i−qy)²` —— **与父包 `Adds/Mul/Adds/Mul/Add` 逐位相同**：
中间量完全一样（都是 IEEE-754 单次减、单次乘、单次加，没有任何 FMA 融合、没有换顺序）。

> ⚠️ 这也是为什么本包**必须**保持 `Mul(c0,c0,c0)` 与 `PairReduceSum` 分开两步：
> 若把平方与相加融进一条（FMA），末位会变 ⇒ 判题 WA（AGENTS §0.2 末条已明令禁止）。

### 新增的两处同步（各自为什么不多不少）

1. **WAR 防护 `if (q0 > 0) { V_S }`**（`L2785–L2788`）：本核若有**多批**，上一批的 `Sub` 读的正是这同一块
   128 B `qpair`，换批前必须等 V 读完再让 S 覆写。判题 c2/c8 每核 `nq = 2 < Tb = 4` ⇒ 只有 1 批
   ⇒ **这道防护一次都不会发**（静态断言已钉死它是条件式）。多批（`nq > 4`）时才发，属正确性兜底。
2. **毒尾 `PipeBarrier<PIPE_ALL>` → `S_V`**（`L2654–L2655`）：标量投毒写完只被下面的 `Duplicate` 读，
   而 MTE2 已由更上面的 `MTE2_V` 排干 ⇒ 真实的依赖只有 **S → V** 一条。段内 `PIPE_ALL` 残留已为 0。

---

## 3. 精确 diff（相对 `v2192-ms-tail3del`）

`radius.cpp`：5760 → **5953** 行，**+205 −12**，共 **15 个 hunk**
（比 v2194 的 10 个多：本包把 v2194 的「6-op 块」整段替换，并在旁边加了新注释块）。

| # | 落点（本包行） | 规模 | 内容 |
|---|---|---|---|
| 1 | L2288–L2358 | 新增 71 行 | `#if defined(FPGATE_LAND)` 里的本机桩：`BinaryRepeatParams` + `PairReduceSum` + **广播 `Sub`** |
| 2 | L2483–L2490 | 新增 8 行 | `qpair` 声明（死区 `oIXF`，32 float，`L2490`） |
| 3 | L2497–L2517 | 新增 21 行 | 闸门/理由注释 + `pairMode` 谓词（`L2516–L2517`） |
| 4 | L2562–L2563 | 新增 2 行 | 「`qpair` 是每批写的」注释 |
| 5 | L2569–L2570 | 新增 2 行 | 「`pairMode` 下没有 `GatherMask` 读 `pmsk`」注释 |
| 6 | L2572–L2576 | 替换 3→5 行 | 两条 `Duplicate(pmsk,…)`（`L2574–L2575`）包进 `if (!pairMode)` |
| 7 | L2594–L2597 | 新增 4 行 | 「`pE`/`pO` 倍长整段消失」注释 |
| 8 | L2611–L2614 | 新增 4 行 | 「解交错整段消失」注释 |
| 9 | L2616 | 新增 1 行 | 两条解交错 `GatherMask`（`L2622` / `L2625`）包进 `if (!pairMode)` |
| 10 | L2640–L2661 | 新增 22 行 | 毒尾改用精确 `S_V`（原 `PipeBarrier<PIPE_ALL>`） |
| 11 | L2708–L2710 | 新增 3 行 | `scBc/xbc/xbec`（瘦身 A 的缓存） |
| 12 | L2746 | 新增 1 行 | 父包 5-op 链包进 `if (!pairMode)` |
| 13 | **L2762–L2807** | 新增 46 行 | **本包核心**：`qpair` 批写 + `S_V` + 3-op 链 |
| 14 | L2899–L2910 | 替换 9→12 行 | 瘦身 A：`px` 窗缓存 |
| 15 | L2912–L2914 | 新增 3 行 | `scB = bs` |

**继承 v2194 的、本包一字未改的正确性改动**（清单，供 reviewer 对照）：

* `pairMode` 谓词 `(DD == 2) && (nvu <= 1024u) && ((kk == 4) || (kk == 8)) && ((!gate322) || (a.bx == 1))`（L2516–2517）；
* `pairMode` 下跳过 2 条 `pmsk` `Duplicate`（L2572）、跳过 2 条解交错 `GatherMask`（L2616）；
* 毒尾 `raw[2·nvu, 2·al)` 的标量补毒 + `Duplicate`（L2646–L2658）；
* 「瘦身 A」`px[bs]` / `px[bs+1]` 的批号缓存（L2708–L2710 / L2899–L2914）。

**本机桩（`FPGATE_LAND`，真机不可见）**：`struct BinaryRepeatParams`（L2308）、
`PairReduceSum`（L2318）、广播 `Sub`（L2341）：

```cpp
struct BinaryRepeatParams {                    // 严格按真机 6 个 uint8_t 的聚合初始化顺序
    uint8_t dstBlkStride, src0BlkStride, src1BlkStride;
    uint8_t dstRepStride, src0RepStride, src1RepStride;
};
template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &src0, const LocalTensor<T> &src1,
                uint64_t mask, uint8_t repeatTimes, const BinaryRepeatParams &rp) {
    ++g_n_vec;
    const int32_t per = (mask < 64u) ? (int32_t)mask : 64;
    for (int32_t r = 0; r < (int32_t)repeatTimes; ++r) {
        for (int32_t i = 0; i < per; ++i) {
            const int32_t b = i >> 3; const int32_t lane = i & 7;
            const int64_t dOff = (int64_t)r * rp.dstRepStride  * 8 + (int64_t)b * rp.dstBlkStride  * 8 + lane;
            const int64_t aOff = (int64_t)r * rp.src0RepStride * 8 + (int64_t)b * rp.src0BlkStride * 8 + lane;
            const int64_t bOff = (int64_t)r * rp.src1RepStride * 8 + (int64_t)b * rp.src1BlkStride * 8 + lane;
            dst.p[dOff] = (T)(src0.p[aOff] - src1.p[bOff]);
        }
    }
}
```

桩必须存在的原因：`build/v2098_us4/shim2098.h` 里只有 4 参的 `Sub(dst,a,b,count)`（L189），
**没有** `BinaryRepeatParams` / `UnaryRepeatParams` / `PairReduceSum` ⇒ 这三样都是我们在桩里补的。
桩定义位置在 `RadiusSmallDirect` **之前**（模板定义点名字查找），这是 v2194 已经踩过的坑。

---

## 4. 真机先例核对（逐字）

`2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp`（该文件 **L103** 是 `#define RADIUS_NATIVE_AND 1`，
所以 L2189 的 `#ifdef RADIUS_NATIVE_AND` 分支**就是真机实际编译进去的那一条**，`#else` 是标量兜底）：

```cpp
2168:            float x,y,z; RadiusLoadPoint<2,FP16>(a.y,i,x,y,z);
2169:            for (int p=0;p<8;p+=2) { query.SetValue(p,x); query.SetValue(p+1,y); }
...
2187:                int al=(len+63)&~63;
2189: #ifdef RADIUS_NATIVE_AND
2190:                Sub(delta,xy,query,(uint64_t)64,(uint8_t)(al/32),{1,1,0,8,8,0}); PipeBarrier<PIPE_V>();
2191:                Mul(delta,delta,delta,2*al); PipeBarrier<PIPE_V>();
2192:                PairReduceSum(sums,delta,al/32,64,1,1,8);
2193: #else
2194:                for (int j=0;j<len;++j) { float u=xy.GetValue(2*j)-x,v=xy.GetValue(2*j+1)-y; sums.SetValue(j,u*u+v*v); }
2195: #endif
```

逐字对齐表：

| 参数位置 | `v769` | 本包 | 说明 |
|---|---|---|---|
| `Sub` mask | `(uint64_t)64` | `(uint64_t)64` | 同 |
| `Sub` repeatTimes | `(uint8_t)(al/32)` | `(uint8_t)(al >> 5u)` | 同值（`al` 是 64 的倍数，`>>5` ≡ `/32`） |
| `Sub` `BinaryRepeatParams` | `{1,1,0,8,8,0}` | `{1,1,0,8,8,0}` | **同序同值**：`dstBlk,src0Blk,src1Blk,dstRep,src0Rep,src1Rep` |
| `Mul` 长度 | `2*al` | `l2 = al << 1` | 同值 |
| `PairReduceSum` rep | `al/32` | `(int32_t)(al >> 5u)` | 同值 |
| `PairReduceSum` mask | `64` | `64` | 同 |
| `PairReduceSum` 后 3 参 | `1,1,8` | `1,1,8` | `dstRepStride, srcBlkStride, srcRepStride` |
| 查询图案 | 8 个 `SetValue`（`p` 步长 2） | 同样 8 个 `SetValue`（`c` 步长 2） | 逐 lane `[qx,qy]` 重复 4 次 |

**`v769` 的规模也够用**：那边 `al/32 ≤ 34`（c5 的 `al = 2176`），本包闸门 `nvu ≤ 1024 ⇒ al ≤ 1024 ⇒ rep ≤ 32`
⇒ 比先例**更保守**。

**本包相对先例的唯一扩展**：`v769` 的 `query` 只在 `p < 8` 范围内写死 8 个 float；
本包要在**同一块 128 B 里装 `rem ≤ 4` 条查询**（`qpair[t*8]`，偏移 `t*32 B`，`oIXF % 128 == 0` ⇒ 恒 32 B 对齐）。
多出来的只有「多写几组 8 个 float」，不涉及任何新 API。

---

## 5. 成本账（lane 访问模型，**不是时间**）

脚本：`build/_tmp_cost.py`（临时账，纯算术）。场景取 c2/c8 判题形状：`al = 1024`、`nvu = 1000`、
`as = 1024`、`rem(nq) = 2`、`l2 = 2048`、单核。
计数口径：每条向量 op 的 **lane 读次数 + lane 写次数**各计 1
（`Adds`/`Muls` = 2·cnt；`Mul`/`Add`/`Sub` = 3·cnt；`PairReduceSum`/`GatherMask` = 2·al 进 + al 出 = 3·al；`Duplicate` = cnt）。

| 项 | `v2192` 父包 | `v2194` | **`v2196`** |
|---|---|---|---|
| 每查询 lane 访问 | 22528（22·al） | 29696（29·al） | **15360（15·al）** |
| 每核总量 | 51552 | 75696 | **30768** |
| 相对 `v2192` | 1.000 | 1.468 | **0.597（−40.3 %）** |
| 相对 `v2194` | 0.681 | 1.000 | **0.406（−59.4 %）** |
| 每查询向量 op 数 | 5 | 6 | **3** |
| 每查询 `PipeBarrier<PIPE_V>` | 3 | 5 | **3** |
| 每核惰性模板 | 0 | 16256 lane（占其总量 **21.5 %**） | **0** |
| 每核解交错 | 2 × `GatherMask`(2·al→al) + 2 × `Duplicate(128)` | 0 | 0 |
| 死区占用 | — | 16 KB | **128 B** |

⇒ **`v2196` 的 lane 账是 `v2192` 的 0.597×、`v2194` 的 0.406×**。
相对 `v2194` 省掉的 59.4 % 里，**21.5 个百分点是「整块模板归零」**（`pE`/`pO` 的倍长构造），
其余是「每查询 6 个 op → 3 个 op」。

⚠️ **这张表不许当时间用**：
① 各原语单价不同（`SetValue` 走 S 通路、`PairReduceSum` 是真机专门的成对归约原语，单价与 `Add` 不同）；
② 本机**没有 NPU**，一切时间读数都必须来自判题机 ⇒ 本表只用来**排序候选形态**，不用于预测 µs；
③ 真正的判据见 §7。

---

## 6. 本机门禁读数（`python -X utf8 -B build/v2196_verify.py` → **PASS**）

### 6.1 静态账

```
op_kernel/radius.cpp            329195 B  CRLF=0  noinline=5  md5 9E2C9AF8620EA029D08DA00428F9CAE4
op_kernel/radius_tiling.h         1562 B  CRLF=0  noinline=0  md5 1036A15004028CF2B3069319C56A7618
op_kernel/tiling_key_radius.h     3430 B  CRLF=0  noinline=0  md5 AFADA4AE46BF3485043760DD0BD40BDE
op_host/radius.cpp               22801 B  CRLF=0  noinline=0  md5 3A9117F4CBEC71B55C9DC38203ABCD38
---- 4 文件合计 356988 B（上限 390000）----
```

* `CRLF = 0`（4 个文件都是纯 LF；生成走 `newline='\n'`，AGENTS §7-1b）。
* `noinline` = 5（守恒）。
* `workspace` 严格 0（host 与父包逐字节相同 ⇒ `currentWorkspace[0] = 0`）。
* 后 3 个文件与 `v2192` 逐字节相同。
* kernel diff 15 个 hunk，**全部落在预期区域**；新增代码行对 10 类禁用原语的扫描 **0 命中**。
* 12 条结构锚点全部命中且次数正确；`BinaryRepeatParams` + 广播 `Sub` 桩被 `#if defined(FPGATE_LAND)` 包住。
* `pE`/`pO` 的**代码引用 0 处**（模板与倍长整段已删；只剩注释里的对照说明）；
  `Muls(c0,pE,…)` / `Add(c0,c0,c1,…)` 的 6-op 形态**已不存在**。
* 真机先例逐字命中 `Sub` / `Mul` / `PairReduceSum` 三行（见 §4）。
* `pairMode` 块内：`S_V` **恰好 1 道**、`V_S`（WAR 防护）1 道且**条件式**、`PIPE_ALL` **0 道**、`Muls` **0 道**。
* 毒尾：`S → V` 用精确 `S_V`，段内 `PIPE_ALL` 残留 0。
* UB：23 个 `o*` 常量与父包**逐个相同**；`oIXF = 148096`（`%128 == 0` ⇒ `qpair[t*8]` 偏移 `t*32 B` 恒 32 B 对齐）；
  `uEnd = 166016 B`（162.125 KB，红线 188 KiB = 192512 B，余量 26496 B）。
* 容量：`rem ≤ Tb = min(4, 4096/as)` ⇒ 4 条查询 × 8 float = 32 float = **128 B**。
* 尾参：`mask=64 / rep=al/32 / {1,1,0,8,8,0}` 与真机先例**同序同值**。

### 6.2 A/B：**64 档 × 2 拓扑（`bn=20` / `bn=40`）= 128 次运行，输出逐字节相同**

对拍法：同一个用例文件喂两列（`v2192` 与 `v2196`），补丁完全对称（只把 `RadiusRunRange<DD,FP16>(a)` 换成
「先 `RadiusSmallDirect<…>(…, true)`，被拒再回退」，两列同一段代码）⇒ **差异只能来自本包的改动**。

逐档结果（摘录，全表见 `build/v2196_full.log`）：

```
bn=20：
    c2-n512-sp             A==B:True  bsub=40 prs=40 qb=40 ok=20/20 decim=20/0 pmsk=20/0 px=80/40
    c2-n1001-sp            A==B:True  bsub=40 prs=40 qb=40 ok=20/20 decim=20/0 pmsk=20/0 px=80/40 t1=20 zf=20
    c2-k8-n1000-de         A==B:True  bsub=40 prs=40 qb=40 ok=20/20 decim=20/0 pmsk=20/0 px=80/40 t1=20
    c8-n1024-sp            A==B:True  bsub=40 prs=40 qb=40 ok=20/20 decim=20/0 pmsk=20/0
    c8-n1001-sp            A==B:True  bsub=40 prs=40 qb=40 ok=20/20 decim=20/0 pmsk=20/0 t1=20 zf=20
    c2-k16-n512-sp         A==B:True  [闸门关] bsub=0 decim=20/20 pmsk=20/20
    c2-n2048-sp            A==B:True  [闸门关] bsub=0 decim=20/20 pmsk=20/20
    c2-r0-n512             A==B:True  [r=0 入口拒绝] bsub=0
    c1-d3-m75-k32          A==B:True  [闸门关] bsub=0
bn=40：同上，ok=40/40、decim=40/0、pmsk=40/0
```

* `px` 那一列在 `bn=20` 是 `80/40`（瘦身 A 生效）、在 `bn=40` 是 `80/80`
  ⇒ **每核只 1 条查询时缓存无从命中，本项在 `bn=40` 上是中性的**（如实记录，见 §8 第 6 条）。

### 6.3 触发计数（证明新分支真的跑了，AGENTS §9-⑳）

```
bcastSub 执行 3920 次 / PairReduceSum 3920 次（98 个 c2/c8 档真跑）；qpair 批写覆盖 3920 条查询
解交错：父包 2940 次 → 本包 0 次；pmsk：本包 0 次（均须 0）；毒尾零头分支 780 次、标量补毒 120 次
反例档 20 个 / D=3 控制档 4 个（全须 0 触发）
逐核 ok：2940/2940 核接住（ok=0 共 0 个核）；Σnq 与 m 逐档核对通过
`px` GM 标量读：父包 4160 次 → 本包 3120 次（省 1040 次 = 25.0%）
```

读法：

* **3920 = 98 档（49 个 c2/c8 用例 × 2 拓扑）× 每档 40 条查询** ⇒ 广播 `Sub` / `PairReduceSum` 与 `qpair` 批写
  **一一对应**，既没有多跑也没有漏跑。
* **解交错 2940 → 0、`pmsk` 0** ⇒ v2194 起的两段整块跳过**继承正确**。
* **780 / 120** ⇒ 毒尾 `nvu < al` 与 `2·nvu % 8 != 0` 两个零头分支都真跑过（不是死码）。
* **20 个反例档**（`k=16`/`k=32`/`n=1025`/`n=2048` × c2/c8 × 2 拓扑）+ **4 个 D=3 控制档**
  全部 `bsub = 0`，且 `decim` / `pmsk` 与父包**完全相等**（20/20、40/40）⇒ 闸门外一格没动。
  `c2-d3-k4-n512` 的 `ok=0` 是**设计使然**（D=3 不归薄路径管），也正是它在 D=3 上 `bsub = 0` 的原因。
* **逐核 ok = 2940/2940**：`ok=0` 的核一个都没有 ⇒ 这两个 µs 格上不存在「部分核回退、收益打折」。
* **`Σnq == m` 逐档核对通过**（c2/c8 `m = 40`；c1/c7 `m = 75`），且每档跑满 `blockDim` 个核。

---

## 7. 预登记判据（**发炮前写死，事后不许改**）

**主判据**：c2、c8 的 **µs** 与「**同夜重交的 `v2194`**」逐格比（AGENTS §5 第 5 条：不许和几天前的台账比）。

| 结果 | 判定 |
|---|---|
| c2 与 c8 **都** ≤ 基线 − 0.4 µs | **通过**（c2 逐格重复性 ±0.18 µs ⇒ 0.4 µs 才是可信门槛，AGENTS §0.6） |
| 其余 6 格全部在噪声内（c1/c7/c8 ±0.2 µs）且 8/8 Pass | 附加通过条件 |
| c2 或 c8 任一格变慢 > 0.3 µs | **判负**，回滚 |
| c1 / c7 任一格变慢 > 0.2 µs | **判负**（体积税/UB 布局移位，AGENTS §5 第 5 条） |
| 任一格 WA / RE | **判负** |

**预期（预登记，非实测）**：c2 / c8 各 **−0.5 ~ −1.5 µs**。
依据：lane 账 −59.4 %（vs `v2194`）、每查询 op 数 6 → 3、每核 16256 lane 的模板构造归零、5 道 → 3 道 `PipeBarrier`；
代价侧只有「每批 +1 道 `S_V`」与「每批 8·`rem` 次 `SetValue`（UB 标量写 ≈ 7.4 cycle/次，`rem = 2` ⇒ ≈ 118 cycle/核）」。
⚠️ 增益换算成均分必须走完四步（AGENTS §0.7-9(b)）：**比值 → ÷0.405465 → +1 → 100÷**，两端各算一遍再相减，不许用斜率乘跨度。

**反证条件**（出现即认定「机制不成立」，而不是「窗口不好」）：
c2 与 c8 **同时**落在 −0.4 µs 门槛之内，而 `Σnq` / `ok` 计数一切正常
⇒ 说明「少 3 个 op、少 44928 lane/核」在真机上换不来时间，即这两个 µs 格的天花板**不在算术、而在发射/入口**
（与 AGENTS §0.1 第 2 条的结论一致）。此时本族应整体关闭，不要再派同族变体。

---

## 8. 风险与未证（逐条）

1. **广播 `Sub` 的单条 op 价未知**。`v769` 跑过这个形态，但没有同口径的 op 级计数
   ⇒ 我们只知道「lane 少了 59 %」，**不知道时间少多少**。这是本包最大的不确定项。
2. **每批新增 1 道 `S_V`**。`rem = 2` 时每核 2 批 ⇒ 2 道；`v2194` 是 0 道。
   若 `S_V` 在真机上价高，这一条可能吃掉相当一部分收益。
   ⚠️ `S_V` 与 `V_S` 不是同一件事：`S_V` 是「标量写完 → 向量读」，不涉及 `rsvdCnt` 回读
   （后者才是 AGENTS §0.1 里那个每查询 ~1240 cycle 的已知贵项）。
3. **`qpair` 的写是标量写**（`SetValue`）。`rem = 2` ⇒ 16 次/批、32 次/核；
   真机 UB 标量写 ≈ 7.4 cycle ⇒ ≈ 237 cycle/核，相对每核 ~30768 lane 的工作量可忽略 —— **但这是模型账**。
4. **`PairReduceSum` 的 `rep = al/32 ≤ 32`**，比先例（`v769` 最大 34）更保守；`mask = 64` 与先例同。
   未证的是「`dstRepStride = 1` 的连续输出在极小 `al`（`n = 64 ⇒ al = 64 ⇒ rep = 2`）上的实现边界」——
   本机桩按语义实现、A/B 已覆盖 `n = 64`，但**桩的语义不等于真机的实现边界**。
5. **本机没有 NPU**：`build/` 里所有 shim / 桩都是我们自己写的宽松实现，只证语义、零性能信息。
   `build/v2196_verify.py` 的 PASS **只等于「语义与父包逐位一致 + 新分支真的跑了」**。
6. **`bn=40` 上的瘦身 A 为中性**（见 §6.2）。若判题机实际用 `bn=40`，`px` 那 25 % 的收益不存在
   ⇒ 不要把 `px 4160 → 3120` 当成 `bn=40` 的收益记账。
7. **本包只买 c2/c8 两格**（`DD==2 ∧ kk∈{4,8} ∧ nvu≤1024`）。其余 6 格逐字节不变
   （A/B 与 20 个反例档已证）⇒ 期望均分增益 = 这两格的增益 ÷ 8 权重后的结果，且必须按 §7 的四步换算。
8. **`al` 上界与 `n < 131072`**：`nvu ≤ 1024` 已蕴含 `n < 131072` ⇒ `gate322` 里 `n` 那一项恒真，
   `((!gate322) || (a.bx == 1))` 这半个谓词在本包是**继承来的保险**，不是因为需要（理由见 L2508–L2513 注释）。

---

## 9. 复现命令

```powershell
# 生成（只在 build/ 里新建脚本，不碰 build/v2194_verify.py）
python -X utf8 -B build/v2196_make.py

# 门禁：静态账 + 64 档 × 2 拓扑 A/B（约 4~5 min）
python -X utf8 -B build/v2196_verify.py
#   只跑静态：  python -X utf8 -B build/v2196_verify.py --static
#   只跑 A/B：  python -X utf8 -B build/v2196_verify.py --ab
#   全量日志：  build/v2196_full.log
```

失败时的自查顺序：① 锚点命中次数（`inject` 的 `assert`）→ ② 结构断言（§6.1）→ ③ A/B 首个不等档。

---

## 10. 台账

| 项 | 值 |
|---|---|
| `sid` | **未发** |
| 平台提交 | 无（本包从未提交，也未借别人的 `sid`） |
| 判题读数 | 无（本机无 NPU，§8 第 5 条） |
| 本机门禁 | `RESULT: PASS`（静态 + 64 档 × 2 拓扑 A/B + 触发计数 + 逐核 `ok` / `Σnq`） |
