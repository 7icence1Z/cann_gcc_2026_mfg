# v1930-us4-novs —— µs 独立小核 `RadiusSmallDirect` 的逐查询循环：**压实进 8 KB 临时缓冲 + 定长向量写回**，把「每查询一次 V→S」降到 **0 次**

> **本包不改算法、不改路由、不改 tiling、不改 UB 布局。**
> 唯一变量：`RadiusSmallDirect`（只在 `SMALL_US == true` 下实例化的 µs 独立小核）里
> **那一个逐查询 for 循环的写法** —— 从「`GatherMask` 直接落输出行 + 回读 `selv` 补尾」改成
> 「`GatherMask` 落临时缓冲（`-1` 预填）+ 定长 `Adds` 写回」。
> 其余 4 个文件与父包**逐字节相同**。

---

## 0. 一句话

父包那圈循环里，**每一条查询**都要把 `GatherMask` 的 `rsvdCnt` 读到标量（`uint64_t selv`）才能
知道"尾部从哪一格开始补 `-1`"——这就是 AGENTS §0.1 立项的 **`q-vs`（每查询一次 V→S）**。
本包把这个读数**彻底删掉**：压实结果先落一块 8 KB 的 `-1` 预填缓冲，再用**长度只依赖 `kk`** 的
`Adds(..., 0, kki)` 拷回输出行。空槽的 `-1` 由预填天然给出，**不需要知道命中几个**。

---

## 1. 血统、唯一变量、md5

| 项 | 值 |
|---|---|
| 血统包 | **`ops/radius/v1923-dma-tiling`**（当前最新记录包；**不是** `v1791`） |
| 父 `op_kernel/radius.cpp` | 152 158 B，md5 `A703FC4A5167EC9583992D0FE14CEFE8` |
| 父 `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036A15004028CF2B3069319C56A7618` |
| 父 `op_kernel/tiling_key_radius.h` | 1 146 B，md5 `C34C69A6DDB6E9922249C51E8A2A1E88` |
| 父 `op_host/radius.cpp` | 13 440 B，md5 `C281F275527B9B83538CD82513BFC720` |
| 父 `NOTES.md` | 14 402 B，md5 `F5C94E6342F3F9771168EEF55A928556` |
| 本包 `op_kernel/radius.cpp` | **155 077 B**，md5 **`3CFA6FDA59B134D94F5640F612729DDC`**，`\r\n == 0`，UTF-8 |
| 本包其余 4 文件 | **与父包逐字节相同**（md5 同上四行） |
| 本 `NOTES.md` | 本文件；UTF-8，`\r\n == 0`（自指 md5 无意义，交付报告里给实测值） |
| 差分 | `+42 / −28` 行（`_prefire_check.py` 报「新增/改动 46 行」），**全部落在 `RadiusSmallDirect` 内** |
| 源文件体积 | 155 KB ≪ 390 KB 红线 |
| **唯一变量（精确到行，行号以本包文件为准）** | `op_kernel/radius.cpp` **L2003–L2060**（`// 4. 正序逐查询` 到 `// 5. 整核统一` 之间那个 `for (int64_t q = 0; q < nq; ++q)` 循环）；附带同函数内的两处**纯注释**（L1886–L1893 函数头、L1925–L1928 `oO1I` 布局注释） |
| 调用点（未改） | L2089 `if constexpr (SMALL_US)` → L2090 `if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }` |
| 入口闸（未改） | L1899–L1910（见 §4） |
| sid | **未发** |

`SMALL_US` 这套 tiling key 轴是父包（`v1770` 引入）的既有机制，**本包一个字都没动**：
`op_host/radius.cpp` L65 `const uint32_t SMALL_US = wide_axis ? 0u : 1u;`、L66 `ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US);`；
`op_kernel/tiling_key_radius.h` L16 `ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1)`、L22 `ASCENDC_TPL_BOOL_SEL(SMALL_US, 0, 1)`。
⇒ **µs 四格（c1/c2/c7/c8，`!wide_axis`）跑 `SMALL_US = 1`，也就是本包改的这条路**；
ms 四格（c3/c4/c5/c6）跑 `SMALL_US = 0`，走 `if constexpr (!SMALL_US)` 之外的完整路径，**与本包改动零交叉**。

---

## 2. 改了什么（逐行）

父包那段（`RadiusSmallDirect` 内）：

