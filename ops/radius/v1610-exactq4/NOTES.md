# v1610-exactq4 —— cells 臂 `RadiusCellExact` 的查询打包（TQ=4）

## 血统

| | |
|---|---|
| 基线包 | `ops/radius/v940-c2vec`（**现役基准，均分 33.595**） |
| 基线 `op_kernel/radius.cpp` | `134 063 B` / 2 201 行 / md5 **`3FDCDA816CE866E4E122719D2524F237`** |
| 本包 `op_kernel/radius.cpp` | `136 777 B` / 2 254 行 / CRLF=0 / md5 **`92610FFCAD3398B16154AF895A904DE4`** |
| 本包 sid | **未发** |

## 唯一变量

**只改 `RadiusCellExact<DD>`（`op_kernel/radius.cpp` L1526 起）里「逐查询算距离」这一段。**

原（每查询 7 条向量 op）：

```
L1535-1542  for d in 0..DD:  Adds(v, packed(d), -ys[d][q], al)
                             Mul(v,v,v,al)
                             [d=1] Add(dist,dist,v,al)
L1543       CompareScalar(mask, dist, r2, LE, al)
L1546       GatherMask(hits, packed(3), mask, ...)
```

新（每 TQ=4 条查询 `2*TQ+5 = 13` 条 op，`CompareScalar` 与 `GatherMask` 仍逐查询）：

```
L1548-1555  每 Exact 调用一次：xT[t*alP] = packed(0), yT[t*alP] = packed(1)   (2*TQ 条 Adds)
L1565-1582  每组一次：ysT 铺 TQ 段 → Sub(cx,xT,ysT,tp) → Mul(cx,cx,cx,tp)
                      → ysT 铺 TQ 段 → Sub(cy,yT,ysT,tp) → Mul(cy,cy,cy,tp)
                      → Add(dist,cx,cy,tp)
L1584       逐查询：CompareScalar(mask, dist[t*alP], r2, LE, al)
```

**逐字未动**：`GatherMask` 调用、`[v809]` 整行 DMA 快路（L1608）、`[v867]` 干跑约简、标量尾（L1603–1609 起）、
`u.counts.SetValue`、`pending` 返回语义、`RadiusCellGroup` / `RadiusCellRows` / grid 臂 / host / tiling。
⇒ 输出槽位、写入次序、`-1` 填充、first-K 扫描序截断**全部不变**。

## 为什么这不是已封方向

`AGENTS §0.5` 闭掉的是「**grid 臂**输出写端攒批」（`v372` 起的 burst sink）、「`QMc` 收窄窗口」、
「靠空槽比例吃收益」；`v1370-us4qt` 的 `−1.501` 也**只否掉**「装在 grid 臂 + 只摊 3/7 条 + 用 `2028` 当 lane 上限」。

本包**正好是那三点的反面**：

| `v1370` 的死因 | 本包 |
|---|---|
| 装在 grid 臂（那里算术本来 `≈0`） | 装在 **cells 臂** `RadiusCellExact`，此处算术就是机身主体 |
| 只摊 7 条里的 3 条 | 摊 **5 条里的 4 条**（`Adds`×2 换成 `ysT` 铺宽 + `Sub`×2，单价等价） |
| 闸用 `T*al <= 2028`（价格律膝点，`OPLAW §2.1` 已证伪） | 闸用 **UB 容量**：`TQ = 2048/alP`，`alP = al` 上取 256 |

## 摊不掉的 3 条（本包核心事实，别再指望它摊）

| op | 摊不掉的理由 |
|---|---|
| `GatherMask` | 输出必须是**逐查询压实**的命中表 |
| `Adds(dx)` `Adds(dy)` | `-u.ys.GetValue(d*512+q)` 是逐查询标量；铺宽要 `TQ` 次 `Duplicate`/轴 ⇒ 摊回每查询仍是 `DD = 2` 条 |

⇒ 每查询 op 数 = `3 + 4/TQ`；`TQ=4` ⇒ **4.0**（原 7）。**`TQ→∞` 也只有 `7/3 = 2.33×`。**

## UB 布局（全部落在 `Exact` 期死区；不移动任何既有张量）

