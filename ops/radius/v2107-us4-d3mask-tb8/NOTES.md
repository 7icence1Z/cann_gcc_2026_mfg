# v2107-us4-d3mask-tb8 —— 改动 A（D=3 常量周期-3 掩码解交错）+ 改动 B（cap=ceil(m/Tb)、Tb 4->8）

**未发**（本节点无提交权，一个 sid 都没发；包内不写任何 sid）。
唯一变量 = build/w_us4_break/DESIGN.md §4.A + §4.B 的**两处审计过的改动**，其余逐字节继承父包。

## 1. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2104-combo-c3c6-csr` |
| 父 `op_kernel/radius.cpp` md5 | `65C994FF4C97189F24FF468BA4B77147` |
| 父 `op_host/radius.cpp` md5 | `29EEFC9A257EFECCB3A5105D15E35029` |
| 本包 `op_kernel/radius.cpp` | 277376 B, md5 `85540999D93BE48F6A2DE9FE7E3250EE` |
| 本包 `op_host/radius.cpp` | 24977 B, md5 `39E080130EC57C62E4C220F10A59A0A1` |
| 全包体积 | **312423 B**（上限 399360 B，余 86937） |
| 换行 | 5 个文件 CR 全 = 0（LF only） |
| 门禁 | `python -X utf8 -B build/_prefire_check.py ops/radius/v2107-us4-d3mask-tb8 --parent=ops/radius/v2104-combo-c3c6-csr` ==> **RESULT: PASS（可发）**，新增/改动 95 行，0 err / 0 warn |

## 2. 改了什么（逐条到行号；行号 = 本包、`grep -n v2107`）

### 改动 A：`DD == 3` 的解交错 `Gather`×3 -> 常量周期-3 `GatherMask`×3

| 行 | 内容 |
|---|---|
| L2352-L2362 | 掩码落点：`oMSK=166016`（== 现有 `uEnd`，`static_assert(oMSK == uEnd)`）、`MSW=192`、`uEnd2=168320`；`static_assert` 32 B 对齐 / `<= 188*1024` / 恰好 2304 B。**现有 UB 槽一个字节都不移**。 |
| L2388 | `LocalTensor<int32_t> dmsk(TPosition::VECCALC, oMSK, 3u * MSW)` |
| L2394 | `nwt3 = roundup24(ceil(nvu*3/32))`；**平面步长必须是 `nwt3`，不是 `MSW`**（见 §4 的坑 1） |
| L2462-L2495 | 建表：`RadiusBuildDeintMask<3>(dmsk, nwt3)`（复用父包 24 字种子 + 24->48->96->192 倍长，`Adds` 恒落在 96 B 整数倍上，避 v2018 的 ACL 507015） |
| L2497-L2620 | `else if constexpr (DD == 3)`：三次 `GatherMask`（掩码基址 `dmsk[0] / dmsk[nwt3] / dmsk[2*nwt3]`，`{1,1,0,0}`，LSB-first 压实），各跟 `PipeBarrier<PIPE_V>()`；随后 `nvu8=roundup8(nvu)`、`[nvu,nvu8)` 用标量 `SetValue` 填 `GRID_FAR`、`[nvu8,al)` 用 `Duplicate` 填 `GRID_FAR`（**与 DD==2 语义相同**，只多一道 `PIPE_ALL`，见 §4 坑 3） |
| L2447-L2460 | `ixs` 位移表的构建守卫由 `DD != 2` 改成 `DD != 2 && DD != 3`（DD==3 不再付建表；那是随 `Gather`×3 一起退出的死表） |
| L5131 | 入口 `fastOK` 追加 `(tvBy == 1u)` —— 该入口把 y 当单批铺进向量，`by > 1` 时语义不成立（父包里是一条**潜伏**的语义地雷；本包只补门，不改快路内部） |

### 改动 B：host `cap = ceil(m / Tb)` + kernel `Tb` 4 -> 8

