# 上一届 eigh 前三名：可搬 / 不可搬的结构性手法清点

**一句话**：能搬的只有一件半 —— B 号（`jnu_op-zxfj`）的「**对齐宽度分桶 + 一个 default 通用实例**」，以及 host 侧「**blockDim 是解出来的、不是布尔选出来的**」；至于传说中「2 个设计覆盖 12 个用例」，**代码里对不上**（真实是 3 档 × 每档 2 个精确预置 + 1 条通用兜底 = 7 个 key，见 §8）。

路径约定：`E = build/research/eigh-distill/extract`（四家提交的原始文件，`refs/` 只读）。我们这边 = `ops/radius/v940-c2vec/`。

身份核对（与 `docs/01-前三名eigh代码研读-20261109.md` L84-94 的表一致）：

| 代号 | 团队目录 | 提交号 | 名次 | tiling key 数 |
|---|---|---|---|---|
| A | `E/xdInternet/LinalgEigh` | 1174206 | 第 1 | 6（`SOLVE_MODE` 0-5） |
| B | `E/jnu_op-zxfj/eigh` | 1176362 | 第 2 | 3（`USE_CUBE` 0/1/2） |
| C | `E/hit_lasth0pe/eigh` | 1177525 | 第 3 | 7（`CASE_KEY` 0-6） |
| — | `E/xju_aodebiao/eigh` | — | 第 4，**不在前三** | 5（4 个 bool） |

---

## 0. 第一步：这三份代码在本机跑不了（结论 + 依据）

**跑不了。不是"没试"，是三条独立的硬阻塞，任何一条都够。**

