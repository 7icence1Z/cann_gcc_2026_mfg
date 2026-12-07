# `v2267-c4-soa` 施工补丁（已对源码逐字核对锚点，可直接执行）

核对对象：`ops/radius/v2265-c5-postS-ign/op_kernel/radius.cpp`（`343 185 B`，`CRLF=0`）。
下文行号 = 该文件 current 行号；锚点字符串**逐字**取自源码。

## A. 结构体插入点（`RadiusCsrUB<DD>`，L3593–3680）

**锚点**（L3626，唯一）：
```cpp
    static constexpr int spBOff   = (DD == 2) ? 30720 : oSB;   // DD==2 沿用死掉的 cAcc+qAcc
```
**紧随其后插入**（`DD==2` 专用，`DD==3` 不受影响）：

```cpp
    // ===== [v2267 · SOA] `DD==2` S5 四张索引表：全部落在 S5 死区，`pcap`/`ccap` 零变化 =====
    static constexpr int nbS = 8;         // SoA 批宽（8 查询/批）
    static constexpr int asS = 256;       // 槽宽 = `al <= 256` 快路门（c4 实测 1049/1061）
    static constexpr int wS  = nbS * asS; // = 2048 lane
    static constexpr int oRA = 163328;    // pramp[j]=j&255   → `raw`+`halves` 死区 [oRW,oR3)
    static constexpr int oQA = 10240;     // qramp[j]=j>>8    → `cTot`+`qOff` 相邻死区 [10240,20480)
    static constexpr int oJT = 78848;     // ppjT[j]=ppj[j&255]→ `ppz` 死区 [oPZ,oPJ)
    static constexpr int oCA = 40960;     // pcast[j]=(j/64)*256+(j%64) → `hrow` 死区 [40960,46080)
```
**四张 `LocalTensor` 声明**（紧接 `hblk` 之后，L3672 锚点已核）：
```cpp
    LocalTensor<int32_t>  taRamp{TPosition::VECCALC, oRA, (DD == 2) ? wS : 0};
    LocalTensor<int32_t>  taQ  {TPosition::VECCALC, oQA, (DD == 2) ? wS : 0};
    LocalTensor<int32_t>  taJ  {TPosition::VECCALC, oJT, (DD == 2) ? wS : 0};
    LocalTensor<int32_t>  taC  {TPosition::VECCALC, oCA, (DD == 2) ? nbS * 64 : 0};
```
**四条断言**（追加在 L3689 之后）：
```cpp
static_assert(RadiusCsrUB<2>::oRA + RadiusCsrUB<2>::wS * 4 <= RadiusCsrUB<2>::oR3, "v2267 pramp inside raw/halves dead zone");
static_assert(RadiusCsrUB<2>::oQA + RadiusCsrUB<2>::wS * 4 <= 20480, "v2267 qramp inside cTot+qOff dead zone");
static_assert(RadiusCsrUB<2>::oJT + RadiusCsrUB<2>::wS * 4 <= RadiusCsrUB<2>::oPJ, "v2267 ppjT inside ppz dead window");
static_assert(RadiusCsrUB<2>::oCA + RadiusCsrUB<2>::nbS * 64 * 4 <= 46080, "v2267 pcast inside hrow window");
```
**算术核对（已算）**：`163 328 + 8 192 = 171 520 ≤ 172 544` ✓；`10 240 + 8 192 = 18 432 ≤ 20 480` ✓；
`78 848 + 8 192 = 87 040 ≤ 95 232` ✓；`40 960 + 2 048 = 43 008 ≤ 46 080` ✓；
四个基址 ÷32 = `5 104 / 320 / 2 464 / 1 280` **全整数** ⇒ 32 B 对齐 ✓。

## B. 建表代码（每核一次，**必须在 S5 的格循环之前**）

插入位置 = S5 段首、`while (q < qm)` **之前**（该行 L5136；插入前先 `grep -n "while (q < qm)"` 复核一次）。
```cpp
if (DD == 2) {
    // pramp: 先建 256 项，再 3 次倍长复制（256 → 512 → 1024 → 2048）
    for (int32_t i = 0; i < 256; ++i) { taRamp.SetValue((uint32_t)i, (int32_t)(i & 255)); }
    for (int32_t s = 256; s < wS; s <<= 1) { Adds(taRamp[s], taRamp, (int32_t)0, (int32_t)s); }
    for (int32_t i = 0; i < 256; ++i) { taQ.SetValue((uint32_t)i, (int32_t)0); }   // j<256 ⇒ 0
    for (int32_t s = 256; s < wS; s <<= 1) { Adds(taQ[s], taQ, (int32_t)1, (int32_t)s); }
    for (int32_t i = 0; i < nbS * 64; ++i) {
        taC.SetValue((uint32_t)i, (int32_t)((i >> 6) * asS + (i & 63)));
    }
    SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);
}
```
⚠️ `Adds<int32_t>` 是**已证活**的（`v719-tabdouble` 判题 8/8、`FACTS.md` §19.1）；`SetValue` 后用 `S_V` 收口。
⚠️ `taQ` 的倍长必须 `+1`：`Adds(taQ[s], taQ, 1, s)` ⇒ 上半段 = 下半段 + 1 ⇒ 得到 `j>>8`（因为 256 项/段）。

## C. 每格建 `ppjT`（S5 池就绪、`al` 已知之后）

```cpp
if (DD == 2) { Gather(taJ, u.ppj.template ReinterpretCast<int32_t>(), taRamp, (uint32_t)0, (uint32_t)wS); }
```
⚠️ **`Gather` 的偏移表单位 = 字节（`uint32_t` byte offset）**（你第 1 条）⇒ 上式用的是 `taRamp`
（元素值 = `j&255`），若真机先例要求字节偏移，则建表时写 `(i&255)*4`。**动工前必须 grep `v2265` 里现有
`Gather(` 的第三参用法逐字比对**（L1043/L1046/L1113 有 `Gather` 先例，但参数形态是 `rawI`/`pmsk` 张量）。
**若字节口径成立**，`taC` 也必须 ×4：`(i>>6)*asS*4 + (i&63)*4`。

## D. 剩余两步（③ 距离段 / ④ 掩码+压实+`Cast`）

见 `SPEC_2267_soa.md` §2 的 op 表（#4–#15），落点 = 现有 L5153（逐查询 `Adds` 段）与 L5219–L5291
（`CompareScalar`/`GatherMask`/`Cast` 段）。`ignSame` 段（L5196–L5198）只把 `ts*as` 改 `ts*asS`。

## E. 未解风险（动工前必须定死）

1. **`Gather` 偏移单位（字节 vs 元素）** —— 见 §C，**不许猜**，按 `v2265` 真机先例逐字照抄。
2. **`out0`/`out1` 双行**：现有写回只有一行（`hits` → `row64`）。若 `out` 是 `[2, m*k]`，
   `out0` 必须逐槽写 `qi` 或 `-1`（`j == -1` ⇒ `-1`）⇒ **需 1 条 `CompareScalar`/`Select` 造 `out0` 行**
   （`Select(out0, j, qi, j != -1)`），本规格**尚未给它定价**。
3. `al > 256`（12/1 061）、`qn < 8`、`a.k != 64` 三条回退门必须与快路同批存在。