| 行 | 内容 |
|---|---|
| host L243-L262 | 仅当 `thinOK`（`SMALL_US==1 && bx==1 && by==1 && n in [64,2048] && k in [1,64] && d in {2,3}`）时 `cap = min(cap, ceil(m/TbH))`，`TbH = clamp(4096 / ceil256(ceil64(n)), 1, 8)`。**只减不增**、`cap >= 1`、`blockDim` 永不被它抬高（不满足 `capT < cap` 就整块跳过） |
| kernel L2608-L2621 | `Tb = min(8, 4096/as)`（父包上限 4）；`float yy0[8], yy1[8], yy2[8]`（父包 `[4]`）。m=75、as=512 时 `Tb=8`、`tl = 8*512 = 4096 = NBB` **恰好装满** |

## 3. 验证（本机能做的全部；含两条**必须读**的门禁盲区）

### 3.1 改动 A 掩码表：逐 bit 穷举 —— **PASS**

`python -X utf8 -B build/v2107_verify/a_mask.py`（纯 Python，不依赖编译器）：
11 个 `nvu`（1/7/8/9/63/64/65/448/1023/1024/2048）× 3 平面 × 全部字 × 全部 32 bit，
断言 ① bit i 选中 <=> i % 3 == p；② 每平面恰被选中 `nvu` 条。
结果：**逐 bit 全等，0 反例**。（n=448 ==> `nwt3=48`；n=2048 ==> `nwt3=192 = MSW` 上限，容量刚好）

### 3.2 改动 A + B 的**真语义**：薄路径逐 token 对拍 —— **PASS**

`python -X utf8 -B build/v2107_verify/quick_sem.py`（1 分钟级）：

| 用例 | bn（判题拓扑） | 反例 token | 薄路径 `ok` | `Σ nq` |
|---|---|---|---|---|
| D=3, n=448, m=75, k=32, fp32 | 40 | **0** | **40/40** | **75 == m** |
| D=3, n=448, m=75, k=32, fp16 | 40 | **0** | **40/40** | **75 == m** |
| D=3, n=448, m=75, k=32, fp32 | 10 | `ok=10/10` | 10/10 | 75 |

即 AGENTS §9 ⑳ 要求的"每核 `ok` 计数 + `Σnq == m`"：**40 核全 `ok=1`**，无一个核回退，
`Σnq = 75 = m`（分区无缝无重叠）。只要有一个核回退，该格收益归零。

### 3.3 `k % 8 != 0` 支：与父包**逐 token 同**（不是本包引入）

`python -X utf8 -B build/v2107_verify/kali_ab.py`，同一驱动、同一用例，只换内核：

| 内核 | k=5 | k=3 |
|---|---|---|
| 父包 v2104 | 560 反例，`ok=0/10` | 336 反例，`ok=0/10` |
| 本包 v2107 | **560 反例，`ok=0/10`** | **336 反例，`ok=0/10`** |

==> 逐字相同 ==> 这 560/336 是**本地驱动的口径问题**（`kAli` 时驱动用未上取整的 `q0/q1` 走厚路径，
与判题机入口的上取整分段不同），**不是改动 A/B 的回归**。真机上 `kAli` 支由
`RadiusSmallDirect` 自己的 `tot8 > 1024 -> false` 兜底，与父包一致。

### 3.4 两道门禁在本血统上**跑不了**（必须披露，别当成"全绿"）

- **`build/_suite_vec.py`（29 例）与 `build/v1032_pc.py` 在本血统上一个二进制都产不出来。**
  冻结区 `build/research/2dtile/shim2dt.h` 缺父系 v2045+ 已在用的 5 个 API：
  `HardEvent::MTE2_S` / `Sort32` / `MrgSort` / `MrgSortSrcList` / `Cast(float <- int32_t)`。
  对照实验 `build/v2107_verify/_probe_compile.py`：**父包 31 条 error、本包同样 31 条、逐条同一个名字**
  ==> 与本包无关，是本地桩落后于内核；但结论是硬的：**这两道门对 v2104 及其后所有包都没有校验力**。
  本节点为此另建私有桩副本 `build/v2107_verify/shim_us4.h`（`mk_shim.py` 生成，**只加不改**；
  冻结区原件 md5 `41EC2A8AB6873300642215E18429B3B1` 未动）。其中 `Cast(int->float)` 是真语义，
  `Sort32` / `MrgSort` 是 **fail-closed** 桩：一被执行就 `fprintf(stderr,"SHIM-UNIMPL")` + `abort()`，
  ==> 任何用例误入排池臂会当场炸而不是静默给错数。