1. **仓库里不存在 eigh 的门禁 / hostsim。** 唯一两个模拟器都硬编码了 Radius 的路径与语义：`tools/radius_hostsim.py` 写死 `ops/radius/v01/op_kernel/radius.cpp`、靠 `// ======== [CORE-BEGIN] ========`…`[CORE-END]` 抽取内核、并配了一份 **Radius 参考实现**；`build/_suite_vec.py:36` 写死 `KERNEL = os.path.join(ROOT,'ops','radius',PKG,'op_kernel','radius.cpp')`（29 用例）。`build/research/eigh-distill/extract_eigh.py` 全文 36 行，只干一件事：从 jsonl 里按 `path` 含 `eigh` 拉文件、写 `manifest.txt`（68 条 / 4 队）——**没有任何 runner / gate / reference**。
2. **不是同一道题。** eigh = `LinalgEigh`（3 入 2 出 + `UPLO` 属性），tiling 结构体 1516 B（`E/hit_lasth0pe/eigh/op_host/eigh_host_plan.h:142` `static_assert(sizeof(LinalgEighTilingData) == 1516U, "Tiling ABI changed");`），`ASCENDC_TPL_*` 参数表也完全不同。Radius 的 stub 提供的是 `Radius` 的入参结构与参考实现，套不上。
3. **本机没有 NPU / CANN。** `ASCEND_HOME` 为空，`D:\cann2026` 下无 `ccec`/`bisheng`；旧项目 `D:\cann2026\cann-eigh\` 要 CMake + CANN 才能编，且它的验证当时是通过 `cannlab-真机` 的 CDP 脚本在**远端真机**上做的 —— 本机没有那条路。

**并且不能为了"跑一下"去改我们的 Radius 门禁**：那会把 `_suite_vec` 的 29 用例语义污染，造出一条**无意义的读数**（AGENTS §7：本地门禁只证语义，且对 `tiling_key_*.h` 零校验力）。故本报告**全部是源码级结论，无一条时间读数**；凡涉及时间的推断一律 `[UNVERIFIED]`。

---

## 1. Host 侧路由结构

**他们有（三家三种，都不是单链 if/else）：**

- **C 号：三档尺度 + 每档两连候选 + 通用兜底**（`E/hit_lasth0pe/eigh/op_host/linalg_eigh.cpp:153-159`，逐字）：
  ```cpp
      if (geom.matrixOrder <= 16U) {
          return DispatchScaleTier<1U, 4U>(context, geom, availableCores);
      }
      if (geom.matrixOrder <= 64U) {
          return DispatchScaleTier<2U, 5U>(context, geom, availableCores);
      }
      return DispatchScaleTier<3U, 6U>(context, geom, availableCores);
  ```
  每档内部是「精确命中就用预置，否则退通用」（`:116-117`）：
  ```cpp
      return (geom.batchCount == C::B) &&
             (geom.matrixOrder == C::N) && (availableCores >= reqCores);
  ```
  通用兜底 `:126-128`（注意 `maxSafeCores`：**n 不是 16 的倍数就锁成 1 核**）：
  ```cpp
      const uint32_t maxSafeCores = ((geom.matrixOrder & 15U) == 0U) ? availableCores : 1U;
      const uint32_t targetCores = (geom.batchCount < maxSafeCores) ? geom.batchCount : maxSafeCores;
      plan.used_cores = (targetCores > 0U) ? targetCores : 1U;
  ```
- **B 号：全部路由参数由两条 host 方程解出来**（不是阈值表）：`MinimumTeam` 在 `(resident+wide+128*color+small)*4<=ub` 上**倍增搜**（`:58`），`ChooseTeams` 再按 `targetRows = n <= 25 ? 1 : 16` 收团队（`:71`）。
- **A 号：三支按 n 切，第三支自己带"解不出就失败"**（`E/xdInternet/LinalgEigh/op_host/linalg_eigh.cpp:247-253`）：
  ```cpp
      if (n <= 32u) {
          ComputeTilingSmallM1(n, batch_size, num_aiv, t);
      } else if (n <= 256u && num_aiv >= 10u) {
          ComputeTilingUbM2M3(n, batch_size, num_aiv, t);
      } else if (ComputeTilingCoopM0(n, stride, batch_size, num_aiv, max_rows_per_lane, t) != ge::GRAPH_SUCCESS) {
          return ge::GRAPH_FAILED;
      }
  ```

**我们有**：`ops/radius/v940-c2vec/op_host/radius.cpp` —— `qblk`（`:100-109`）4 臂按 dtype/k 切，之后是 `:148-152` 的**一个布尔**决定核数：
```cpp
    const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));
    int32_t cap = wide_axis ? block_dim : 20;