```cpp
const uint32_t rowOff = (uint32_t)(q * kk);
uint64_t selv = 0;
GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);  // ① 直接落输出行
PipeBarrier<PIPE_ALL>();                                                                        // ② V→S 屏障
const int32_t wr = ((int64_t)selv < kk) ? (int32_t)selv : kki;                                  // ③ 回读 selv（V→S）
if (wr > 0) {
    const int32_t wr8 = (wr + 7) & ~7;
    Duplicate(o0i[rowOff], (int32_t)qi, wr8);                                                   // ④ 逐查询 Duplicate
    if (wr < wr8) {                                                                             // ⑤ 夹缝 [wr, wr8) 逐槽补
        PipeBarrier<PIPE_ALL>();
        for (int32_t j = wr; j < wr8; ++j) { o0i.SetValue(...); o1i.SetValue(...); }             //   最多 7 对
        PipeBarrier<PIPE_ALL>();
    }
    if (wr8 < kki) { Duplicate(o1i[rowOff + (uint32_t)wr8], (int32_t)-1, kki - wr8); }           // ⑥ 尾巴补 -1
} else {
    Duplicate(o1i[rowOff], (int32_t)-1, kki);                                                    // ⑦ h==0 整行 -1
}
PipeBarrier<PIPE_V>();
```

本包改成：

```cpp
const int32_t kki = (int32_t)kk;
LocalTensor<int32_t> tmp0(TPosition::VECCALC, oD2, NB);   // 复用已死的 d2
LocalTensor<int32_t> tmp1(TPosition::VECCALC, oTT, NB);   // 复用已死的 tt
LocalTensor<int32_t> qq  (TPosition::VECCALC, oIX, NB);   // 复用已死的 ix / ixs
Duplicate(qq, (int32_t)qs0, nvu);                          // 第 q 轮全员 == qs0 + q
PipeBarrier<PIPE_V>();
for (int64_t q = 0; q < nq; ++q) {
    ...                                     // d2 的计算与 CompareScalar **完全没动**
    CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
    PipeBarrier<PIPE_V>();
    Duplicate(tmp0, (int32_t)-1, kki);      // 尾部空槽的 -1 来源（第 1 份）
    Duplicate(tmp1, (int32_t)-1, kki);      // 尾部空槽的 -1 来源（第 2 份）
    PipeBarrier<PIPE_V>();
    uint64_t selv = 0, selv2 = 0;           // 只作 GatherMask 的引用左值，**永不读**
    GatherMask(tmp1, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
    GatherMask(tmp0, qq,  mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv2);
    PipeBarrier<PIPE_V>();
    const uint32_t rowOff = (uint32_t)(q * kk);
    Adds(o1i[rowOff], tmp1, (int32_t)0, kki);   // 定长（kk）向量写回：命中 -> j，空槽 -> -1
    Adds(o0i[rowOff], tmp0, (int32_t)0, kki);   // 定长（kk）向量写回：命中 -> qi，空槽 -> -1
    if (q + 1 < nq) { Adds(qq, qq, (int32_t)1, nvu); }
    PipeBarrier<PIPE_V>();
}
```

**语义等价的三条论证**（每条都在 `build/v1930_novs/test_v1930.py` 里有对应的实测判据）：

1. **`o1i` 行 = 前 `selv` 格是命中点的 `j`（升序），后 `kk−selv` 格是 `-1`。**
   父包：`GatherMask` 直接写前 `selv` 格，然后 `Duplicate` 把 `[wr8, kk)` 填 `-1`、逐槽循环把 `[wr, wr8)` 填 `-1`。
   本包：`tmp1` 先整块 `-1`，`GatherMask` 覆盖前 `selv` 格，再整块拷 `kki` 格 ⇒ 同一条行。
2. **`o0i` 行 = 前 `selv` 格全是 `qi`，后面 `-1`。**
   父包：`Duplicate(o0i[rowOff], qi, wr8)` + 夹缝补 `-1` + 尾巴 `-1`。
   本包：`qq` 是**全宽常量** `qs0+q`（`Duplicate` 一次 + 每轮 `Adds(...,1,nvu)`），`GatherMask` 把它按同一张掩码压实
   ⇒ 前 `selv` 格必然全是 `qi`，其余保持预填 `-1`。
   `qi = qs0 + q` 与 `qq` 的第 `q` 轮取值恒等（`qq` 初值 `qs0`、每轮 +1、且 `q<nq` 保证 `qs0+q = qi`）。
