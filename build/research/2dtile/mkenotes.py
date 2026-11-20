# -*- coding: utf-8 -*-
"""生成 v347-densefp16 / v346-gridfp16 的 NOTES.md（内容集中在此，避免 PowerShell 转义）。"""
import io
import hashlib
import os

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')


def md5(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest().upper()


HEAD = '''# {title}

> **一句话**：把 `{base}` 的**稠密扫/网格扫**里「每块只载入一次 → 5 趟向量 → `CompareScalar`+`GatherMask` 零标量复核」这条流水
> 搬到 **fp16 臂**上：`DataCopy` 按 half 搬（32 B = 16 个 half），块内**一次 `Cast(CAST_NONE)`** 铺成 fp32 平面，
> 之后 `Adds/Mul/Adds/Mul/Add` + `CompareScalar` + `GatherMask` **与 fp32 版逐字节同口径**。
> 本包只替换「载入 + 平面拆分」这一层；探针、清位、写下标这些**防御**全部原样照抄基底。

| 项 | 值 |
|---|---|
| 基底 | `ops/radius/{base}`（kernel `{basebytes}` B，md5 `{basemd5}`） |
| 本包 kernel | **{kb} B，md5 `{kmd5}`，{lines} 行，crlf 0** |
| 新增 | `{newname}`{extra_new} |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | **与基底逐字节相同**（md5 见 §8） |
| 伪 UB 峰值（按源码算术核算） | DD=2 **{u2} B（{p2} %）** / DD=3 **{u3} B（{p3} %）**（预算 196608 B） |
| 本地对拍 | 24 条 fp16 用例 × 2 组对照，**反例 0**（LSB 位序 / MSB 位序 / 强制逃生口 三种跑法全绿） |
| 是否发过炮 | **没有**（本包只到门禁，未发射） |

---

## 1. 先说清楚仪器边界：**hostsim 门禁对本包是盲的**

**`op_kernel/radius.cpp` 的 `#define RADIUS_HAVE_VEC 1` 位于 `[CORE-BEGIN]` 之前，而 `tools/radius_hostsim.py`
的 `extract_core()` 只抽取 `[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ 整个向量段（含本包新函数）在 hostsim 里被预处理掉
⇒ `pre_submit.py` 的 S4/S6 对本包改动没有任何裁决力。**

实测复核（python -B -c "import radius_hostsim as H; H.extract_core(...)"）：抽出的正文里
有 #ifdef RADIUS_HAVE_VEC 但**没有 #define**（那句在 [CORE-BEGIN] 之前）⇒ 整段向量代码在 hostsim 里被预处理掉，
连基底的 RadiusVecGateScanHalf 一起消失 ⇒ **hostsim 只跑标量臂**。门禁两包实测读数也因此与没有改动逐字相同：
S6 仍是 wrap-attr-global-scan-beyondclamp、S4 仍是 64/519。

所以本包自带一个**伪 UB 整文件对拍**仪器（沿用 v338 `segm.py` 的思路，改成"整文件 + 四列"）：

```bash
python -B build/research/2dtile/denseH.py          # 主矩阵（LSB 位序，桩默认）
python -B build/research/2dtile/denseH.py --msb    # 同一矩阵，掩码位序翻成 MSB-first（测 31 位清位的两支）
python -B build/research/2dtile/denseH.py --bail   # 在真活开始前钉 return false，验逃生口与基线逐字节相同
```

**反例合计 = 0**（三种跑法各 0）。日志：
`build/research/2dtile/denseH_lsb.log` / `denseH_msb.log` / `denseH_bail.log`。

对拍口径（四列，都是**整文件**编译：`extract_core` + 桩 + 驱动）：

| 列 | 包 | 角色 |
|---|---|---|
| col0 | `ops/radius/v347-densefp16` | fp16 稠密扫（被测） |
| col1 | `ops/radius/v340-gridgm` | 同输入的 fp16 门控全扫臂（= 本包逃生后走的那条路，witness） |
| col2 | `ops/radius/v346-gridfp16` | fp16 网格扫 |
| col3 | `ops/radius/v344-seggm-grid` | col2 的 witness |

- col0 vs col1、col2 vs col3 都要求输出**逐字节相同**（比的是 `m*K*2` 个 int64，与整包其它语义无关）；
- 编译带 **`-ffp-contract=off`**，与 AIV 不融合 FMA 的语义对齐（否则 g++ 会合成 FMA 制造假分岔）；
- **"新路真的跑过"的硬证据**：桩内三个只读计数器 —— `cmp`（`CompareScalar` 调用数）、`gmsk`（`GatherMask` 调用数）、
  `dc`（GM→UB 元素数）。两个 witness 的 `cmp/gmsk` **恒为 0**（门控臂不用这两个原语），
  所以被测列的 `cmp>0` 就是"新函数确实执行了"的证据；网格列不用 `CompareScalar`，改用 `dc` 与 witness 的差异来证。

---

## 2. 改了什么（一处入口 + 一个镜像函数）

基线 `{base}` 的入口次序是：

```
RadiusRunRange<DD, FP16>
  ├─ fp32 网格门  → {srcfp32}          （原样保留）
  ├─ fp16 门      → RadiusVecGateScanHalf<DD>   （原样保留，作为逃生口）
  └─ 标量臂
```

本包只把 **fp16 门**改成"先试新函数，失败再退回门控臂"：

```cpp
// [v{num}] fp16 臂：把 fp32 侧的"每块载入一次 + 5 趟向量"搬到 fp16
if (FP16 && !a.seg && a.n >= {thresh}) {{
    if ({newname}<DD>(a, qs0, qs1, a0, b0, a1, b1)) {{ return; }}
}}
if (FP16 && !a.seg && a.n >= 256) {{ RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); return; }}
```

**新增函数 `{newname}<DD>` = 基底 `{srcfn}<DD>` 的逐行镜像**，只动「载入 + 平面拆分」：

| 位置 | 基底（fp32） | 本包（fp16） |
|---|---|---|
{tab_chunk}
| 一次载入 | `DataCopy(raw, gx[nbase*DD], nf8)`，`nf8=((valid*DD)+7)&~7`（8 个 float = 32 B） | `DataCopy(rawH, gxh[nbase*DD], nf16)`，**`nf16=((valid*DD)+15)&~15`**（16 个 half = 32 B） |
| 铺平面 | 载进来就是 fp32 平面 | **`Cast(raw, rawH, RoundMode::CAST_NONE, NB*DD)` 一次**（`f16→f32` 精确、无舍入） |
| 其余 | 指针表 / 探针 / 分块循环 / 5 趟向量 / `CompareScalar` / 31 位清位 / `GatherMask` / 写下标 / 空槽 | **逐字不动** |

`castN = NB*DD` 必然是 64 的倍数（`NB` 是 16 的倍数、`DD∈{{2,3}}` ⇒ `NB*DD` 是 64 的倍数），
所以一次 `Cast` 覆盖整块、不留尾巴；`NRC_GM_PLANE` 仍取 0，所以不需要 `DataCopyPad`（本桩与真机都不必）。

### 2.1 三条 `v340` 防御是**照抄**，不是重写

1. **探针 1（掩码位序 + `maskCount` 口径，v340 `L1043–1084` 原样）**：先用 4 个稀疏指纹 `{{0,1,32,33}}` 判 LSB-first
   （`w0 == 0x3u`）还是 MSB-first（`w0 == 0xC0000000u`），**判不出来就 `return false`**；再用第 40 个元素 + 计数 32
   复核 `maskCount` 口径（`pc != 0u` ⇒ `return false`）。本包用 `--msb` 跑法把桩切成 MSB-first，两支都被覆盖。
2. **31 位掩码清位**：`ignSame` 时按 `gLsb` 分两支清位 —— 与 fp32 版**同一段代码**，`h15`（`same=true` 且 `ign` 生效）
   在 LSB / MSB 两种桩下都与 witness 一致。
3. {defense3}

---

## 3. 门限 `{thresh}` 的来历

- 基底 fp16 门控臂的门是 `n >= 256`（`VEC_CH = 1024` 分块，**每条查询都扫全部点**）；
- 新函数的收益来自「**每块只载入一次**、5 趟向量摊到整块」，块内点数太少就摊不薄 ⇒ 门限必须 ≥ 一个块宽量级；
- 取 **`{thresh}`**：对 `c3`（2045.567 µs）、`c7`（59.044 µs）这两个已知 fp16 格都远超此门；
  而 `n < {thresh}` 的 fp16 用例**完全不受影响**（仍走基底门控臂，构造性 no-op）。
- 下探留给下一炮：**{thresh} → {half} → 256**（每次只动一行常量，单变量）。

---

## 4. 预登记（出手即判，写完不改）

**主靶 `c3`**（fp16 臂，第 145 炮实测 **2045.567 µs / 37.98×**）：

| 区间 | 判定 | 说明 |
|---|---|---|
| **≤ 600 µs（≥ 3.4×）** | **成功** | fp16 把 MTE2 字节数减半 + 块内摊薄兑现（参照：fp32 网格桶在 c4/c5 上拿到 5.0×） |
| 600–1400 µs（1.5×–3.4×） | 部分兑现 | 载入不再是瓶颈，剩下的是 5 趟向量 + `Cast` 的 VEC 时间 |
| **≥ 1900 µs（< 1.08×）** | **门限未命中** | 按序排查：① `c3` 的 `n < {thresh}`；② `c3` 其实是 `seg`（`bx>1`）；③ 新函数跑了但 `Cast`/`GatherMask` 单价高于预期 |

**副靶 `c7`**（fp16 臂，59.044 µs / 8.31×）：预登记 **≤ 50 µs 算兑现**；若变慢 **> 15 %** 按回滚处理。

**回滚规则（硬）**：`c1/c2/c4/c5/c6/c8` 任一格相对第 145 炮**变化 > 15 % ⇒ 立即回滚**并把读数报给 lead。
（本包理论上碰不到这六格：`c1/c2` 走标量 + 门控、`c4/c5/c6` 走 fp32 网格、`c8` 是小 seg；但"理论上"不算证据，必须实测。）

**归因前提**：`c3` 若落在"门限未命中"区间，**先看 `c3` 的 `n`** —— 若 `n ≤ {thresh}` 那是构造性 no-op，不是否定机制。

---

## 5. 伪 UB 峰值（**按源码算术核算**，不是拍脑袋）

`python -B build/research/2dtile/ubcalc.py`：它把函数体里
`const uint32_t oXXX = cur; cur = ((cur + <expr> + <A>u) & ~<M>u);` 这些行**原样抽出来**，
代入 `NB/DD/QM/NS/NC` 的编译期取值重算一遍。同一脚本也算基底：
v340 = **145152 / 148992 B**，与 v340 自己注释里的 73.8 % / 75.8 % **一字不差** ⇒ 这台小计算器口径正确。

| 包 / 函数 | DD | 块宽 NB | `ubEnd` | 占 196608 |
|---|---|---|---|---|
| **本包 `{newname}`** | 2 | {newnb2} | **{u2} B** | **{p2} %** |
| **本包 `{newname}`** | 3 | {newnb3} | **{u3} B** | **{p3} %** |
| v340 `RadiusGridScan`（fp32 稠密） | 2 / 3 | 4864 / 3840 | 145152 / 148992 | 73.8 / 75.8 % |
| v344 `RadiusGridScan`（fp32 网格） | 2 / 3 | 2048 | 92096 / 108064 | 46.8 / 55.0 % |

- {ubnote}
- 峰值 {p2} % / {p3} % 仍在函数自带的 `if (ubEnd > (188u * 1024u)) return false;` 之下，也远低于 196608 B 的物理上限。

---

## 6. 本地对拍矩阵（24 条 fp16 用例）

跑法 `python -B build/research/2dtile/denseH.py`。列含义：`cmp0/gmsk0` = 被测列的 `CompareScalar`/`GatherMask` 调用数
（>0 = "新路真的跑了"）；`dc0/dc2/dc1` = GM→UB **元素数**（列间差异 = 走了不同实现；相等 = 该列退回了门控臂）。
两个判定列全部 `OK`，**反例合计 0**。

```
{block}
```

逐条要点（都能在日志里对上）：

- **门限两侧**：`h01`(n=256)、`h02`(n=1023) ⇒ `cmp0=0` 且与 witness 逐字节相同 = **构造性 no-op**（门没进）；
  `h03`(1024)、`h04`(1025) ⇒ `cmp0=10`（门进了）且仍与 witness 相同 = **进了也不改答案**；
- **块边界**：2048 / 2049 / 4096 / 4097 / 8192(d3) / 8193(d3) —— 覆盖 1 块、整块、整块+1、多块；
- **语义格**：`h13` 整段无命中、`h14` 同点集但 `same=false`、`h15` `same=true` 且 `ign` 生效（31 位清位真被走到）、
  `h16` `r=0`（整段空槽 `(-1,-1)`）、`h17` `K=1`、`h18` `K=32,d3`、`h19` `m=1`、`h20` 大 r 顶满 K、`h21/h22` 尾块被顶开、
  `h23` `n=65537`、`h24` `n=2049,d3,K=4`；
- **多核切分**：`h07/h11/h13/h23` 在 `bn=3`（q 区间子集）下再跑一遍，全 `OK`；
- **逃生口**：`--bail` 把 `return false;` 钉在真活之前 ⇒ 输出与 witness **逐字节相同**、`cmp=0`
  ⇒ "新函数返回 false 时一定完整退回门控臂、不会半途改状态"。
- **位序两支**：`--msb`（掩码位序 MSB-first）与默认 LSB-first 的结果**逐行一致**（两份日志可 diff）。

---

## 7. 这个包**没有**验证什么（写清楚，别当已知量）

1. **真机 `DataCopy` 的 32 B 粒度 / 对齐**：桩不检查对齐。本包按 16 个 half（= 32 B）取整 `nf16`，
   理论上满足 32 B 粒度，**但没有真机证据**；若真机 `ac507035`，第一嫌疑在 `DataCopy(rawH, gxh + nbase*DD, nf16)` 的基址。
2. **`Cast` fp16→fp32 的吞吐**：桩里是一趟纯循环。真机上它是**多出来的一趟整块 VEC**，
   本包的时间模型完全建立在"这一趟比省下的 MTE2 便宜"上 —— **未测**。
3. **`c3` / `c7` 的真实形状**：`n`、`m`、`K`、`d` 全未知。已知的只有"`c3` 对 fp16 臂的加入有反应"
   （⇒ `!seg` 且 `n >= 256`），所以 `n >= {thresh}` 这一条对 `c3` 是**推断**，不是实测。
4. **`bf16`**：本算子只声明 fp16/fp32，本包不处理 bf16。
5. **极端多核切分**（`bn` 很大、q 区间只剩 1–2 个查询）：只跑了 `bn=1` / `bn=3`。
6. **真机 UB 峰值**：{ubnote2}

---

## 8. 复现命令与指纹

```bash
# 生成（幂等；从基底逐行镜像，锚点单次命中断言）
python -B build/research/2dtile/mk34x.py both

# 静态门禁（S4/S6 对向量段无裁决力，见 §1；本包实测 RESULT: PASS，日志见下行）
python -B tools/pre_submit.py ops/radius/{pkg} --base ops/radius/{base}
#   ⇒ build/research/2dtile/_presub{num}.txt：S1/S2/S3/S4/S6 全 OK，RESULT: PASS

# 伪 UB 整文件对拍（三种跑法）
python -B build/research/2dtile/denseH.py
python -B build/research/2dtile/denseH.py --msb
python -B build/research/2dtile/denseH.py --bail

# UB 峰值核算
python -B build/research/2dtile/ubcalc.py
```

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | `{kmd5}` | {kb} |
| `op_host/radius.cpp` | `{hhost}` | {bh} |
| `op_kernel/radius_tiling.h` | `{htil}` | {bt} |
| `op_kernel/tiling_key_radius.h` | `{htk}` | {bk} |

后三个与基底**逐字节相同**（上表 md5 = 双方共同 md5）。

---

## 9. 与兄弟包的关系（两个基底只能活一个）

本包与 `ops/radius/{sib}` 是**同一机制的两个基底版本**：第 146 炮哪个基底胜出就发它对应的 fp16 包，另一个归档。
两者**不要一起发**。

实测差异（同一 24 条用例）：

- **`v347-densefp16` 的 fp16 臂没有逃生口**：`n>=1024` 的 22 条用例里 `cmp>0` 的比例是 **22/22 = 100 %** ⇒ 收益"收得住"；
- **`v346-gridfp16` 有 10 条**因网格自身的摊薄查 / UB 逃生口退回门控臂（`dc` 与 witness 相同）⇒ 对那些形状它等于没改；
- 反过来，网格在"**少查询 + 巨量点**"时更省（只读必要的格子）。若 `c3` 是这个形状，`v346` 可能更快。

⇒ **两个都备好，让第 146 炮的读数来裁。**

---

## 10. 未决 / 下一步

- [ ] 第 146 炮（`v340-gridgm`）读数出来后：`v340` 胜 ⇒ 发本包；`v344` 胜 ⇒ 发 `ops/radius/v346-gridfp16`；
- [ ] 门限二分：`{thresh} → {half} → 256`（一次一行常量，单变量）；
- [ ] 若 `c3` 落在"门限未命中"区间：先测 `c3` 的 `n`，再决定是下探门限还是换机制；
- [ ] 若真机 `ac507035`：先查 §7.1 的 `DataCopy` 基址对齐。
'''


SEC11 = {}

SEC11['v347-densefp16'] = '''
---

## 11. 第 146 炮之后的 dtype 合法性审计（**本轮最值钱的一张表**）

### 11.1 病灶一句话

`CreateVecIndex` 是 `template<typename T> CreateVecIndex(const LocalTensor<T>& dst, const T& firstValue, int32_t count)`，
**`T` 从 `firstValue` 推，不从 `dst` 推**。基底的 `CreateVecIndex(ix, (uint32_t)0u, 64u)`（`ix` 是
`LocalTensor<uint32_t>`）⇒ `T = unsigned int` ⇒ 真机两条错：
① `kernel_operator_vec_createvecindex_impl.h:37:44: cast between floating and unsigned integer variable is not allowed in aicore function`；
② `kernel_operator_vec_binary_scalar_impl.h:32:5: static assertion failed 'SupportType<unsigned int, half, float, short, int>()'`（`Adds` 没有 unsigned 版）。

**纪律：AICore 上 `unsigned` 既不进 `Adds/Muls/Duplicate` 的 `SupportType`，也不许与浮点互相 cast。**
索引张量一律 `int32_t`；`Gather` 的偏移表保持 `uint32_t`；**这两件事不能共用一张表**。

### 11.2 本轮改了什么（**每处 ×2**：fp16 副本 + 从基底继承的 fp32 副本，两份都被编译）

| # | 原（第 146 炮的真机错误形态） | 改后 | 先例（本仓真机编过的那一版） |
|---|---|---|---|
| 1 | `LocalTensor<uint32_t> ix(oIX, NB)` 兼做索引表 | `ix`（uint32，给 `Gather`）+ **另开 `ixs`（int32，给 `CreateVecIndex`/`GatherMask`）** | `v344-seggm-grid` L1421 `LocalTensor<uint32_t> idx(...)` 与 L1428 `LocalTensor<int32_t> ix(...)` **两张表并存** |
| 2 | `CreateVecIndex(ix, (uint32_t)0u, 64u)` | `CreateVecIndex(ixs, (int32_t)0, 64u)` | `v344` L1370 `CreateVecIndex(ix, (int32_t)s, al)`；官方 265 行 L156 |
| 3 | `CreateVecIndex(ix, (uint32_t)0u, (uint32_t)NB)` | `CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB)` | 同上 |
| 4 | `GatherMask(sel, ix, mk32, ...)`，`sel` 是 uint32 | `GatherMask(sel, ixs, mk32, ...)`，`sel` 改成 `LocalTensor<int32_t>` | `v344` L1373 `GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv)`（dst==src==int32，第 7 参 `uint64_t` 变量） |
| 5 | 读回判据 `sel.GetValue(k) != Nu` | `!= N`（`sel` 已是 int32，`Nu` 是 `uint32_t` 常量） | 同型见 `v344` L1384 `ix.GetValue((uint32_t)t)` |
| 6 | 建表只写 `ix` | 同一个循环里**再写一条** `ixs.SetValue(e, (int32_t)(e*(uint32_t)(DD*4)))`（每核一次，不在块循环里） | 循环 + `SetValue` 是标量语义，无 dtype 限制 |

`ReinterpretCast` 本仓确有真机先例（`v344` L1373 把 uint8 掩码转 uint32），但 **`uint32_t → int32_t` 这个具体实例没有逐字先例**
⇒ 按"宁可加一张表"改成独立张量，`grep -c 'ix.ReinterpretCast'` = **0**。代价 +`NB*4` B UB（峰值见 §5，仍 ≤ 83.7 %）。

### 11.3 调用点 × dtype × 背书来源（逐处列表）

| 调用点（行号见 §8 的 md5 快照） | 参数 dtype | 背书来源 | 判定 |
|---|---|---|---|
| `DataCopy(rawH, gxh[(uint32_t)(nbase*DD)], nf16)` | dst `LocalTensor<half>`；src `__gm__ half*`；`nf16` 是 16 的倍数（32 B） | `v344` L786 同形；32 B 写粒度纪律 §4.1 | ✅ |
| `Cast(raw, rawH, RoundMode::CAST_NONE, (uint32_t)(NB*DD))` | dst float ← src half，`CAST_NONE` | `v344` L789 真机编过；`refs/ascendc-example-celu/` 同款 half→float | ✅ |
| `Duplicate(c0/c1/c2, GRID_FAR, NB)` | float + float 标量 | `v344` 同形 | ✅ |
| `Adds / Muls / Maxs / Mins / Add / Mul` | float + float 标量（**无 uint 形参、无 half 别名**） | `v344`；`SupportType` 允许 float | ✅ |
| `Gather(c0/c1/c2, raw, ix, 0u / 4u / 8u, nvu)` | dst/src float，偏移表 `LocalTensor<uint32_t>` | `v344` L799-801 真机编过 | ✅ |
| `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)` | mk `uint8_t`，d2 float，标量 float，`al` 64 的倍数 | `v344` L1360 真机编过 | ✅ |
| **`CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u)`（本包 4 处：两个副本各 2 处：`RadiusDenseScanHalf` 的探针 2 处 + 继承的 fp32 `RadiusGridScan` 探针 2 处）** | mk `uint8_t`，d2 float，标量 float | **`CMPMODE::GT` 本仓零先例**（全仓只有 v347 这 4 处 + `v340-gridgm` 修复版 2 处，都是我们自己写的）。逐字先例只有 `LE`（`v344` L1360）与 `LT`（官方 L152） | ⚠️ **待第 147 炮背书**，见 §11.4 |
| `CreateVecIndex(ixs, (int32_t)0, 64u)` / `(int32_t)0, (uint32_t)NB` | `LocalTensor<int32_t>` + `int32_t` | `v344` L1370 真机编过 | ✅ |
| `GatherMask(sel, ixs, mk32, true, 64u/32u/nvu, {1,1,0,0}, pc/selCnt)` | dst/src **int32**，mask `LocalTensor<uint32_t>`，第 7 参 `uint64_t` 变量 | `v344` L1373 真机编过 | ✅ |
| `ix.SetValue(e, e*(uint32_t)(DD*4))` / `ixs.SetValue(e, (int32_t)...)` | 标量写，`uint32_t` 下标 | `v344` L1430 同形 | ✅ |
| `sel.GetValue((uint32_t)t)` | 标量读，`uint32_t` 下标 | `v344` L1384 同形 | ✅ |
| `RadiusHalf2Float(yh[0])` | 标量 half→float 解码 | `v344` L148 同函数原样 | ✅ |
| `ReinterpretCast<uint32_t>`（`mk32`） | uint8 掩码 → uint32 掩码 | `v344` L1373 `.ReinterpretCast<uint32_t>()` | ✅ |

**反例数 = 0**（无一处保留"unsigned 进 `CreateVecIndex`/`Adds`/`Muls`/`Duplicate`"或"无背书签名"）。

### 11.4 `CMPMODE::GT` 的处置（唯一未决项）

- 第 147 炮 = g5 的 `v340-gridgm` 修复版（md5 `556E254F6AB8A4EECC6F46A460DCD1FB`，04:54:52），它的探针里也有 `CMPMODE::GT`。
  **它编过 ⇒ `GT` 由真机背书，本包 4 处原样保留；它若报枚举/编译错 ⇒ 立刻换成只用真机背书原语的形式**：
  `Muls(d2, d2, -1.0f, cnt); PipeBarrier<PIPE_V>(); CompareScalar(mk8, d2, -0.5f, CMPMODE::LE, cnt);`
  （`d2 ∈ {0.0, 1.0}` ⇒ `-1.0 ≤ -0.5` 选中、`-0.0 ≤ -0.5` 不选，掩码逐位相同；`Muls`+`LE` 两者都有真机先例）。
- **本包不承担"替 GT 冒险"的职责**：第 147 炮先编，结果出来再定。

**为什么第 147 炮的编译结果能**直接**迁移到本包这 4 处 `GT`**：`build/research/2dtile/cmp340.py` 把本包
**继承的 fp32 `RadiusGridScan`** 与 g5 已修好的 `v340-gridgm` 同名函数逐行对齐（222 行 vs 221 行，
**212 行逐字相同 = 95.5 %**），关键行**全部逐字相同**：
`CreateVecIndex` 2 条 ✓、`GatherMask` 3 条 ✓、**`CompareScalar` 3 条（含 2 条 `GT`）** ✓、`Gather` 3 条 ✓。
剩下的差异只有三处，都与 dtype 无关：① UB 槽名（我方 `oIXS` / g5 `oIXB`）；② g5 把字节偏移表包进了
`#if !NRC_GM_PLANE`（我方两条都在 `#if` 外，plane 死代码多占 `NB*4` B）；③ `sel.GetValue(..) != 0u` 与 `!= 0`
这类字面量写法。⇒ **147 编过 = 我这边同一段文本编过**，不需要为 `GT` 再赌一次。

### 11.5 伪桩已按真机收紧（**桩能编过 ≠ 真机能编过**）

`build/research/2dtile/shim2dt.h` 加了两条 `static_assert`（`ShimIdxTensorOk<T>` ⇒ 只放 `int32_t`）。
**原文照抄下面这段**（`[146]` 前缀是给下一位接手的人看的，别改）：

```cpp
template <typename A, typename B> struct ShimSameType { static const bool value = false; };
template <typename A> struct ShimSameType<A, A> { static const bool value = true; };
template <typename T> struct ShimIdxTensorOk { static const bool value = ShimSameType<T, int32_t>::value; };

// GatherMask：落点与索引张量同型，且只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] GatherMask 的落点/索引张量必须是 int32_t（真机形态 v344:1373；"
                  "uint32_t/unsigned 在 AICore 上禁止，见 AGENTS.md 第 146 炮纪律）");
#endif

// CreateVecIndex：T 从 firstValue 推，只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t（v344:1370 / 官方 L156）。"
                  "传 (uint32_t)0u 会变成 T = unsigned ⇒ AICore 禁 unsigned↔float 转换 + Adds 静态断言。");
#endif
```

`SHIM_LOOSE_IDX` 是唯一的逃生口，只留给"故意复现第 146 炮"的对照列（`denseH.py` 的 witness 列），
**任何交付包都不许定义它**。
`GatherMask` 的 `T`、`CreateVecIndex` 的 `T`。**负例验证**（`_negtest.cpp`）：
`CreateVecIndex(LocalTensor<uint32_t>, (uint32_t)0u, 64u)` ⇒
`error: static assertion failed: [146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t`。
⇒ 第 146 炮那种形态**现在本地也编不过了**（以前桩是模板，`unsigned` 照收 ⇒ 假绿）。

### 11.6 读数预期 / 读法（S5 口径）

- **预期**：第 146 炮的 `Compile Error` 在本包不再出现（`GT` 由第 147 炮背书后即全链合法）；性能上 `c3` 应从 2042.967 µs 往 600 µs 量级走（≥3.4×）。
- **读法**：只看 `c3` 的 µs 与 `t/tbest`；`c1/c2/c4/c5/c6/c8` 任一格移动 > 15 % 即回滚（本轮只改 dtype 合法性，不该动性能）。

### 11.7 编译面清单（`opinv.py` 逐函数扫出来的**全部**调用名，不是抽样）

`RadiusDenseScanHalf<DD>`（245 行，v347 新增）里**真正会被编译**的调用只有：
`DataCopy`(1) `Cast`(1) `CreateVecIndex`(2) `GatherMask`(3) `Gather`(3) `CompareScalar`(3 = GT×2 + LE×1)
`Duplicate`(6) `Adds`(3) `Muls`(3) `Maxs/Mins`(0，本函数不用) `Mul`(3) `Add`(2) `SetValue`/`GetValue`
`RadiusHalf2Float` `RadiusPut` `SetGlobalBuffer`，**外加 `ixs`/`ix`/`sel` 三张表**；`uint16_t` 只出现在
`__gm__ half*` 指针类型上（3 处），`unsigned` 出现 **0 次**。

⚠️ **`DataCopyPad` 在本函数里有 3 处（L1116–1118），但整段探针 2 在 `#if NRC_GM_PLANE`（= `#define NRC_GM_PLANE 0`，L970–972）里面
⇒ 预处理阶段就被删掉，真机根本不会看到它**。这是本轮唯一"看起来危险、实际不进编译"的表面。
（同理继承的 fp32 副本 L1365–1367 也在这条 `#if` 后面。）

**判据**：`grep -n 'NRC_GM_PLANE' op_kernel/radius.cpp` ⇒ `#define NRC_GM_PLANE 0`；`#if NRC_GM_PLANE` 把
L981–985 / L1109–1131 / L1134–1142 三段挡住。⇒ 若将来有人把 `NRC_GM_PLANE` 打开，那 3 处 `DataCopyPad`
**必须先上真机验一次**（`blockLen = 4 B` 的 strided 形态在本仓**没有任何真机先例**）。
'''

SEC11['v346-gridfp16'] = '''
---

## 11. 第 146 炮之后的 dtype 合法性审计（**本轮最值钱的一张表**）

### 11.1 结论：**本包对第 146 炮那一类缺陷是"零命中"**

基底 `v340-gridgm` 在 `RadiusGridScan` 里用 `CreateVecIndex(ix, (uint32_t)0u, 64u)`（`T` 从 `firstValue` 推 ⇒
`T = unsigned`）触发了真机 `Compile Error`；**本包的新函数 `RadiusGridScanHalf<DD>` 里没有 `CreateVecIndex`、
没有 `GatherMask`、没有 `CompareScalar`**，只有 `DataCopy`/`Cast`/`Gather`/`Duplicate`/`Adds`/`Muls`/`Maxs`/`Mins`，
全部是 float/half + float 标量 ⇒ 同一病灶**结构性不存在**。
证据：对 `op_kernel/radius.cpp` 跑字节级补丁脚本 `fixsig.py`（锚点计数断言）⇒ **命中 0 处，md5 不变**（`759B3831…`）。

基底里 `CreateVecIndex`/`GatherMask` 的真机形态只剩 `RadiusVecSegBlk`（`v344` L1665/1714/1717/1772），
本来就已是 `int32_t` 索引表 —— 逐字来自 `v344` 的真机编过版本。

### 11.2 调用点 × dtype × 背书来源

| 调用点 | 参数 dtype | 背书来源 | 判定 |
|---|---|---|---|
| `DataCopy(rawH, gxh[(uint32_t)(nbase*DD)], nf16)` | dst `LocalTensor<half>`；`nf16` 为 16 的倍数 | `v344` L786；32 B 粒度纪律 | ✅ |
| `Cast(raw, rawH, RoundMode::CAST_NONE, (uint32_t)(NB*DD))` | float ← half，`CAST_NONE` | `v344` L789 | ✅ |
| `Gather(c0/c1/c2, raw, bidx, 0u/4u/8u, nvu)` | 偏移表 `LocalTensor<uint32_t>`（`bidx`，字面量填充） | `v344` L799-801 | ✅ |
| `Duplicate / Adds / Muls / Maxs / Mins / Add` | float + float 标量 | `v344` | ✅ |
| `CompareScalar(..., CMPMODE::LE, ...)`（`RadiusVecSegBlk`，继承） | uint8 掩码 + float | `v344` L1360 | ✅ |
| `CreateVecIndex(ix, (int32_t)s, al)` / `GatherMask(ix, ix, ...)`（`RadiusVecSegBlk`，继承） | **int32** | `v344` L1370 / L1373 | ✅ |
| `RadiusHalf2Float`、`SetValue/GetValue` | 标量 | `v344` L148 / L1384 | ✅ |

**反例数 = 0**；`ReinterpretCast` 使用 0 处；`CMPMODE::GT` 使用 **0 处**（本包连这一项风险都没有）。

### 11.3 伪桩收紧与负例

`build/research/2dtile/shim2dt.h` 已给 `GatherMask`/`CreateVecIndex` 加 `static_assert`（只放 `int32_t`），
负例 `_negtest.cpp` 实测被拦（`[146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t`）。
本包对新断言**仍然全绿** ⇒ 它的调用面确实干净。

**原文照抄下面这段**（`[146]` 前缀是给下一位接手的人看的，别改）：

```cpp
template <typename A, typename B> struct ShimSameType { static const bool value = false; };
template <typename A> struct ShimSameType<A, A> { static const bool value = true; };
template <typename T> struct ShimIdxTensorOk { static const bool value = ShimSameType<T, int32_t>::value; };

// GatherMask：落点与索引张量同型，且只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] GatherMask 的落点/索引张量必须是 int32_t（真机形态 v344:1373；"
                  "uint32_t/unsigned 在 AICore 上禁止，见 AGENTS.md 第 146 炮纪律）");
#endif

// CreateVecIndex：T 从 firstValue 推，只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t（v344:1370 / 官方 L156）。"
                  "传 (uint32_t)0u 会变成 T = unsigned ⇒ AICore 禁 unsigned↔float 转换 + Adds 静态断言。");
#endif
```

`SHIM_LOOSE_IDX` 是唯一逃生口，只给"故意复现第 146 炮"的对照列用，**交付包一律不许定义**。

### 11.4 读数预期 / 读法（S5 口径）

- **预期**：本包**不会**因第 146 炮那类缺陷编译失败（结构上无该调用）；`c3` 应由 2042.967 µs 向 600 µs 量级走。
- **读法**：只看 `c3` 的 µs 与 `t/tbest`；`c1/c2/c4/c5/c6/c8` 任一格移动 > 15 % 即回滚。
  ⚠️ 本包网格有逃生口（24 条里 10 条退回门控臂）⇒ 若 `c3` 是"少查询 + 巨量点"，本包比 `v347` 更省；反之 `v347` 更稳。

### 11.5 编译面清单（`opinv.py` 逐函数扫出来的**全部**调用名，不是抽样）

`RadiusGridScanHalf<DD>`（330 行）里**真正会被编译**的调用只有：
`DataCopy`(1) `Cast`(1) `Gather`(3) `Duplicate`(3) `Adds`(18) `Muls`(10) `Maxs`(6) `Mins`(6) `Add`(4)
`SetValue`/`GetValue` `RadiusHalf2Float` `RadiusPut` `SetGlobalBuffer`；
`uint16_t` 只出现在 `__gm__ half*` 指针类型上（2 处），`unsigned` **0 次**，`CreateVecIndex`/`GatherMask`/`CompareScalar` **各 0 次**（本函数不用）。

⚠️ 基底继承下来的 `RadiusVecSegBlk` 里有一点 `DataCopyPad` 的邻居代码，但都在 `#if NRC_GM_PLANE`（`#define NRC_GM_PLANE 0`）后面
⇒ **不进编译**；本包新函数里连这层表面都没有。⇒ lead 关心的"147 若炸在 `DataCopyPad`"对本包不成立。
'''


def emit(pkg, d):
    path = os.path.join(OPS, pkg, 'NOTES.md')
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(HEAD.format(**d) + SEC11[pkg])
    b = io.open(path, 'rb').read()
    ctrl = [c for c in b if c < 0x20 and c not in (0x0a, 0x09)]
    print('%s NOTES.md %d B  crlf=%d  ctrl=%d' % (pkg, len(b), b.count(b'\r\n'), len(ctrl)))


def main():
    lp = os.path.join(ROOT, 'build', 'research', '2dtile', 'denseH_lsb.log')
    rawb = io.open(lp, 'rb').read()
    try:
        log = rawb.decode('utf-8')
    except UnicodeDecodeError:
        log = rawb.decode('utf-16')
    i = log.index('case  ')
    j = log.index('[证据]')
    block = log[i:j].replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')

    base347 = os.path.join(OPS, 'v347-densefp16')
    base346 = os.path.join(OPS, 'v346-gridfp16')

    def trio(p):
        return (md5(os.path.join(p, 'op_host', 'radius.cpp')),
                md5(os.path.join(p, 'op_kernel', 'radius_tiling.h')),
                md5(os.path.join(p, 'op_kernel', 'tiling_key_radius.h')),
                os.path.getsize(os.path.join(p, 'op_host', 'radius.cpp')),
                os.path.getsize(os.path.join(p, 'op_kernel', 'radius_tiling.h')),
                os.path.getsize(os.path.join(p, 'op_kernel', 'tiling_key_radius.h')))

    h347, t347, k347, bh347, bt347, bk347 = trio(base347)
    h346, t346, k346, bh346, bt346, bk346 = trio(base346)

    emit('v347-densefp16', dict(
        block=block,
        title='v347-densefp16 —— fp16 稠密扫（每块一次载入 + 5 趟向量 + 零标量复核）',
        num='347', pkg='v347-densefp16', base='v340-gridgm', sib='v346-gridfp16',
        basebytes='93371', basemd5='B5AAF42F07000CB918CFB23A5BD4D158',
        kb='109544', kmd5='6E676D13870C588BC1A0FDAFAA48C172', lines='1887',
        newname='RadiusDenseScanHalf', srcfn='RadiusGridScan', srcfp32='RadiusGridScan',
        extra_new='（`struct GrdChunkH<DD>` + `constexpr int64_t DENSEH_NB = 1024`）',
        tab_chunk='| 块宽 | `GrdChunk<DD>::NB = 4864 / 3840`（DD=2/3） | **`GrdChunkH<DD>::NB = 4096 / 2944`**'
                  '（32 B = 16 half ⇒ 改成 16 的倍数；UB 从 73.8 % 降到 71.2 %） |',
        defense3='**写下标换算 `g = nbase + v / (DD*4)`**（v340 `L1219` 原样）：除数**仍是 `DD*4`** —— 因为'
                 ' `Gather`/`GatherMask` 是从**单片 fp32 平面**里按字节表取的，`UNIT = DD*4` 不变；'
                 '本包把 half 平面用 `Cast` 铺成同一张 fp32 平面，所以这张表**一个字节都不用改**。'
                 '（只有当"直接从 half 平面 gather"时才需要把 `UNIT` 换成 2 字节口径 —— 本包**没有**走那条路。）',
        thresh='1024', half='512',
        u2='139968', p2='71.2', u3='134336', p3='68.3',
        newnb2='4096', newnb3='2944',
        ubnote='新增开销 = 多一张 **half 平面**（`NB*DD*2` = DD=2 的 16384 B / DD=3 的 17664 B），'
               '代价是块宽从 4864/3840 收窄到 4096/2944（基数 4864×2×4 = 38912 B ⇒ 4096×2×4 + 4096×2×2 = 49152 B，'
               '净增 10240 B，但块更窄 ⇒ 尾块粒度更细）。',
        ubnote2='本包的峰值是**按源码算术**算的，桩里 `g_vec_ub[]` 是 192 KB 的静态池，**不检查越界**，'
                '所以"峰值 < 196608"只是算术结论，不是运行时观测。',
        hhost=h347, htil=t347, htk=k347, bh=bh347, bt=bt347, bk=bk347,
    ))

    emit('v346-gridfp16', dict(
        block=block,
        title='v346-gridfp16 —— fp16 网格扫（把 v344 的 fp32 网格桶搬到 fp16 臂）',
        num='346', pkg='v346-gridfp16', base='v344-seggm-grid', sib='v347-densefp16',
        basebytes='106550', basemd5='69B8AC341FBD11D354DCB5F990AE07AF',
        kb='125562', kmd5='759B3831B7C7C89B70DE081BB1E62D4C', lines='2191',
        newname='RadiusGridScanHalf', srcfn='RadiusGridScan', srcfp32='RadiusGridScan',
        extra_new='（`constexpr int64_t GRIDH_NB = 1024`）',
        tab_chunk='| 块宽 | `GRID_NB = 2048` | **仍是 `2048`**（只多一张 `NB*DD*2` 的 half 平面：'
                  'DD=2 +8192 B / DD=3 +12288 B） |',
        defense3='**字节偏移表 `bidx.SetValue(e, e * (DD*4))`**（v344 `L1014` 原样）：这张表索引的是 **fp32 平面**，'
                 '步长与 fp32 版**完全相同**；网格的格子里存的是**点号**（不是字节偏移，'
                 '写入处 `RadiusPut(..., i*kk + cntq, i, bj, ...)` 直接拿 `bj`），'
                 '所以本包**不存在"2 字节口径"的换算问题**，一处都没改。',
        thresh='1024', half='512',
        u2='100288', p2='51.0', u3='120352', p3='61.2',
        newnb2='2048', newnb3='2048',
        ubnote='新增开销 = 一张 **half 平面**（`NB*DD*2`）：DD=2 的 8192 B、DD=3 的 12288 B；'
               '块宽不变，所以这 8 / 12 KB 是纯增量（46.8 % → 51.0 %，55.0 % → 61.2 %）。',
        ubnote2='本包的峰值是**按源码算术**算的，桩里 `g_vec_ub[]` 是 192 KB 的静态池，**不检查越界**，'
                '所以"峰值 < 196608"只是算术结论，不是运行时观测。',
        hhost=h346, htil=t346, htk=k346, bh=bh346, bt=bt346, bk=bk346,
    ))


if __name__ == '__main__':
    main()