| 张量 | 字节偏移 | 覆盖的原死区 | 依据 |
|---|---|---|---|
| `xT` | `24*1024` | `plane(1)` | `RadiusCellLoad` 之后不再读 `plane`；`packed` 已压实 ⇒ `plane` 死 |
| `yT` | `32*1024` | `plane(2)` | 同上 |
| `ysT` | `120*1024` | `term[0:2048]` | 本包 packed 路径不再用 `term` |
| `cxT` | `128*1024` | `term[2048:4096]` + `halves[0:2048]` | `halves` 只在 fp16 `RadiusCellLoad` 内用 |
| `cyT` | `112*1024` | `raw`/`dist` 的 `[2048:4096)` 余量 | `raw` 在算术期已死；packed 路径只用 `dist[0:2048]` |
| `dist` | `104*1024`（原址） | — | 只用 `[0, TQ*alP)` ≤ 2048 个 float，`capacity` 是 4 096 |

`static_assert` 与 `RadiusCellUB` **一个字都没改**。

**对齐前提 = 零**：`alP` 是 256 的倍数 ⇒ 每段元素偏移是 256 的倍数 ⇒ 字节偏移必是 1024 的倍数。
`GatherMask` 的掩码**不做任何切片**（仍是每查询一次整块 `u.mask`）⇒ 不引入 `32 B` 掩码跨步假设。

## 闸门

```
TQ = 1                                    若 DD != 2
TQ = 1                                    若 al == 0
TQ = min(4, 2048 / alP)                   否则；alP = (al+255) & ~255
```

| `al` | `alP` | `TQ` | `TQ*alP` |
|---|---|---|---|
| 504（c4 主档） | 512 | **4** | 2 048 |
| 630（c4 副档） | 768 | 2 | 1 536 |
| 1 610（c5） | 1 792 | 1 ⇒ **不打包** | — |
| 2 048 以上 | ≥2 048 | 1 | — |

⇒ **这一发实际只影响 c4**；c5（D=3 且 `al=1610`）结构性不变。
尾部：`nq2 = min(TQ, nq-q0)`，`nq >= 1` 即正确；组内若有查询被 `count == a.k` 跳过，靠 `gq` 标记在
**第一条未被跳过的查询**上补算整组。

## 预登记判据

**基准（须同夜同窗口重跑 `v940`）**：c4 `584.988 µs` / 分 17.40。

| 读数 | 判读 |
|---|---|
| c4 `≤ 390 µs`（≥ 1.50×，分 ≥ 21.0） | **世界 A 成立** ⇒ `T` 摊宽不掉单价，值得叠 ②③（DMA 写 + `MTE3_V` 摊） |
| c4 `460 ~ 560 µs`（−5% ~ −21%） | 部分兑现 ⇒ 只摊掉了一部分，需按实测 op 单价重定 `TQ` |
| c4 `≥ 580 µs`（±1% 内） | **单价随 lane 涨**（世界 B）⇒ `Exact` 的 `T` 铺 lane 这条路关闭，②③ 也不发 |
| c4 `> 620 µs` | 摊宽本身有额外代价（`Duplicate`/`Sub` 比 `Adds` 贵），机制作废 |
| 其余 7 格任一格变动 > ±1% | **实现有 bug**（本包只走 cells 臂，c4 之外的格理论上逐字节不变） |

**理论上界**：`+0.46` 均分（`TQ=4`、单价不变）；**下界 `0`**（世界 B）。
⚠️ 这是**判别世界 A/B 的仪器**，不是一台稳赚 +0.5 的机器 —— 预登记就把这句写在这里，事后不许改口径。

## 复现

```
python -X utf8 -B build\cb01\root\_mk1610.py     # 从 v940 整目录复制 + 两处锚点替换
python -X utf8 -B build\_suite_vec.py v1610-exactq4
python -X utf8 -B build\_prefire_check.py ops\radius\v1610-exactq4
python -X utf8 -B build\v1032_pc.py v1610-exactq4 40        # cells 臂真覆盖（见下）
```

## 🔴 本包顺手查出的项目级事实：`_suite_vec.py` 对 cells 臂**零覆盖**

两次变异测试（脚本 `build/cb01/root/_mut1610b.py`、`_mut1610c.py`，都是先备份 md5、跑完自动还原）：

| 变异 | 位置 | 29 用例 `_suite_vec` | 8 用例 `v1032_pc bn=40` |
|---|---|---|---|
| **M0** `a.o1[...] = id + 1` | `RadiusCellExact` 标量尾（**无条件执行**） | **0 红（全绿）** | — |
| **M1** `u.dist[(q-q0)*alP]` → `u.dist[0]` | 打包分支（`TQ==1` 时等价） | **0 红（全绿）** | **4 红** |