3. **惩罚项全删**：`selv` 标量读（V→S）、`wr7/wr8` 夹缝的逐槽 `SetValue`（最多 7 对）、
   紧跟 `GatherMask` 的那道 `PipeBarrier<PIPE_ALL>`（`ignSame == 0` 时 **0 道 PIPE_ALL**）。

**UB 一块没多**：`tmp0/tmp1/qq` 分别复用 `d2`（`oD2`）、`tt`（`oTT`）、`ix/ixs`（`oIX`）——三块在
`Gather` 解交错 / `CompareScalar` 之后都已死。`uEnd` 仍 **127 232 B = 124.25 KB**（`static_assert` 在 L1932 守着）。
`oO1I` 那 12 KB（1024 int32 + 2048 槽防超写区）**故意不缩**：缩了也不会变快，反而会整体挪动 `oO0/oO1` 偏移
（等于顺手改布局），违反"一个变体只改一件事"。

---

## 3. 为什么不是已闭的方向

| 已闭线 | 与本包的区别 |
|---|---|
| **`v649-outprefill`**（30.31，预填/写端整族） | 那发闭的是**写端**：空槽预填 + 逐命中标量 GM 存 + 窗口化预填，判负后 `v650` 隔离体积税再验一次也负。本包动的不是写端策略，是**每查询一次的 V→S 标量回读**（`selv`）。本包确实多了一次 UB 内的 `Duplicate` 预填，但长度 `kk ≤ 64`、落点是 UB 不是 GM，量级与 `v649` 的"整行 GM 预填"不可比。 |
| **tensor-count `GatherMask`**（AGENTS §0.5 第 5 条） | 那条说的是把 `maskCount` 改用 **tensor** 传入以支持"变长写出"。本包 `maskCount` 仍是**常量 `nvu`**，而且**根本不需要**知道 `rsvdCnt`——正是为了绕开"必须知道写多长"这件事。 |
| **`v626-vecfill`**（9.343，8/8） | 它是"预填 + 压实到前段 + 写 `[0, rsvdCnt)`"——**仍要 `rsvdCnt`**。本包是它的下一步：连 `rsvdCnt` 都不读。 |
| **`q-vs`（每查询一次 V→S）** | 这是 AGENTS §0.1 里**在研**的线，不是已闭线。本包是它的一个**具体实现**（每查询 V→S 从 1 次降到 **0** 次），而不是"重复立项"。注意本包**没有**把查询铺进向量宽度（那条是另一个方案），仍逐查询串行。 |
| **`v368` 的 `b >= bx` 钳回批 0** | 本包不碰，但 §5 的用例覆盖了 `bx == 1 ∧ by > 1`（c8 形状）这一腿。 |

---

## 4. 入口闸（未改，但决定了本包在哪些格上"真的会跑"）

```cpp
if (!((!a.seg) || (a.bx == 1)) || n < 64 || n > 2048 || kk <= 0 || kk > 64 || ((kk & 7) != 0) ||
    nq <= 0 || nq > 16 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }   // L1899
if (sLo < a0 || sHi > b0 || sLo < a1 || sHi > b1) { return false; }                        // L1905 写窗
if ((((uint64_t)(uintptr_t)p0) & 31u) != 0u || (((uint64_t)(uintptr_t)p1) & 31u) != 0u) {  // L1908 32 B 对齐
    return false;
}
```

⇒ **`n ∈ [64, 2048]`、`k ∈ (0, 64]` 且 `k % 8 == 0`、每核查询数 `nq ≤ 16`、`r > 0`、`p0/p1` 32 B 对齐**。
任何一条不满足就 `return false`，回落到父包原有路径（**输出必须逐字节不变**——§5 的 P1/P2 就是钉这个）。

判题机拓扑下 µs 四格 `blockDim = 20`（AGENTS §4(b)），所以 `nq ≈ ⌈m/20⌉`；
c1 的 `m = 75` ⇒ `nq ≤ 4`，落在闸内。**但这只是我的形状估计，`m(c1)` 的判题真值仍未测**
（AGENTS §0.3 ④）；⇒ 本包在 `bn = 1/20/40` 三种拓扑上都做了对拍，**并且专门造了 `nq > 16` 的格来验回落正确**。

---

## 5. 门禁现实：**凭空口的五道门对本包改动零覆盖**（必须写清，再给补的那一道）

`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` / `v1032_pc.py` / `v1791` 系的对拍脚本，
全部通过 `RadiusRunRange<DD, FP16>(a)` 这层 1 参包装进内核，
而它的第 3 个模板参数**默认 `false`** ⇒ 它们实例化的永远是 `SMALL_US = false`，
`RadiusSmallDirect` 在那份二进制里**连符号都不存在**。
⇒ 五道门全绿**只等于"父包的旧路径没被我改坏"**，对 §2 那段循环**零信息**。