```
再进 `RadiusRunRange` 的 5 臂 if 链（`:1815-1867`）。

**判定：有，但形态不同；「host 解参数」这一半值得搬，`n<=16/64` 这种档界不值得搬。** 我们的 5 臂是按 **dtype / 是否分段 / wide** 切，三家是按 **规模的连续量 / 容量方程** 切；差别在于我们的每一臂里核数与分块仍是常量或布尔，他们的核数是方程的输出。

---

## 2. `tiling_key_*.h` 的写法清单（逐字，可直接对照）

**B 号 —— 全仓唯一用了 `KERNEL_TYPE_SEL` 的 eigh 方案**（`E/jnu_op-zxfj/eigh/op_kernel/tiling_key_linalg_eigh.h`，2 个参数、**2 条 SEL 行、3 个 key**）：
```cpp
ASCENDC_TPL_ARGS_DECL(LinalgEigh,
    ASCENDC_TPL_DATATYPE_DECL(DT_A,C_DT_FLOAT),
    ASCENDC_TPL_UINT_DECL(USE_CUBE,ASCENDC_TPL_2_BW,ASCENDC_TPL_UI_LIST,0,1,2),
);
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),
        ASCENDC_TPL_DATATYPE_SEL(DT_A,C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(USE_CUBE,ASCENDC_TPL_UI_LIST,0),
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),
        ASCENDC_TPL_DATATYPE_SEL(DT_A,C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(USE_CUBE,ASCENDC_TPL_UI_LIST,1,2),
    ),
);
```
**A 号 —— 6 值单行，无 `KERNEL_TYPE_SEL`，且用的是 `ASCENDC_TPL_DTYPE_DECL` 而不是 `_DATATYPE_DECL`**（`E/xdInternet/LinalgEigh/op_kernel/tiling_key_linalg_eigh.h:18-27`）：
```cpp
ASCENDC_TPL_ARGS_DECL(LinalgEigh,
    ASCENDC_TPL_DTYPE_DECL(DT_A, ASCENDC_TPL_DTYPE_FLOAT),
    ASCENDC_TPL_UINT_DECL(SOLVE_MODE, ASCENDC_TPL_4BITS, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5)
);
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DTYPE_SEL(DT_A, ASCENDC_TPL_DTYPE_FLOAT),
        ASCENDC_TPL_UINT_SEL(SOLVE_MODE, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5)
    )
);
```
**C 号 —— 8 bit 枚举**（`E/hit_lasth0pe/eigh/op_kernel/tiling_key_linalg_eigh.h`）：`ASCENDC_TPL_UINT_DECL(CASE_KEY,ASCENDC_TPL_8_BW,ASCENDC_TPL_UI_LIST,0,1,2,3,4,5,6)`，1 条 SEL 行、7 个 key、无 `KERNEL_TYPE_SEL`。
**xju（对照）—— 4 个 `ASCENDC_TPL_BOOL_DECL` + 5 条 SEL 行**，参数是 `SMALL/RESIDENT/COOPERATIVE/POOLED`。

**我们有**（`ops/radius/v940-c2vec/op_kernel/tiling_key_radius.h`）：**1 个参数 `DT_X`（FLOAT/FLOAT16）、1 条 SEL 行、2 个 key、无 `KERNEL_TYPE_SEL`**；host `radius.cpp:44` `ASCENDC_TPL_SEL_PARAM(context, DT_X);`。

**判定：有（模板骨架），但维度只有 1 个，且缺 `KERNEL_TYPE_SEL`。** 增量写法就两条：① 加一个 `ASCENDC_TPL_UINT_DECL(桶, ASCENDC_TPL_2_BW, ASCENDC_TPL_UI_LIST, 0,1,2)` + 每个值都要被某条 `ARGS_SEL` 覆盖（AGENTS §4(a)：漏覆盖会编译报错）；② 若要 kernel type，照 B 号那样**每条 `ARGS_SEL` 里第一个参数写 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)`**。
⚠️ **不要照 B 号写 `MIX_AIC_1_2`**：我们没有一条 `Mmad`，声明 Cube 半区等于白起 AIC（AGENTS §4(f)）；我们也没有 `SyncAll`（`radius.cpp:33` 注释「无 SyncAll，无跨核通信」），所以真要试就是 `AIV_ONLY` —— 但 AGENTS §0.5 第 2 条已经**判过 `v983-kt`：8/8 Pass、三格全在噪声内（−0.01/+0.07/+0.09 µs）**，这条路**已闭**，别再花额度。

---

## 3. 编译期特化的粒度（特化的是哪个量）

| 谁 | 模板参数 | 特化的是 | 运行时的量 |
|---|---|---|---|
| C | `template<typename DT_A,uint32_t CASE_KEY>`（`E/hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp:242`） | **精确的 n 与 batch**：`static constexpr uint32_t n_=EighCase<CASE_KEY>::N; static constexpr uint32_t total_batch_=EighCase<CASE_KEY>::B;`（`:232-233`）⇒ 所有循环界是立即数 | uplo |
| B | `template <typename DT_A,uint32_t FixedStride=0,uint32_t CubeMode=0>`（`E/jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp:26`） | **对齐后的行宽桶（64/128/256/512）**，n 本身仍是运行时 | n、batch |
| A | `template <typename DT_A, u32 SOLVE_MODE=0u, bool FAST200=false, bool K96_PASS=false>`（`E/xdInternet/LinalgEigh/op_kernel/linalg_eigh.cpp:21`） | **算法族**（mode 0-4 + 一个假形状 `FAST200`）+ 两个内部 bool | n、batch、stride |
| xju | `template<class DT_A,bool SMALL,bool RESIDENT>` | **只有两个 bool** | n、pitch、batch 全是运行时 |

