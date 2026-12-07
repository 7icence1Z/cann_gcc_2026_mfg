# v548-tabhoist 前提复核：**两处前提都不成立 ⇒ 不建包**

> 血统包 `ops/radius/v545-segvec2`（kernel md5 `D3572838E065E3C99C24FD2BDCF05798`，8/8 Pass，sid 见该包 NOTES §10）。
> 本文件是**只读复核**的产物：`ops/` 一个字节未改，全部证据可重跑。
> 复核仪器：`python -X utf8 -B build\_v548a_probe.py`（把 v545 内核复制到 `build/_v548a_probe/` 后插桩，
> 用 `_suite_vec.py` 同一套 shim 编译，判题 8 格的反解形状逐格跑，数四个函数入口的调用次数）。

---

## 1. 任务卡给 A 的前提

> 「`RadiusVecGateScan`（fp32）与 `RadiusVecGateScanHalf`（fp16）是否仍在**每条查询**里重建
> 那张 `ix[t] = t*DD*4` 的标量表（v545 基线 L~731-880 / L~940-1010）」
> 「若确实如此 ⇒ 提到每核一次（q=ceil(m/bn) 查询共享；q=1 纯赢，q=2 减半）」

这句话有两个可独立证伪的成分：**(a) 表是不是每条查询建一次**；**(b) 这条臂在判题形状上会不会被执行**。
两个都不成立。

---

## 2. 前提 (a) 不成立：表**已经**是每核一次

`RadiusVecGateScan<DD>`（fp32）：造表在 **L764-766**，紧随其后的 `PipeBarrier<PIPE_ALL>()` 在 L767，
而**查询批循环 `for (int64_t bq = qs0; bq < qs1; bq += VEC_QB)` 在 L773** —— 即造表在循环**之前**，
循环体内（L779-870）再没有任何 `idx.SetValue`。

```
L752-757  LocalTensor ... c0/c1/c2/d2/tt/gg 声明
L764-766  for (uint32_t e = 0; e < VEC_CH; ++e) { idx.SetValue(e, e * (uint32_t)(DD * 4)); }   ← 造表（VEC_CH=1024 项）
L767      PipeBarrier<PIPE_ALL>();
L773      for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) { ... }                                ← 查询批循环（VEC_QB=8）
```

`RadiusVecGateScanHalf<DD>`（fp16）完全同构：造表 **L950-952**，`PipeBarrier` L953，批循环 **L959**。

而且这两个函数的**调用点各只有一个，且都在每核的段级**：
`RadiusRunRange` 的 fp32 支 L2096、fp16 支 L2113 —— 也就是说这张表**每核最多建两次**（两个段），
从来不是"每查询一次"。

> 真正"每条查询重建一次"的表在**别处**：`RadiusScanQuery` 的 seg 向量支，
> `LocalTensor<uint32_t> vix(..., SEGV_OIX, SEGV_NB)` 声明在 **L386**、造表循环在 **L397-408**，
> 而 `RadiusScanQuery` 是逐查询调用的（`RadiusRunRange` 的逐查询环 L2137+，调用点 L2192）。
> 那张表 `ntab = min(n, 1024)`、`ntab/2` 次 int64 标量写，正对 **c2**。
> **它就是已排队包 `v546-segvec-idx` 的靶子**（同一张表、同一格、同一处代码）⇒ A 若改打这里 = 与 v546 撞车。

---

## 3. 前提 (b) 不成立：两条门控臂**在任何输入上都不会被执行**

### 3.1 路由：GridScan 先试，门控臂只是 fallback

```
L2093  if (a.n >= 256) {
L2094      if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
L2095  }
L2096  RadiusVecGateScan<DD>(...);            ← 只有 GridScan 返回 false 才到得了
L2110-2111  fp16 侧同构：RadiusGridScan<DD,true> 先试
L2113  RadiusVecGateScanHalf<DD>(...);
```

### 3.2 `RadiusGridScan` 返回 false 的路只有两条，都不可能在判题形状上触发

* **L1229** `if (ubEnd > (188u * 1024u)) { return false; }`；
* L1292 `if (!ok) { return false; }` —— 但那是 `#if NRC_GM_PLANE` 探针块内，而 L1120 `#define NRC_GM_PLANE 0` ⇒ **编译期不存在**。

`ubEnd` 只依赖 `DD / FP16 / NB`（L1199-1219 全是 `cur` 累加），**与 `n`、`m`、`k` 无关**。
按 L1199-1219 逐项累加（`QM = GRID_QMAX = 512`、`NB = 2048`，除 `DD==2 && !FP16 && k<64` 取 512 外），
并用 `build/_v549_ubend.py` 在 shim 里**把 `ubEnd` 打出来实测**（UB 槽是编译期常量算术 ⇒ 这组数与 pipe 实现无关）：

| 实例 | `ubEnd`（实测） | 占 188 KB 闸 |
|---|---|---|
| `DD=3, fp32, NB=2048` | **92 480 B** | 48.0% |
| `DD=3, fp16, NB=2048` | **104 768 B** | 54.4% |
| `DD=2, fp16, NB=2048` | **82 368 B** | 42.8% |
| `DD=2, fp32, NB=2048`（K≥64） | 74 176 B（= 82 368 − `NB*DD*2 = 8 192`〈fp16 专属平面〉） | 38.5% |
| `DD=2, fp32, NB=512`（K<64） | **24 832 B** | 12.9% |

⇒ **对所有 template 实例都 ≤ 104 768 B ≪ 192 512 B** ⇒ L1229 恒假 ⇒ `RadiusGridScan` 恒返回 true
⇒ **L2096 / L2113 是全域死码**（`n < 256` 时连外层门 L2093/L2104 都过不去，更进不来）。