所以另建 **`build/v1930_novs/test_v1930.py`**（不是常设门禁，别写进台账），做四列对拍 + 六条预登记判据：

| 列 | 定义 |
|---|---|
| `REF` | 不定义 `RADIUS_HAVE_VEC` ⇒ 逐查询标量链（出厂语义 oracle） |
| `B` | 定义 `RADIUS_HAVE_VEC`、`SMALL_US = false` ⇒ 父包行为 |
| `T` | 定义 `RADIUS_HAVE_VEC`、`SMALL_US = true` ⇒ **本包改的那条路** |
| `NEG` | 同 `T`，但把 `Duplicate(tmp0, -1, kki)` 故意改成 `-2` ⇒ **负向对照**，证明对拍器有分辨力、且稀疏格真的覆盖了尾部 `-1` |

> ⚠️ 该脚本为了**让入口闸真的通过**，在驱动里把输出缓冲换成了 64 B 对齐的分配器
> （`std::vector` 只保证 16 B ⇒ `p0 = big.data() + 64` 有可能是 `16 mod 32` ⇒ **静默 decline**，
> 全部用例都会"全绿但机制一次没跑"）。这一处是本包第一次跑测试时**差点踩空的坑**，
> 现在由 §5 的 P2（`hit` 计数必须等于非空核数）硬挡。
>
> ⚠️ 另记一条既有的门禁口径坑（AGENTS §4(d-2)）：`build/v1032_pc.py` 的 `cells-c4like-dense64` 用例
> **名实不符**（`half=4` 把 2 万点塞进 0.005 格点 ⇒ `h ≫ k` 超稠密，而判题 c4/c5 是 `h=37 / k=64`）。
> 它对本包无害（本包改的是 µs 格的逐查询循环，与 c4 密度无关），但**别拿它当判题密度的证据**。

### 六条预登记判据（跑之前就写死，不是事后补的）

| 判据 | 内容 | 结果 |
|---|---|---|
| **P1** | `REF == B == T` 逐字节，**22 用例 × bn{1,20,40} = 66 组** | **66/66 全等** |
| **P2** | 机制真跑：`T` 列 `RadiusSmallDirect` 返回 `true` 的次数 **== 该 `(m,bn)` 划分下的非空核数**，且 `decl == 0`；`decl-*` 用例必须 `hit == 0 ∧ decl ≥ 1` | **全中**（例：`c1like m=75` 在 bn=20 是 `20/0`、bn=1 是 `0/1`） |
| **P3** | 32 B 对齐是**常量结论**：解析 UB 偏移表，逐条 `% 32 == 0`（作张量基址的 `% 256 == 0`）；逐用例验 `rowOff*4 % 32`、`kk*4 % 32`、`tot*8 % 32`、`nvu ≤ NB = 2048` | **0 处** |
| **P4** | 源码结构防回退：循环里**不许**再有 `GatherMask(o1i[`、`(int64_t)selv`、`wr8`、逐槽 `SetValue`；`PipeBarrier<PIPE_ALL>` **恰好 2 道且都在 `if (a.ignSame` 里** | **0 处** |
| **P5** | 覆盖率自证（numpy 独立算 `h`）：有 `h==0` / 有 `1≤h<k` / 有 `h>k` / `k∈{8,16,32,64}` / `D∈{2,3}` / `f32+f16` / `ignSame∈{0,1}` / `n=64` 与 `n=2048` | **全满足**（zero=3 / sparse=11 / dense=8） |
| **P6** | 负向对照：`hmax < k`（尾部真有空格）⇒ `NEG ≠ REF`；`hmin ≥ k`（kk 槽全被占满）⇒ `NEG == REF` | **21/21 符合**（diﬀ 13 / same 8 / skip 1 = `decl-*`） |
| **P7** | 每核负载（AGENTS §9 ⑳）：18 个 `(m,bn)` 组合逐条 `Σnq == m`，且 `hit == 非空核数`（= 全部核 `ok=1`） | **18/18 全中** |

**P5 的形态矩阵**（`h` 由 numpy 按内核同序的 float32 逐维累加独立算出；fp16 先做 dtype 往返）：

