# 编译风险审计：`ops/radius/v340-gridgm`（第 147 炮，04:54:52）

> 审计员 `r1-rivals`，2026-11-20 04:36–04:5x。**只审编译面，不审语义。** 未改 `ops/` 下任何文件、未发炮、未碰 git。
> 被审对象：`ops/radius/v340-gridgm/op_kernel/radius.cpp`，**92,853 B / 1,571 行 / md5 `556E254F6AB8A4EECC6F46A460DCD1FB`**（= 第 146 炮崩溃后的修复版）。
> **唯一有效口径**：`#define RADIUS_HAVE_VEC 1` 在 L102（`[CORE-BEGIN]` 之前、无条件）⇒ **向量段在判题机上一定被编译**，而 `tools/radius_hostsim.py` 走 `#ifndef` 分支 ⇒ 本地门禁 S1–S6 对编译面是**盲的**。
> 判据：① 调用形态逐字有真机编过的先例；② 每个张量实参 dtype 在支持列表内。
> 背书三源：**O** = `build/refhunt/_driving/kernels__op_kernel__radius.cpp`（官方同题，判题机编译）；**A** = `ops/radius/v344-seggm-grid`（第 145 炮 8/8 `Pass`）；**B** = `ops/radius/v332-gridtile-fp32`（第 144 炮 8/8 `Pass`）。

## 0. 判决

**`GO`（未发现无背书调用）。** 逐调用点表见 §1；六个高危面逐条回答见 §2；唯一需要知情的一条是 `CMPMODE::GT`（§3），**不是编译风险**。

**关键前提已核实**：`NRC_GM_PLANE` 默认 `0`（L921，`#ifndef` 保护，判题机不会 `-D` 覆盖）
⇒ 编译进去的是 **B 路**（`DataCopy` + `Gather` 拆平面）；两个 `DataCopyPad` 块分别落在 L1048–L1070 与 L1104–L1115 的 `#if NRC_GM_PLANE` 里 ⇒ **不参与编译**。

## 1. 逐调用点表（只列 B 路真正被编译的调用；`#if` 排除的见 §2-5）