### 3.3 插桩实测（构造性证据，不是读代码推断）

插桩在四个函数入口各打一行 stderr，然后用 `_suite_vec.py` 同一套 shim 编 `RADIUS_HAVE_VEC` 列：

| 反解形状（对应判题格） | `RadiusGridScan` | `RadiusVecGateScan` | `RadiusVecGateScanHalf` | `RadiusScanQuery` |
|---|---|---|---|---|
| `n=1025 m=75 d=3 k=32` fp32（c1） | 1 | **0** | **0** | 0 |
| `n=1025 m=75 d=3 k=32` fp16（c7） | 1 | **0** | **0** | 0 |
| `n=1025 m=20 d=2 k=8` fp16 `by=2`（c8） | 1 | **0** | **0** | 0 |
| `n=1024 m=20 d=2 k=16` fp32 `bx=by=2`（c2） | 0 | **0** | **0** | 20 |
| `n=2049 m=400 d=3 k=64` fp16（c3） | 1 | **0** | **0** | 0 |
| `n=256 m=33 d=2 k=8` fp32 | 1 | **0** | **0** | 0 |
| `n=128 m=33 d=2 k=8` fp32 | 0 | **0** | **0** | 33 |
| `n=4096 m=75 d=3 k=32` fp32 | 1 | **0** | **0** | 0 |

对照组（`GRID` 出现、c2/`n=128` 的 `SCANQ` 出现）证明插桩确实编进了可执行路径、不是恒零的空跑。
`VGS`/`VGSH` 全表为 **0** ⇒ 与 §3.2 的算术一致。

---

## 4. 结论：A 不能建

1. **机制已存在**：把"每查询一次"提到"每核一次"这件事，v545 在门控臂里**早就做完了**（L764 / L950），
   没有可再提的东西；
2. **改在死码上 ⇒ 判题可见行为零字节变化**，预期收益恒为 0（不是"小"，是"恒 0"）；
3. **负控制不可能变红**：纪律要求"改坏关键参数 ⇒ `_suite_vec` 必须红，以证明新路真执行"。
   死码路径上把 `DD*4` 改成 `DD*4+4`，`_suite_vec` **必然全绿** —— 也就是说这个包连"自证执行"都做不到。
   一个既不能自证执行、又按算术恒零收益的包，建出来只会污染台账。

⇒ **`ops/radius/v548-tabhoist` 不创建，v548 号留空**（留给下一个真有变量的包）。
⇒ 任务卡里 A 想起到的"c1/c7/c8 各掉到 `tbest×2`"的作用，只能由**别的机制**承担；
   同一个目标格上已排队/在建的两条路是 `v547-brutevec`（GridScan 臂改为每核一次的免建表暴力扫）
   与 `v549-ubdeep`（GridScan 的造表本身向量化）。

---

## 5. 顺带更正一条被当成"已由真机证实"的背景事实

任务卡原文：「现在 `SEGV_OIX=41248` 上 `CreateVecIndex`+int32 `Muls` 真机过了」。

**这句话不成立**，两处证据：

* `SEGV_OIX` 上那张字节偏移表，v545 用的是**标量** `SetValue`：
  `vix64.SetValue(...)`（`LocalTensor<int64_t>`，两项一次写）在 **L398-408**，不是向量原语；
* `Select-String -Path ops/radius/v545-segvec2/op_kernel/radius.cpp -Pattern CreateVecIndex`
  ⇒ **0 处活调用**（只在 L761、L1298 的注释里被提到）。v545 里所有 `Muls` 都是 `float` 版
  （L834/L1022 的 `Muls(tt, d2, -1.0f, ...)`），**没有任何 int32 `Muls`**。

⇒ 真机上跑通过的、与 B 需要的形态**逐字同形**的先例仍然只有一处：
**`ops/radius/v326-vecgate/op_kernel/radius.cpp` L554-568**（int32 视图 + `CreateVecIndex` + `Muls` +
两道 `PipeBarrier<PIPE_V>`，8/8 Pass，2026-11-20 00:37，sid `6aff25b185ad43bbe0d6b3b8`），
**位置在 `RadiusVecGateScan` 臂内**（正是 §3 证明的、今天已经不可达的那个臂）。
把这段序列搬到 `RadiusGridScan` 的 `oIX` 上，是**从未被任何一发验证过**的组合 —— 这正是 `v549-ubdeep` 要裁决的事。

另：`build/devlab/notes/TABLE_CLOSED.md` §2 已把"向量化造表"标为**永久关闭**（5 发 0 胜）；
但同一目录 `RE_TABLE_PROLOGUE.md` 用 devlab 真机（910B3、CANN 9.2.1）在最小内核上证明
`CreateVecIndex/ArithProgression/Duplicate` 写 64 B 对齐、≤2048 项、UB 占用 160 KB 的 int32 槽
**四个原语两条管道全部 rc=0、逐元素 PASS** ⇒ "位置本身有毒"在最小内核里不成立，
真正的差别只剩那颗 1600 行内核的其余部分（该文件 §5 列了三个待验假设）。
`v549-ubdeep` 是这条线上第一个"完整内核 + 真目标形状"的判决实验；它若 RE，按任务卡把结论追加进
`build/devlab/notes/PORTAL_STATE.md`（追加，不覆盖）。

---

## 6. 复核方法（全部可重跑）

```
python -X utf8 -B build\_v548a_probe.py          # §3.3 的表
(Get-FileHash ops\radius\v545-segvec2\op_kernel\radius.cpp -Algorithm MD5).Hash   # D3572838E065E3C99C24FD2BDCF05798
```