| 用例 | n | m | D | k | r | dt | ign | hmax | hmin | 形态 |
|---|---|---|---|---|---|---|---|---|---|---|
| sp-line-d2-k8 | 128 | 8 | 2 | 8 | 0.5 | f32 | 0 | 1 | 1 | **sparse** |
| sp-line-d3-k16 | 128 | 8 | 3 | 16 | 0.5 | f32 | 0 | 1 | 1 | sparse |
| sp-line-d2-k32-f16 | 128 | 8 | 2 | 32 | 0.5 | f16 | 0 | 1 | 1 | sparse |
| sp-line-d3-k64-f16 | 256 | 8 | 3 | 64 | 0.5 | f16 | 0 | 1 | 1 | sparse |
| dn-all-d2-k8 | 64 | 8 | 2 | 8 | 100 | f32 | 0 | 64 | 64 | **dense（h ≫ k）** |
| dn-all-d3-k16 | 64 | 8 | 3 | 16 | 100 | f32 | 0 | 64 | 64 | dense |
| dn-all-d2-k32-f16 | 64 | 8 | 2 | 32 | 100 | f16 | 0 | 64 | 64 | dense |
| dn-all-d3-k64-f16 | **2048** | 8 | 3 | 64 | 100 | f16 | 0 | **2048** | 2048 | dense（n 上界） |
| dn-all-d2-k64-n2048 | **2048** | 16 | 2 | 64 | 100 | f32 | 0 | 2048 | 2048 | dense |
| zh-d2-k8 | 128 | 8 | 2 | 8 | 0.5 | f32 | 0 | 0 | 0 | **zero** |
| zh-d3-k16-f16 | 128 | 8 | 3 | 16 | 0.5 | f16 | 0 | 0 | 0 | zero |
| mx-grid-d2-k32 | 1024 | 16 | 2 | 32 | 0.5 | f32 | 0 | 74 | 44 | dense |
| mx-grid-d3-k16-f16 | 1024 | 16 | 3 | 16 | 0.5 | f16 | 0 | 14 | 2 | sparse |
| ign-dn-d2-k8 | **64** | 64 | 2 | 8 | 100 | f32 | **1** | 63 | 63 | dense（自剔除） |
| ign-dn-d3-k16 | 64 | 64 | 3 | 16 | 100 | f32 | 1 | 63 | 63 | dense |
| ign-sp-d2-k16 | 128 | 128 | 2 | 16 | 1.2 | f32 | 1 | 2 | 1 | sparse |
| ign-sp-d2-k32-f16 | 128 | 128 | 2 | 32 | 1.2 | f16 | 1 | 2 | 1 | sparse |
| ign-zh-d3-k8-f16 | 64 | 64 | 3 | 8 | 0.4 | f16 | 1 | 0 | 0 | **zero** |
| c1like-d3-k64-m75 | 2048 | **75** | 3 | 64 | 0.5 | f32 | 0 | 27 | 9 | 近似 c1 |
| c8like-d2-f16-by2 | 512 | 16 | 2 | 64 | 0.5 | f16 | 0 | 38 | 20 | **`bx==1 ∧ by>1`** |
| c8like-d3-f16-by3 | 512 | 24 | 3 | 16 | 0.5 | f16 | 0 | 9 | 0 | `bx==1 ∧ by>1` |
| decl-n32-k8 | **32** | 8 | 2 | 8 | 0.5 | f32 | 0 | 1 | 1 | **入口闸反例（n<64）** |

---

## 6. 预期增益 `[UNVERIFIED]` + 预登记判据（先写判据，后看读数）

**我不能测真机 ⇒ 下面全部是账，不是读数。**

### 6.1 每查询净增减（`ignSame == 0`，`kk ≤ 64`，`nvu = n ≤ 2048`）

| 删掉 | 加进来 |
|---|---|
| 1 × `GatherMask` 的 `rsvdCnt` 标量读（**V→S**） | 1 × `GatherMask`（多压一遍常量 `qq`） |
| 1 × `PipeBarrier<PIPE_ALL>`（紧跟 `GatherMask`） | 2 × `Duplicate(kki ≤ 64)` |
| `wr/wr8` 计算 + `if (wr > 0)` 分支 | 3 × `Adds`：2 条定长 `kki ≤ 64` + 1 条 `nvu ≤ 2048` |
| 夹缝 `[wr, wr8)` 逐槽 `SetValue`（最多 7 对）+ 其 2 道 `PIPE_ALL` | 2 × `PipeBarrier<PIPE_V>` |
| `Duplicate(o1i[rowOff+wr8], -1, kk-wr8)` 尾巴补 / `h==0` 整行补 | — |