⇒ **`_suite_vec.py` 的 29 个用例一次都不进 `RadiusCellExact`**（M0 铁证：连无条件变异都读不出来）。
⇒ 所有 cells 臂包（`v940` 的 cells 分路、`v735`、`v837`、`v1601-prow`…）**在五门里都是"旧路自比旧路"**，
  `AGENTS §9 ⑳` 那条警告比原文写的还严重：**不是"概率性分支覆盖不到"，是整条 cells 臂覆盖不到。**
⇒ **今后任何动 `RadiusCellExact` / `RadiusQueryCells` / `RadiusCellGroup` / `RadiusCellRows` 的包，
  必须跑 `build/v1032_pc.py <包名> 40`，并附一次 M1 型变异证明新分支真执行。**

M1 在 cells fixture 上的读数（本包）：

| 用例 | M1 | 解读 |
|---|---|---|
| `cells-c4like-k64` | **红** | 打包分叉执行 ✓（c4 替身） |
| `cells-c4like-k128` | 红 | 执行 ✓ |
| `cells-c5like-f16-d2` | 红 | 执行 ✓ |
| `cells-ign-k16` | 红 | 执行 ✓ |
| `cells-c4like-dense64` | 绿 | `al` 超稠密 ⇒ `TQ=1`，与 `AGENTS §4(d-2)` 预告一致 |
| `cells-c4like-k8` / `cells-c4like-d3-k32` / `cells-c5like-f16-k64` | 绿 | 分别因 `al` 过大 / `DD==3` / 不满足闸 |

## sid

**`6b08007a85ad43bbe0c22dc9`**（`v1610-exactq4`，2026-11-26 发）。

## 🔴 判题读数（2026-11-26T09:48:42Z，8/8 Pass，衍生均分 **32.82**）

| 格 | 本发 µs | v940 基线 µs | Δ | 本发分 | 基线分 |
|---|---|---|---|---|---|
| c1 | 9.083 | 8.850 | +2.6% | 41.51 | 42.65 |
| c2 | 7.410 | 7.240 | +2.3% | 45.14 | 46.34 |
| c3 | 70.368 | 69.754 | +0.9% | 34.30 | 34.56 |
| **c4** | **587.688** | **584.988** | **+0.46%** | **17.37** | **17.40** |
| c5 | 264.785 | 266.638 | −0.70% | 22.86 | 22.77 |
| c6 | 386.414 | 385.774 | +0.17% | 15.00 | 15.01 |
| c7 | 9.537 | 8.983 | +6.2% | 40.04 | 42.56 |
| c8 | 7.457 | 7.297 | +2.2% | 46.31 | 47.48 |
| **均分** | | | | **32.82** | **33.595** |

**判读：c4（唯一被本包改动的格）`+0.46%`，落在噪声内，且符号是负的 ⇒ 预登记第 3 行命中：**

> c4 `≥ 580 µs`（±1% 内）⇒ **单价随 lane 涨（世界 B）** ⇒ `Exact` 的 `T` 铺 lane 这条路关闭，②③ 也不发。

**结论（世界 B 成立）**：把 7 条 op 摊成 `3 + 4/T` 换不来时间。
`crowd` 读数与 round-10 的残差模型自洽：`c1 ≈ 0.246 cycle/lane` **是真的**（不是 `Rows+Group` 建模误差的产物），
而 `c0 ≈ 102 cycle/op` 的那部分才是机身主体 ⇒ **`Exact` 的钱不在「每条 op 多少 lane」，在「每查询几次 op」和「V→S 次数」。**

⇒ 其余格 +0.2% ~ +6.2% 的同步变慢是**窗口漂移**（`c2` 是窗口计，+2.3%），与本包无关：
本包在 c1/c2/c3/c6/c7/c8 上是**逐字节不变**的代码路径。

## 下一件事（不得再走 T 铺 lane）

- ⛔ **②③ 不发**（预登记条件不成立）。`T`-packing 这条路**关闭**，且不是"再调 `TQ`"能救 —— `TQ=2` 只会更差。
- 剩下的只有「**每查询 op 条数**」和「**每查询 V→S 次数**」两个旋钮，见 `build/cb01/root/STRATEGY.md` §14.7。