关键的一手（B 号 `:35-38`，逐字）：
```cpp
    __aicore__ inline uint32_t Stride()const{
        if constexpr(FixedStride!=0)return FixedStride;
        return dynamicStride;
    }
```
配上入口的桶派发（`:2032-2046`，逐字，**注释就是它的设计说明**）：
```cpp
    if ASCEND_IS_AIV {
    // Power-of-two SIMD row pitches allow the compiler to fold repeat
    // strides, address arithmetic and bounded vector loops. Other pitches
    // use the identical general algorithm.
    switch(data.stride){
        case 64:{KernelLinalgEigh<DT_A,64,USE_CUBE>op; ... }
        case 128:{KernelLinalgEigh<DT_A,128,USE_CUBE>op; ... }
        case 256:{KernelLinalgEigh<DT_A,256,USE_CUBE>op; ... }
        case 512:{KernelLinalgEigh<DT_A,512,USE_CUBE>op; ... }
        default:{KernelLinalgEigh<DT_A,0,USE_CUBE>op; ... }
    }
```
C 号的特化更极端（`E/hit_lasth0pe/eigh/op_kernel/eigh_leaf_small.h:41-46`、`eigh_large_tridiag.h:192/234/257/273/298/312/326/342`、`eigh_medium_coop.h:269-271` 里甚至有 `bounds[1] = (n_ == 50u) ? 12 : (mid_8 - 16);` 这种按 n=50 手调的分段常数）。

**我们有**：只有 `HALF` 一个 bool 维度（`RadiusGridScan<,true/false>`），**n/m/k 全运行时**。

**判定：有但粒度粗；应搬的是 B 号的形态（按对齐宽度分桶 + 一个 default 通用实例），不是 C 号的形态（按精确 n 建表）。** 理由：C 号那种"只认 6 个精确形状"的写法**正是 AGENTS §5 第 7 条明令禁止的**，而且 C 号是第三名；B 号的写法在 `n` 上仍是通用的，只有"对齐宽度"这一个**离散且天然有限**的量被提到编译期。

---

## 4. 小 shape 的固定成本怎么压下来的

- **C 号**：把"能不能省一次掩码计算"直接写成 `if constexpr`（`eigh_leaf_small.h:41-46`）：
  ```cpp
    if constexpr (n_ == 64u) {
      AscendC::SetVectorMask<float>(0ULL, 0xFFFFULL);
    } else {
      AscendC::Adds<float,true>(lt_t1,lt_t1,0.0f,16ULL,1,leaf_u_rep1); AscendC::PipeBarrier<PIPE_V>();
    }
  ```
  再加**指令流填充**（`:208-211`，逐字）：
  ```cpp
  #define EIGH_PAD4()   AscendC::PipeBarrier<PIPE_S>();
  #define EIGH_PAD16()  EIGH_PAD4()  EIGH_PAD4()  EIGH_PAD4()  EIGH_PAD4()
  #define EIGH_PAD64()  EIGH_PAD16() EIGH_PAD16() EIGH_PAD16() EIGH_PAD16()
  #define EIGH_PAD256() EIGH_PAD64() EIGH_PAD64() EIGH_PAD64() EIGH_PAD64()
  ```
  最狠的一处在 `eigh_large_stedc_c.h:337-341`：为填某个三路比较的 tie-break 分支，`n_ == 256u` 那支塞了 **6×`EIGH_PAD256()` + 5×`EIGH_PAD64()` + 5×`EIGH_PAD4()` = 1 876 条 `PipeBarrier<PIPE_S>`**（另一支 1 596 条）。这是**逐指令的发射节奏调优**，没有本机 NPU **完全无法验证**，且它是"对着已知形状数出来的"⇒ 不可移植。