**账的判据**：省下的是**一次 V→S 停顿**（AGENTS §0.1：我们每查询的硬价 ≈ 1240 cycle 就记在这个结构上），
付出的是 `O(n)` 的向量算术（`Adds(qq,...,nvu)`）。
以本仓"有效价 **0.156 cycle/lane**"（AGENTS §0.2）估：`n = 2048` 时那条全宽 `Adds` ≈ **320 cycle**，
`n = 256` 时 ≈ **40 cycle**。⇒ 账面上大格（c1 的 `n` 未知、c4-like 与 `n = 2048`）**仍应为正**，但
**小 `n` 收益更大、大 `n` 收益更薄**。这是本包最该被质疑的地方，已写进 §7 反证条件第 1 条。

### 6.2 预登记判据（发炮后按这个判，不许事后改口径）

1. **主判据**：µs 四格（c1/c2/c7/c8）里**至少两格**的 `µs` 相对「同夜重交的父包基线」下降
   **≥ 1 %**（`c1`/`c7`/`c8` 单发可见阈 **0.05 µs**、`c2` **0.4 µs**，见 AGENTS §0.6）。
2. **必须 8/8 Pass**，且 ms 四格（c3–c6）与基线**逐格差值 ≤ 0.5 %**（ms 走 `SMALL_US = 0`，本包不碰；
   若 ms 动了，说明我的改动漏到了共享代码 ⇒ 直接判负）。
3. **反证**：若四格**全部持平**（各格差 ≤ 0.5 %）⇒ 判「V→S 不是铸价项」，本包作废并回滚；
   若**大 `n` 的格变慢而小 `n` 的格变快** ⇒ 判「`Adds(qq,...,nvu)` 的全宽代价 ≥ V→S 代价」，
   本包作废，转去 `q-vs` 的**铺 lane** 方案（把查询铺进向量宽度，让 `qq` 只算一次）。
4. **不许**用本包替换任何 ms 格路径（它只在 `SMALL_US == true` 下编译）。

---

## 7. 风险与失败模式（按可能性排）

1. **`[UNVERIFIED]` 主要风险：`GatherMask` 的尾部写粒度。**
   AGENTS §4.1 写着"向量写按 **32 B** 落盘，**不按 `calCount` 截断**（`Duplicate` 已实证）"。
   如果这条**也适用于 `GatherMask`**，那它写 `tmp` 时可能把 `[selv, ⌈selv/8⌉·8)` 也写一遍。
   本包的结论依赖一个**假设**：这类"整 8 lane 回写"是**读-改-写**（未选中的 lane 保留原值），
   于是预填的 `-1` 仍然活着、`Adds(..., kki)` 拷出来的尾巴仍然是 `-1`。
   - **支持这个假设的既有一手读数**：`v626-vecfill`（`9.343`，8/8 Pass）用的就是
     "预填 + 压实到前段 + 按较短长度写出"，它在真机上是对的；若 32 B 回写会把未选中的 lane 写成垃圾，
     那发早就 WA 了。**但那是同一族推理，不是对 `GatherMask` 的独立证据。**
   - **本机的边界**：`build/research/2dtile/shim2dt.h` 里的 `GatherMask` 是
     `for (i < calCount) if (mask) dst[w++] = src[i];`——**只写恰好 `w` 个元素**，
     完全模拟不了 8 lane 粒度。⇒ 这一点**本地无法证伪**，只能标 `[UNVERIFIED]`。
   - **为什么比父包"看起来"更冒险**：父包有 `wr8` 夹缝循环，**按构造**能把
     `[wr, ⌈wr/8⌉·8)` 逐槽刷成 `-1`，而本包不再读 `selv`、也就刷不了那个窗口。
     ⇒ 这是本包**唯一**的语义退化点，必须靠"读-改-写"假设补上。
   - **反证条件**：真机 µs 四格出现"某些查询的行尾 `-1` 变成随机整数"（稀疏格更明显，
     `h < k` 时窗口非空）⇒ 就是本条。
   - **修法（预登记，不许现场发明）**：直接回退到父包的 `RadiusSmallDirect`（零风险，收益归零）。
2. **`Adds(qq, qq, 1, nvu)` 是 `O(n)` 全宽向量 op，每查询一次。** `n = 2048` 时账面上约 320 cycle，
   与小 `n` 的 V→S 省下的量级可能同阶。见 §6.2 反证第 3 条。