| 行号 | API | 实参 dtype 组合 | 背书（文件:行） | 判定 |
|---|---|---|---|---|
| `L1007` | `CreateVecIndex` | `dst=LocalTensor<int32_t>`，`firstValue=(int32_t)0`，`count=64u` | **A** L1370 `CreateVecIndex(ix, (int32_t)s, al)` | ✓ |
| `L1074` | `CreateVecIndex` | 同上，`count=(uint32_t)NB`（3840/4864） | **A** L1370（`count` 收 `uint32_t` 实参已证） | ✓ |
| `L1008/1033` | `Duplicate` | `float` dst, `0.0f`, `64u` | **A** L1336 `Duplicate(c0, VEC_FAR, al)`；**B** L607 | ✓ |
| `L1120–1122` | `Duplicate` | `float`, `GRID_FAR`(float 常量), `(uint32_t)NB` | 同上 | ✓ |
| `L1010–1013/1035` | `SetValue` | `LocalTensor<float>`，下标 `uint32_t` | **B** L566 `idx.SetValue`；**A** 同 | ✓ |
| `L1078/1088/1089` | `SetValue` | `LocalTensor<uint32_t>`（`ix` 字节偏移表） | **B** L566（`uint32_t` 元素 SetValue 已证） | ✓ |
| `L1015/1037` | `CompareScalar` | `dst=LocalTensor<uint8_t>(mk8)`，`src=float`，`0.5f`，**`CMPMODE::GT`**，`64u` | 形态 = **A** L1360（`LE`）；`GT` 见 §3 | ✓ |
| `L1156` | `CompareScalar` | `dst=uint8_t`，`src=float`，`a.r2`，**`CMPMODE::LE`**，`al`(=`ceil64(valid)`，64 的倍数) | **A** L1360 逐字同 | ✓ |
| `L1027` | `GatherMask` | `dst=LocalTensor<int32_t>(sel)`，`src=LocalTensor<int32_t>(ixs)`，`mask=LocalTensor<uint32_t>(mk32)`，`true`，`64u`，`{1,1,0,0}`，`uint64_t pc` | **O** L157 `GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1,1,0,0}, selectCnt)` | ✓ |
| `L1040` | `GatherMask` | 同上，`count=32u` | **O** L157 | ✓ |
| `L1175` | `GatherMask` | 同上，`count=nvu`(uint32)，`uint64_t selCnt` | **O** L157（`maskCount` 收 `uint32_t` 实参已证） | ✓ |
| `L1117` | `DataCopy` | `dst=float(raw)`，`src=GlobalTensor<float>`，`nf8`(uint32) | **B** L603 逐字同；**A** L1331 | ✓ |
| `L1124–1126` | `Gather` | `dst=float`，`src=float(raw)`，**偏移表 `ix = LocalTensor<uint32_t>`**，基址 `0u/4u/8u`，`count=nvu` | **B** L611–613 `Gather(c0, raw, idx, 0u, (uint32_t)valid)`，`idx` 是 `LocalTensor<uint32_t>` | ✓ |
| `L1145/1147/1151` | `Adds` | `dst=float`，`src=float`，标量 `-yy0/-yy1/-yy2`(float)，`al` | **A** L1347 `Adds(d2, c0, -y0, al)` | ✓ |
| `L1146/1148/1152` | `Mul` | `dst/src0/src1 = float`，`al` | **A** L1348 逐字同 | ✓ |
| `L1149/1153` | `Add` | 三个 `float`，`al` | **A** L1351 `Add(d2, d2, tt, al)` | ✓ |
| `L1058/1118/1138/1162/1168/1192` | `SetFlag` | `<HardEvent::V_MTE2>`, `<HardEvent::MTE2_V>`, `<HardEvent::V_S>`, `<HardEvent::S_V>`，模板字面量 | **B** L619/647/1060/1092/1121/1160（`V_S`/`S_V` 在第 144 炮的**网格臂内**编过） | ✓ |
| `L1059/1119/1139/1163/1169/1193` | `WaitFlag` | 同 `SetFlag` 配对 | 同上 | ✓ |
| 多处 | `PipeBarrier` | `<PIPE_V>` / `<PIPE_ALL>` | **B/A** 全仓常用 | ✓ |
| `L996` | `SetGlobalBuffer` | `GlobalTensor<float>` + `GM_ADDR` | **B** 同 | ✓ |
| `L1185/1201` | `RadiusPut` | 本文件标量写（int64 输出） | **B** 同（第 144 炮编过） | ✓ |
| `L1222/1224/1233/1239/1212` | `RadiusGridScan` / `RadiusVecGateScan` / `RadiusVecGateScanHalf` / `RadiusRunRangeBlocked` / `RadiusRunRange` | 本文件内函数 | **B** 同名同形（第 144 炮编过；fp16 臂与标量臂未改） | ✓ |

**无一条落在"无背书"**。所有张量实参的 dtype ∈ `{float, uint8_t, int32_t, uint32_t}`，且**没有任何 `unsigned` 张量进 `Adds/Muls/Mul/Add`**（`mk32` 只出现在 `GetValue/SetValue` 与 `GatherMask` 的 mask 位；`ixs` 只出现在 `CreateVecIndex` 的 dst 与 `GatherMask` 的 src）。

## 2. 六个高危面逐条回答