- **A 号**：小 shape 用**栈上定长数组**绕开 UB 索引（`op_kernel/linalg_eigh.cpp:1293-1294`：`if constexpr (SOLVE_MODE == 1u) { float work_small[1792]; u8 swap_small[32];`），medium 档另配 `InitScratchPlane(pipe,3u*rows_per_lane,13u,11u,12u)` 这套固定参数。
- **B 号**：`AlignRows`（`op_host/linalg_eigh.cpp:96-107`）把每核行数抬到向量宽度整数倍，让小 shape 的尾块消失；`MinimumTeam` 里还专门给 `n<=25` 留了 `small = 15*n*stride` 的独立预算（`:57`）。

**我们有**：µs 四格的固定成本是 `t0(20)+prep = 5.090+1.381 = 6.471 µs`（AGENTS §0.1），而四格 `tbest` = 5.130/4.527/5.197/4.660 **全部低于它** ⇒ **我们的地板在机身（t0+prep），他们的地板在算法**。他们已经没有"每条查询一次 V→S"这种东西（eigh 是每矩阵一次归约），所以**他们的小 shape 手法不解决我们的病**。

**判定：没有可搬的。** 我们的 1.37×/1.40× 已经落在 eigh 当年"小 shape 1.3–1.6× 能做到"的同一档里（`AGENTS.md` §2.1），继续在小 shape 上抠**没有余量**；要动只能动 `t0(B)` 或 prep，那不是 eigh 教的。

---

## 5. UB 预算的写法（**这条是我们最像、也最危险的一条**）

**C 号：只有两个数，靠形状分派选**（`E/hit_lasth0pe/eigh/op_host/eigh_host_plan.h:100`，逐字）：
```cpp
        pCount, (solver == 0U || solver == 4U) ? 4096U : 48640U,
```
即 16 KB / 190 KB 两档，**整个 tiling 结构体是编译期常量**（`:124-129`）：
```cpp
template <uint32_t CASE_KEY>
struct EighHostPlan {
    static constexpr LinalgEighTilingData value = BuildEighTilingPlan(
        EighCase<CASE_KEY>::N, EighCase<CASE_KEY>::B,
        EighCase<CASE_KEY>::P, EighCase<CASE_KEY>::Solver, EighCase<CASE_KEY>::U);
};
```
**B 号：容量方程 + 倍增搜索**（`E/jnu_op-zxfj/eigh/op_host/linalg_eigh.cpp:55-58`，逐字）：
```cpp
        uint64_t resident=3*dense+((dense+1)/2+7)/8*8+22*t->stride+64+(128+128*(t->stride%128==64))*color;
        if(n>25)resident=std::max<uint64_t>(resident,8192);
        uint64_t small=n>=3 && n<=25?15*n*t->stride:0;
        if ((n <= 25 || rows <= 64) && (resident+wide+128*color+small)*4<=ub) break;
```
`ub` 是 `platform.GetCoreMemSize(CoreMemType::UB, ub)`（`:117`）再**减 16 KB 保留**得来的（`:119-120`：`if (ub <= 16 * 1024) return ge::GRAPH_FAILED;` / `ub -= 16 * 1024;`，注释写明是给 compiler spills 与库 scratch 留的）。
**A 号：从硬上限反解出每核行数**（`E/xdInternet/LinalgEigh/op_host/linalg_eigh.cpp:232-235`，逐字）：
```cpp
    uint64_t fixed_overhead = 1024u + 29u * static_cast<uint64_t>(stride) * sizeof(float);
    uint64_t avail_plane_bytes = (ub_bytes > fixed_overhead) ? (ub_bytes - fixed_overhead) : 0u;
    uint32_t max_rows_per_lane = static_cast<uint32_t>(
        avail_plane_bytes / (2u * static_cast<uint64_t>(stride) * sizeof(float)));
```
kernel 里还有同样的反解（`E/xdInternet/LinalgEigh/op_kernel/linalg_eigh_base_s1.h:196-198`）：
```cpp
        u32 refl_rows = (49152u - 1280u)/stride - n - rows_per_lane - 8u;
        vecs_offset=(n+4u+refl_rows)*stride;
        u32 total_floats=(n==200u)?49152u:((vecs_offset+(rows_per_lane+4u)*stride)+1280u);
```