3. **`nq > 16` 的拓扑会整核回落。** 判题机 µs 格 `blockDim = 20`，若某格 `m > 320`，`nq > 16` ⇒
   全部回落、本包**一次不跑**（这正是 AGENTS §8.5 / §21 / §22 那三次事故的形状）。
   本包由 P2 的 `hit == 非空核数` 硬挡：`c1like m=75` 在 bn=20 上 `hit=20`，证明它真跑了。
   **但 `m(c1)` 的判题真值仍未测**（AGENTS §0.3 ④）⇒ 这条只能等真机。
4. **体积税**：`+42 / −28` 行、净 +2 919 B（其中约 1.4 KB 是注释）。AGENTS §0.7 第 5 条说税按
   "每查询/每(查询,块)净增的串行 op 数"计，不是按字节 ⇒ 本包**净删除 1 次 V→S + 1 道 PIPE_ALL**，
   串行 op 是**净减**的；但多出的 1 次 `GatherMask` 与 1 次全宽 `Adds` 是**并行 op**，落在向量流水里。
5. **`SMALL_US = false` 的实例一字节没变**（本包只在 `if constexpr (SMALL_US)` 里），
   但 `RadiusSmallDirect` 是同一个模板、同一个 TU ⇒ µs 档实例的 `.text` 会变，µs 档以外的二进制不变。
   本地 `_suite_vec` 29/29、`_suite_cells` 8/8、`_suite_seg` 13/13、`v1032_pc 40` 8/8 都是这个结论的直接证据。

---

## 8. 发炮读数

**未发。sid = 未发。** 本包没有任何判题机读数，也没有任何设备侧计时；
`§6` 全部是账（`[UNVERIFIED]`），本地绿只证语义（AGENTS §7："本地绿 ≠ 真机不炸，本地快 ≠ 真机快"）。

### 8.1 发炮前本地状态（2026-11-28，逐条实测）

```
python -X utf8 -B build\_suite_vec.py v1930-us4-novs
  RESULT: PASS   (0 个用例不一致 / 共 29)

python -X utf8 -B build\_suite_cells.py v1930-us4-novs
  RESULT: PASS   (0 个用例不一致 / 共 8)

python -X utf8 -B build\_suite_seg.py v1930-us4-novs
  RESULT: PASS   (0 个用例不一致 / 共 13)

python -X utf8 -B build\v1032_pc.py v1930-us4-novs 40          # 判题机拓扑 bn=40
  RESULT: PASS   (0 个用例不一致 / 共 8)

python -X utf8 -B build\_prefire_check.py ops/radius/v1930-us4-novs --parent=ops/radius/v1923-dma-tiling
  差分：新增/改动 46 行（父包 v1923-dma-tiling）
  [OK  ] v1930-us4-novs  (0 err / 0 warn)
  RESULT: PASS（可发）

python -X utf8 -B build\v1930_novs\test_v1930.py               # 本包专用（SMALL_US == true）
  P1 REF==B==T  66/66      P2 机制真跑 全中      P3 32 B 对齐 0 处
  P4 源码结构 0 处          P5 覆盖率 全满足      P6 负向对照 21/21
  P7 每核负载 18/18（Σnq == m）
  RESULT: PASS   （0 处问题）
  （日志 build/v1930_novs/test_v1930.log）
```

**满足 AGENTS §9 ⑳ 的口径**（本包**依赖"每核查询数 `nq`"**——入口闸有 `nq > 16`，所以必须按那条纪律跑
判题拓扑并在 `NOTES.md` 里报每核计数）：本包专用脚本同时跑 **`bn = 1`（门禁口径）+ `bn = 20`（判题机 µs 四格拓扑）
+ `bn = 40`（判题机 ms 拓扑，本包不该跑，用来验它确实不跑）**，并逐组合自证：

- **"全部核 ok=1"**：`hit`（`RadiusSmallDirect` 返回 `true` 的次数）**恒等于非空核数**（P2），
  且 `decl` 在活着的格上恒 `0` ⇒ 没有任何一个核回退。例：`m=75` 在 `bn=20` 上 `hit=20/20`。
- **`Σnq == m`**（P7，18 个 `(m,bn)` 组合全中）：`m=75 / bn=20` ⇒ 每核 `nq ∈ {3,4}`、`Σ=75`——
  与 AGENTS §0.3 ④ 记的「c1 有 `m=75`、每核 ≈3.75 条查询」一致。