- **`build/research/2dtile/drv.cpp`（冻结）根本不进薄路径**：它调
  `RadiusRunRange<DD,FP16>(a)`，`SMALL_US` 默认 **false** ==> `RadiusSmallDirect` 一次都不执行。
  本包的两处改动全在那个函数里 ==> 用父驱动跑出的任何"全绿"都是**旧路自比旧路**。
  故本目录自带 `drv_us4.cpp`（父驱动整份复制，只改两处调用点 + 加 `US4` 每核统计行）。

## 4. 三个真踩到的坑（留给后来人）

1. **平面步长不是 `MSW`。** `RadiusBuildDeintMask` 把三张表**紧挨着**放在 `p * nwtot`，
   而 `nwtot = nwt3`（n=448 时 48 字，远小于 `MSW=192`）。第一版读 `dmsk[MSW]` / `dmsk[2*MSW]`
   ==> 取到未初始化内存；改成 `dmsk[nwt3]` / `dmsk[2*nwt3]`。`nwt3` 必为 24 的倍数 ==> 96 B 的整数倍 ==> 32 B 对齐。
2. **32 B 写粒度 vs `Adds` 基址**：3 字种子的写法会把 `Adds` 放在 12 B/24 B 偏移上（v2018 的 ACL 507015）。
   本包沿用"24 字种子 + 24->48->96->192 倍长"，所有 `Adds` 基址恒为 96 B 整数倍。
3. **伪 GM 输出必须 64 B 对齐**：`RadiusSmallDirect` 入口有 `(p0 & 31) != 0 -> return false`
   （`p0 = o0 + qs0*kk`）。`std::vector<int64_t>` 只保证 16 B 对齐 ==> 薄路径**每次都被弹回厚路径**，
   而回退后输出仍是对的 ==> 会得出"改了但没变化"或"全绿"的**假读数**。
   本目录 `drv_us4.cpp` 改为手动 64 B 对齐分配后，`ok` 才从 `0/40` 变 `40/40`。

## 5. 本机**证明不了**的事（不许当证据引用）

- **[UNVERIFIED] 性能**：本机无 NPU，一切 µs 读写为零。预期方向：c1/c7（D=3 单批）省掉
  `ixs` 建表（0.798 µs 结构性成本的一部分）与 `Gather`×3 换成 `GatherMask`×3；`Tb` 4->8 让
  `tl` 恰好装满 4096 ==> m=75 时批数 19 -> 10。**反证条件（预登记，取自 DESIGN §4.A/§4.B）**：
  ① c1 或 c7 任一**慢于**父包同夜重交读数 ==> 改动 A 的收益为负，整条回滚；
  ② c3/c4/c5/c6 任一格**退化** ==> 违反"只碰薄路径"的隔离，回滚；
  ③ c2/c8 必须与 c1 **同向**才认账（c2 是窗口计，同码可漂 18%）；
  ④ 若 `ok` 在判题形状上不是"全核 1"（本机是 40/40，但判题机 `bx/by/m` 需现场确认）==> 该格收益归零。
- **本地桩无 32 B 写截断、无 DMA 边界效应、无排序/时序模型** ==> 语义绿只证语义。
- 判题机入口的 `out & 63` / `x & 31` 对齐门本驱动**不镜像**（那是 Process 侧的门，本包未改动），
  故本机读数对这两种真机失败模式无覆盖力。
- 本包**未发炮**，无判题读数 ==> §5 的预登记判据一条都还没有兑现/证伪。

## 6. 复现命令

    python -X utf8 -B build/v2107_verify/mk_shim.py          # 生成私有桩副本（只加不改）
    python -X utf8 -B build/v2107_verify/a_mask.py           # 改动 A 掩码逐 bit 穷举
    python -X utf8 -B build/v2107_verify/quick_sem.py        # 真语义：薄路径逐 token 对拍（bn=40/10）
    python -X utf8 -B build/v2107_verify/kali_ab.py          # k%8!=0：本包 vs 父包 逐 token 同一
    python -X utf8 -B build/v2107_verify/mech.py             # 体积/CR/违禁构造
    python -X utf8 -B build/_prefire_check.py ops/radius/v2107-us4-d3mask-tb8 --parent=ops/radius/v2104-combo-c3c6-csr