**我们有**（`ops/radius/v940-c2vec/op_kernel/radius.cpp`）：**只有闸，没有反解** —— `:989`
```cpp
    if (ubEnd > (188u * 1024u)) { return false; }
```
以及一个**两值开关**（`:949-950`）：
```cpp
const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
: (int64_t)GrdChunk<DD>::NB;
```

**判定：写法上他们"反解"、我们"拒绝"；但对我们而言，"照抄反解"会把 NB 解到真界之外 —— 不可搬，且原因很硬。**
我们的绑定约束**不是 UB**，是 `Gather` 的字节偏移表上限（同文件 `:895` 的实测记录）：`//     ① \`Gather\` 字节偏移上限：4864/3840 ⇒ 38904 / 46068 B；**已证上限 = 2047*12 = 24564 B**（v332 NB=2048）`；`:893` 记着 NB=4864/3840 那炮在用例 3 读到 `ACL error 507035`。**拿 UB 预算解出来的 NB 会大于 24564 B 对应的值 ⇒ 直接复现那两次 RE。** 这正是 AGENTS §0.9(a) 那条纪律：一个数出现在闸门里，先算它等于哪个比式 —— 我们这里算过，结果是 `Gather` 表宽，不是 188 KB。

---

## 6. Cube（`Mmad`）用没用、用在哪

- **A 号：0 处**；**C 号：0 处**；**xju：0 处**。
- **只有 B 号用了，且只用在反变换（back-transform），不是精确路径**：`E/jnu_op-zxfj/eigh/op_kernel/eigh_cube_backtransform.h` 里 `MatmulType<TPosition::GM,...>` + 3 份编译期 matmul tiling（`constexpr auto BACK_GRAM_TILING=GetMatmulApiTiling<...>(BACK_GRAM_CFG,131072);`）+ 每个 tile 前后 `CrossCoreSetFlag/WaitFlag`。门在 host（`op_host/linalg_eigh.cpp:79-95`）：
  ```cpp
        uint32_t USE_CUBE = (n > 25 && t->stride >= 64 && t->stride % 64 == 0 && padded >= 16) ? 1u : 0u;
        if (USE_CUBE && t->stride >= 384) USE_CUBE = 2u;
  ```
  并且**团队数必须是偶数**才允许（否则强制回 `USE_CUBE=0`），核数按 `SetBlockDim(t->team/2*t->groups)`（`:127-128`）。AIC 侧是一个独立的 `if ASCEND_IS_AIC` 分支（kernel `:2034`），AIV 侧照常。
  ⚠️ **旧文档 `docs/01-…-20261109.md` 说 B 号的 Cube「要求 n>256 ⇒ 本次 12 个用例全部不触发」—— 与提交源码不符**：源码门是 `n>25 && stride>=64 && stride%64==0`。`stride = (n+7)/8*8`（`:39`），所以 64/128/256/512 这些幂次 n 全部**满足**。凡"eigh 的 Cube 从没跑过"的推论，都应视为**未经源码证实**。

**我们有**：全仓无 `Mmad`，且 Radius 是"距离比较 + first-K 截断"，**没有矩阵乘法**。

**判定：没有，也不该搬（无算子可乘）。** 唯一可借的是**形态**："可选加速器放在一条独立 `if constexpr` 分支里，向量路径不依赖它"——这是工程习惯，不是提速手法。

---

## 7. 尾块 / 空 / 退化 shape