- **闸内判定与 `nq` 的关系**：`m=24 / bn=20` ⇒ `nq ∈ {1,2}` ⇒ 活着；`m=64 / bn=1` ⇒ `nq=64 > 16` ⇒
  整核 decline（`hit=0 / decl=1`）——这条**反向**证明了 `nq > 16` 那道闸真的在起作用，
  也让"判题机若 `m > 320` 则本包一次不跑"这个风险（§7 第 3 条）变得可观测。

`\r\n == 0`、UTF-8、无 `(float)(<无符号>)` 强转（AGENTS §4 第 7 条）—— 见 §9 逐行自查。

---

## 9. 逐行自查结论（对着 `_prefire_check.py` 的 46 行差分）

1. **改动全部落在 `RadiusSmallDirect` 函数体内**（L1886–L2060），
   函数外一行没动 ⇒ 路由、cells 臂、seg 臂、`RadiusRunRange` 的 `if constexpr (!SMALL_US)` 全部原样。
2. **A2（数值 DMA `blockLen` 非 8 的倍数）/ A3（数值 UB 基址非 32 B）/ A1（非恒定 `blockLen`）/ A4（`x/8` 步长）**：
   本包新增的 5 个向量 op 全是 **UB 内** op（`Duplicate` / `GatherMask` / `Adds`），
   **没有新增任何 GM DMA**；`DataCopyPad` 的两处（L2066/L2067）与父包逐字相同。
   `_prefire_check.py` 报 `0 err / 0 warn` 即为此。
3. **`(float)(<无符号表达式>)` 强转**：差分里新增行**没有任何 `(float)`**——`Adds` 的第三参
   一律写成 `(int32_t)0` / `(int32_t)1` / `(int32_t)-1`，`Duplicate` 的常量写成 `(int32_t)-1` / `(int32_t)qs0`。
   `LocalTensor<int32_t>` 是父包已有的写法（`Adds<int32_t>` 由 `v719-tabdouble` 判题 8/8 证过）。
4. **32 B 对齐**（§5 P3 逐条验过）：
   `rowOff = q*kk` 且 `kk % 8 == 0` ⇒ `rowOff*4` 是 32 B 倍数（`q < nq ≤ 16`、`kk ≤ 64`）；
   `kki*4` 同理；`oO0I = 94 464`、`oO1I = 98 560`、`oD2 = 24 832`、`oTT = 33 024`、`oIX = 41 216`
   全是 **256 B 倍数**（`% 32 == 0` 更强）；`tot = nq*kk` 是 8 的倍数 ⇒ `nbytes = tot*8` 是 32 B 倍数。
5. **`PipeBarrier` 纪律**（AGENTS §4.2）：`Duplicate → GatherMask`、`GatherMask → Adds`、
   `Adds → 下一轮 CompareScalar` 三处**相邻 UB 读写都插了 `PipeBarrier<PIPE_V>()`**；
   循环内 `PIPE_ALL` 从"每查询 1 道 + 夹缝最多 2 道"降到 **仅 `ignSame` 分支的 2 道**
   （`ignSame == 0` 时 **0 道**）。
6. **UB 预算**：`uEnd = 127 232 B = 124.25 KB`，`static_assert(uEnd <= 188*1024)` 守着；
   新增的三块全是**复用已死区**，`oO0I/oO1I` 尺寸与偏移**一个字节没动**。
7. **`workspace`**：本包不碰 host 的 `GetWorkspaceSizes`（`op_host/radius.cpp` 与父包逐字节相同）⇒ 仍 **0**。
8. **4 文件**：`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、`op_host/radius.cpp`、
   `op_kernel/radius.cpp` 都在包内，无需外部头文件（沿用父包）。
9. **退役陷阱自查**：`wr8` / `const int32_t wr` / `(int64_t)selv` / `GatherMask(o1i[` /
   `o1i.SetValue` / `o0i.SetValue` 在循环体内**全部为 0 次**（P4 硬挡）。
   循环里只剩一处 `SetValue`：`d2.SetValue((uint32_t)qi, GRID_FAR)`（`ignSame` 的自剔除，父包原样）。

---

## 10. 一句话结论

**改了 1 个循环、删了 1 次/查询的 V→S、UB 零增长、路由零改动**；
本地 6 道门（含 1 道专为 `SMALL_US == true` 新建的四列对拍 + 负向对照）全绿；
真机收益 **`[UNVERIFIED]`**，判据与反证条件见 §6.2，判负即回退父包（§7 第 1 条的修法）。