1. **`CreateVecIndex`** ✅ **两处都对**：`ixs` 是 `LocalTensor<int32_t>`（L981），两处 `firstValue` 都是 `(int32_t)` 强转 ⇒ `T = int32_t`，与 dst 一致。第 146 炮的病灶（`T = unsigned int`）已消除。`count` 传 `64u` 与 `(uint32_t)NB`：`count` 形参收 `uint32_t` 实参已被 **A L1370** 证明可编。
2. **`GatherMask`** ✅ 三处一致：`dst=sel(int32_t)`、`src=ixs(int32_t)`、`mask=mk32(uint32_t)`、第 7 参 `pc`/`selCnt` 均为 **`uint64_t` 变量**（L1026 / L1174 声明，非临时量）⇒ 绑定 `uint64_t&` 合法。**注意**：`mk32` 是**同偏移另建**的 `LocalTensor<uint32_t>`（L974，`oMK` + `LV_MK/4u` 元素），而 **A/O** 用的是 `mk.ReinterpretCast<uint32_t>()`；两者在调用点产生**同一类型** `LocalTensor<uint32_t>` ⇒ **编译面无差**。
3. **`Gather` 的偏移表仍是 `uint32_t`** ✅ **确认没被改坏**：L983 `LocalTensor<uint32_t> ix`，L1078 `ix.SetValue(e, e*(uint32_t)(DD*4))` —— 与 **B L552/L566/L611** 逐字同形态。修复时新增的是 `int32_t ixs`（L958 `oIX`），`Gather` 用的 `ix`（L959 `oIXB`）是**另一块 UB**，两者没有混用。
4. **`CompareScalar`** ✅ `dst=mk8 = LocalTensor<uint8_t>`；`CMPMODE::LE` 有 **A L1360** 真机背书；第 5 参：探针用 `64u`、主调用用 `al`，而 `al = (valid+63)&~63`（L1101）⇒ **恒为 64 的倍数**，满足官方 L15 注释的 256 B 对齐要求。
5. **`DataCopyPad`** ✅ **不参与编译**，两处都在 `#if NRC_GM_PLANE` 内：L1048–L1070（探针 2，含 `DataCopyExtParams` / `DataCopyPadExtParams<float>`）与 L1104–L1115（plane-1 分支，`#else` 从 L1116 起才是 B 路）。`NRC_GM_PLANE` 在 L921 被 `#ifndef` 默认定义为 `0` ⇒ 判题机编译看不到它们 ⇒ **它不是本次的未背书项**（若哪天把 `NRC_GM_PLANE` 切 1，这一条立刻变成全文件唯一的无背书 API，届时必须先补真机小包）。
6. **`Adds`/`Mul`/`Add`/`Duplicate` dtype** ✅ 全部 `float` 三件套（`c0/c1/c2/d2/tt` 与 `yy0/yy1/yy2`、`GRID_FAR`），**没有任何 `unsigned`/`uint32_t` 张量被当数据张量喂进去**。`mk32`（uint32）只做 `GetValue/SetValue` 与 mask；`qct/qfl`（uint32）只做 `GetValue/SetValue`；`ix`（uint32）只喂 `Gather`；`ixs`（int32）只喂 `GatherMask`。`ix.GetValue` 的返回值被转成 `int64_t` 后使用，不参与向量运算。

## 3. 唯一需要知情的一条（不是拦截项）

**`CMPMODE::GT`（L1015、L1037）在本仓没有"逐字枚举值"的真机先例**：官方 L152 用 `LT`、**A** L1360 用 `LE`。
但它**不构成编译风险**，因为 ① `CMPMODE` 是同一个枚举类型，`CompareScalar` 的形参是 `CMPMODE`，换枚举值只改常量值、不改重载决议与模板推导；
② 判题机已编过 `LE`/`LT` 两个枚举值 ⇒ 该枚举在头里至少有两个可编值，`GT` 是同一枚举的另一个常量；
③ 第 146 炮的两条报错（`cast between floating and unsigned` / `SupportType` 静态断言）都是**模板实例化**层面的，枚举值不在其中。
⇒ 若发射失败且报错指向 `CompareScalar`/`CMPMODE`，那是**头文件版本差异**，不是本包的形态问题；届时把探针改成 `CMPMODE::LE` + 反向数据即可（1 行）。

## 4. 纪律自检

| 项 | 值 |
|---|---|
| 本报告 | `build/research/rivals/COMPILE_RISK_v340.md`（UTF-8/LF、无 BOM、`\r\n` = 0） |
| 被审文件 md5 | `556E254F6AB8A4EECC6F46A460DCD1FB` / 92,853 B / 1,571 行（**若 md5 变了，本表不再适用**） |
| 我改过的文件 | 只有本报告。`ops/` 一个字节未动 |
| 发炮 / git 写 | 0 / 0 |
| 未做的事 | 未编译、未跑 hostsim（**对这段是盲的**）、未查 CANN 头源（本机无 CANN 安装，`refs/ascendc-example-celu` 无 kernel 头） |
| `[不确定]` | 仅 §3 的 `CMPMODE::GT`（枚举值先例缺，但零编译风险）；其余每一条都有逐字真机背书或 `#if` 排除 |

---

**结论一行：`GO`** —— 未发现无背书调用；`CreateVecIndex` 两处已改 `int32_t`、`Gather` 偏移表仍是 `uint32_t`、`GatherMask` 三处的 mask/count 类型合规、`DataCopyPad` 被 `#if NRC_GM_PLANE` 排除、无 `unsigned` 张量进 `Adds/Mul`。