- **C 号**：给退化留了**专属 key**（`E/hit_lasth0pe/eigh/op_kernel/eigh_case_traits.h:19-21`）：`template<> struct EighCase<0u> { static constexpr uint32_t N=0u, B=0u, U=0u, P=1u, Solver=4u; };` —— N=0 且 B=0，配 `Solver=4` 走 `SolveGeneralFallback`（kernel `:202-203`）。非法形状在 host 就拒（`op_host/linalg_eigh.cpp:44`）：
  ```cpp
      if (rows <= 0 || rows > 512 || rows != cols) {
  ```
  非 16 倍数时把核数锁成 1（`:126` `maxSafeCores`）。
- **B 号**：`ReadShape` 拒 `n<1||n>512`、`batch>64`（`:34-38`），`MinimumTeam` 解不出就 `return 0` → host `GRAPH_FAILED`（`:68`）；尾块靠 `AlignRows` 把行数抬到 8/64 的整数倍（`:96-107`）。
- **A 号**：`stride==0 || num_aiv==0 || max_rows_per_lane==0` ⇒ `GRAPH_FAILED`（`:229-238`）；`mode 0` 还要非零 workspace（`:201-206`）。
- **xju**：`if (n%8U) blocks=1U;`（`op_host/linalg_eigh.cpp`）——不是补尾，而是"不整齐就少用核"。

**我们有**：契约强制 **未命中槽 `(-1,-1)`、`out` 是 int64、`r=0` 该查询整段 `(-1,-1)`、空 batch 的 ptr 相邻元素相等**，且**四条上传文件 + workspace 严格 0**。我们的退化处理是**必须照常产出**，他们是**host 直接拒**。

**判定：没有可搬的。** 他们的"退化"是 host 侧拒绝（省事且合法，因为 eigh 的形状是自选的）；我们的退化是契约的一部分，必须算完并写出 `(-1,-1)`。两者不是同一个问题。唯一可借的是一个习惯：**每条退化分支都要有独立本地用例**（我们已有 29 用例门禁，继续加即可）。

---

## 8. 「2 个设计覆盖 12 个用例 + 编译期 shape 特化」这句勘误

**代码里唯一出现"2"的地方**是 C 号的档内两连候选：`DispatchScaleTier<1U,4U>` / `<2U,5U>` / `<3U,6U>`（`op_host/linalg_eigh.cpp:154/157/159`），每档 2 个精确预置。把这三家合起来数：

| 谁 | 尺度档界（依据量） | 精确预置数 | key 总数 | 通用兜底？ |
|---|---|---|---|---|
| C | `n<=16` / `n<=64`（**矩阵阶 n**，`:153/156`） | 6（n=16/64/256/15/50/200） | 7 | 有，`ApplyGeneralPlan`（key 0，`Solver=4`） |
| B | 无档界，阈值在**容量方程**里 | 0 | 3 | **没有兜底**：解不出就 `GRAPH_FAILED` |
| A | `n<=32` / `n<=256 && aiv>=10` / else（`:247-252`） | 0（但有 1 个假形状 `n==200 && batch==3 && group_lanes==13`，`:195`） | 6 | 有，mode 0 |
| xju | `n<=25` / `n<=128`（4 个 bool） | 0 | 5 | 有 |

⇒ **"2 个设计覆盖 12 个用例"是对 C 号"每档 2 个预置"或 B 号"2 个 kernel type"的压缩，任何一家都不是"2 个设计"；"编译期 shape 特化"这一半是真的（C 号 n/batch 全立即数，B 号 stride 桶）。**
⚠️ 与之配套的旧文档另一处也要改：**"C 号只认 6 个精确形状、其它 `GRAPH_FAILED`"是错的** —— 未命中走 `ApplyGeneralPlan`（`:143`、`:120-130`），只有 `!geom.valid`（`:150-151`）才失败。

---

## 9. 排序：只准搬一件的话，搬哪件

| # | 手法 | 打哪格 | 预期 | 依据 / 反证条件 |
|---|---|---|---|---|
| **1** | **B 号「对齐宽度分桶 + default 通用实例」**（`tiling_key` 加 1 个 2 bit 桶轴；`switch` 出 3 个 `NB` 实例 + 1 个通用实例） | **c6**（`NB=512` 那档，现为运行时判定；c6 最慢 6.07×，且 `n<8192`、块数多） | `[UNVERIFIED]` 机制明确、量级未知；**保守 0~2%** | 依据：① 我们的 `NB` 现在是**运行时常量**（`radius.cpp:949-950` 依赖 `a.k<64`），而它是循环步长（`:1161` `nbase += NB`）⇒ 桶化后 `nbase += 常量`、`valid` 的 `NB` 比较、掩码 `NB/8` 全部立即数折叠，正是 B 号注释 `:2036-2039` 说的事；② c6 对 NB 敏感有真机证据（`v381-nb512` c6 −20.9%）。**反证**：若 c6 在 `NB` 常量桶下逐格 µs 不变（<0.3 µs），此路作废 |
| 2 | **host 侧"核数是解出来的"**（把我们 `:148-152` 的 `wide_axis ? block_dim : 20` 换成按 `t0(B)+prep+⌈m/B⌉·机身` 求极小） | µs 四格（c1/c7 每 1% 值 0.056 分，c2/c8 值 0.069 分） | `[UNVERIFIED]` c1 −1~2 µs ⇒ 1.37×→1.24×，均分 +0.3~0.6 | 依据：`radius.cpp:117-134` 的 B 扫描注释（c1 B=16 `17.660` vs B=48 `19.687`；c2 B=8 `8.490` vs B=20 `16.873`），AGENTS §0.1 的 `t0(B)` 三点。**反证**：`v1702-bd20all` 已证 ms 格把 40→20 会变慢且 c6 RE ⇒ **只许对 µs 格动，且必须逐格 A/B** |
| 3 | UB 预算反解（A/B 号） | — | **不可搬** | 我们的绑定约束是 `Gather` 24564 B（`:895`），不是 188 KB（`:989`）；按 UB 反解会复现 `ACL 507035` |
| 4 | host 预算 per-core 计划表（C 号 `cores[32]` + `bounds[9]` + `leaf_bounds[33]`，`static_assert(sizeof==1516)`） | 全格 | **可搬，收益≈0** | 省的是**每核一次**的分区算术（per-launch，不是 per-query）；而 c4 一次就 585 µs ⇒ 分母上无感。**反证**：若插桩显示每核分区算术 >1000 cycle 则重估 |
| 5 | 精确 shape 常数表（C 号 `EighCase<KEY>`） | — | **不许搬** | AGENTS §5-7 明令禁止；且 C 号是第三名 |

**结论**：**#1 是唯一"既提高编译期常量密度、又不硬编码具体 shape、且不越我们已证的真界"的形态。** 若 #1 的真机 A/B 落在噪声内，那么本报告的回答就是"**没有值得搬的**"——因为 #2 属于我们自己的 `t0(B)` 标定，不算上届手法；#3/#5 是错的；#4 收益在分母上。

---

## 10. 与 `docs/01-…-20261109.md` 的三处冲突（引用旧文档前先核）

1. **B 号 Cube 门限**：旧文"要求 `n>256`、12 用例全不触发"；源码是 `n>25 && stride>=64 && stride%64==0`（`op_host:79-82`）⇒ 幂次 n 全都满足。
2. **C 号"只认 6 个形状、其它 GRAPH_FAILED"**：源码有 `ApplyGeneralPlan` 兜底（`op_host:143`）。
3. **A 号 mode 5**：旧文说 6 个 mode；host 只发 0-4（`tpl_mode = is_fast200 ? 4 : solve_mode`，`:196`），kernel 的 `SOLVE_MODE==5` 分支（`:1605` 起 `Stage96`）**不可达** —— 是死代码，不是设计。
