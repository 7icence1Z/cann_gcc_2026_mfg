# 04 Radius dtype 只读审计

- 日期：2026-11-18 06:5x（Asia/Shanghai）
- 审计对象：`ops/radius/v218-wrapscan/`（唯一被审变体；全程只读，未改任何已有文件）
- 文件指纹（本轮实测，`Get-FileHash -Algorithm MD5`）：
  - `op_kernel/radius.cpp` 15040 B / **335 行** / md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`（与任务书给的一致）
  - `op_host/radius.cpp` 6165 B / **128 行** / md5 `F7C2757B5FD9BF91AF56F943F950F74E`
  - `op_kernel/radius_tiling.h` 975 B / 20 行；`op_kernel/tiling_key_radius.h` 322 B / 14 行
- 行号口径：本文件所有 `data/statements.md` 行号都是 **raw-LF 口径**（`grep`/`read`/`newline=''`），即 `04 Radius` = L242–L312。

---

## 0. 先给结论（每条都能在下面找到行号与原文）

1. **本 kernel/host 只支持 f32 与 f16，这 4 个提交面文件里 bf16 = 0 处。** dtype 唯一的载体是 tiling 结构体里的一个 `uint32_t isFp16`（`radius_tiling.h:16`），host 在 `op_host/radius.cpp:63` 写它，kernel 在 `op_kernel/radius.cpp:314` 读它。
2. **没有任何 `GlobalTensor<T>` / `SetGlobalBuffer`**（两者计数都是 0）。输入是裸 `GM_ADDR` + `reinterpret_cast`（`op_kernel/radius.cpp:267-271`），16 位路径按 `uint16_t` 读（`:93`、`:245`），32 位路径按 `float` 读（`:103`、`:250`）。
3. **题面允许 bf16**：`data/statements.md:291` 明写「bfloat16 用例由测试框架以 float32 golden 做精度转换后比对」。而同一份题面的输入规格表 `:265/:266` 只列 `float32/float16` ⇒ **表格与正文冲突**，保守应按「存在 bf16 用例」处理。
4. **如果判题端真喂 bf16**：
   - 照**今天的代码**（`isFp16=0`，`:63` 只认 `DT_FLOAT16`）⇒ 会按 **f32** 去解 2 字节/elem 的数据，相邻两个 bf16 被拼成一个 32 位浮点，量级落在 1e±38 的乱数上 ⇒ `d2` 多为 inf/巨大 ⇒ **几乎全不命中**，读数 ≈ 空洞比例（用例 2 口径 ≈ `1/160 = 0.006`，**像 `0.0`**）。
   - 若有人打了「16 位就按 fp16 解」的补丁 ⇒ bf16 的位域被折叠进约 `[1, 2)`（正数）的窄带（见 §2.1 折叠表）⇒ `d2` 是 O(0.1~10) 的量级、`r²` 常为 1 ⇒ 命中率 12%~99%（**永远不会归零**）⇒ 输出**填满但选错**，读数落在 `p=(1+m_j/E)/2 ∈ [0.5, 1.0)`，**像 `0.5` 及以上，不像 `0.0`**。
5. **对实测 0.7125 的判读**：0.7125 落在上面第二档的 `[0.5,1)` 里，**不能用来排除 bf16**；但它离第一档（≈0.006）太远 ⇒ **用例 2 的 dtype 不是「bf16 被我们按 f32 读」**。再叠一条硬事实：用例 2 的算子**跑起来了并给出 precision**，而 `op_host/radius.cpp:100/104` 只声明了 `DT_FLOAT, DT_FLOAT16` ⇒ 它拿到的 dtype 是这两者之一（除非框架做隐式转换 —— **未验证**）。
6. **风险落在用例 3–8**：bf16 若存在，只可能在从未执行的那 6 个用例里，一旦 1/2 通过就会当场翻车。补 bf16 的最小改动见 §4。

---

## 1. 问题一：我们的 kernel / host 到底支持哪些输入 dtype

### 1.1 `op_host/radius.cpp` 里 tiling 是怎么拿到 dtype 的（**拿了**，但只留 1 bit）

拿 dtype 的地方是 `op_host/radius.cpp:41-44`（逐字）：

```cpp
41:         // 数据类型 ⇒ tiling key（DT_X 一维，见 tiling_key_radius.h）。
42:         ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
43:         uint32_t DT_X = static_cast<uint32_t>(dtype_x);
44:         ASCENDC_TPL_SEL_PARAM(context, DT_X);
```

它落进 tiling 的**唯一**一处是 `op_host/radius.cpp:63`（逐字）：

```cpp
63:         tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
```

⇒ **三态被压成两态**：`DT_FLOAT` → 0，`DT_FLOAT16` → 1，**任何第三种 dtype（含 bf16）同样得到 0**，即被当成 f32。

而算子对外声明的 dtype 只有两种 —— `op_host/radius.cpp:98-105`（逐字）：

```cpp
 98:             this->Input("x")
 99:                 .ParamType(REQUIRED)
100:                 .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
101:                 .Format({ge::FORMAT_ND, ge::FORMAT_ND});
102:             this->Input("y")
103:                 .ParamType(REQUIRED)
104:                 .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
105:                 .Format({ge::FORMAT_ND, ge::FORMAT_ND});
```

输出侧 `op_host/radius.cpp:114-117`（逐字）固定 int64：

```cpp
114:             this->Output("out")
115:                 .ParamType(REQUIRED)
116:                 .DataType({ge::DT_INT64, ge::DT_INT64})
117:                 .Format({ge::FORMAT_ND, ge::FORMAT_ND});
```

`op_kernel/tiling_key_radius.h:6-14`（逐字，全文件）把模板轴也钉成 2 项：

```cpp
 6: ASCENDC_TPL_ARGS_DECL(Radius,
 7:     ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
 8: );
 9: 
10: ASCENDC_TPL_SEL(
11:     ASCENDC_TPL_ARGS_SEL(
12:         ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
13:     ),
14: );
```

### 1.2 `op_kernel/radius.cpp` 里有没有按 dtype 分岔的代码

**有分岔，但只有 f32 / f16 两态，且是运行期 bool 而不是编译期特化。** 唯一的 dtype 分发点是 `op_kernel/radius.cpp:314-320`（逐字）：

```cpp
314:     const bool fp16 = (td_.isFp16 != 0u);
315:     const bool d3 = (td_.d == 3u);
316:     if (fp16) {
317:         if (d3) { RadiusRunRange<3, true>(args_); } else { RadiusRunRange<2, true>(args_); }
318:     } else {
319:         if (d3) { RadiusRunRange<3, false>(args_); } else { RadiusRunRange<2, false>(args_); }
320:     }
```

模板参数 `DT_X` 是**装饰性**的：`op_kernel/radius.cpp` 里它只出现 5 次（`:262`、`:297`、`:298`、`:323`、`:331`），全部是模板形参/显式实例化，**函数体里一次都没被引用**（所以拿什么 `DT_X` 传进来都不影响行为）。`ops/radius/v20/NOTES.md` 也自己记了这条设计：「`DT_X` 模板参数**不使用**，按 tiling 的 `isFp16` 运行期分派」。

**bf16 相关符号：全文件 0 处。** 计数方法（实际执行的命令，对 4 个提交面文件各读全文后做大小写不敏感的字面匹配）：

```powershell
python -X utf8 -c "import re,io; t=io.open(FILE,encoding='utf-8',newline='').read(); print(len(re.findall(re.escape(TOKEN), t, re.I)))"
```

| token | total（4 文件合计） | kernel | host | radius_tiling.h | tiling_key_radius.h |
|---|---|---|---|---|---|
| `bf16` | **0** | 0 | 0 | 0 | 0 |
| `bfloat` | **0** | 0 | 0 | 0 | 0 |
| `DT_BFLOAT16` | **0** | 0 | 0 | 0 | 0 |
| `C_DT_BF16` | **0** | 0 | 0 | 0 | 0 |
| `IsSameType` | **0** | 0 | 0 | 0 | 0 |
| `if constexpr` | **0** | 0 | 0 | 0 | 0 |
| `GlobalTensor` | **0** | 0 | 0 | 0 | 0 |
| `SetGlobalBuffer` | **0** | 0 | 0 | 0 | 0 |
| `Brcb` | **0** | 0 | 0 | 0 | 0 |
| `Cast(` | **0** | 0 | 0 | 0 | 0 |
| `half` | 7 | 7 | 0 | 0 | 0 |
| `DT_X` | 10 | 5 | 3 | 0 | 2 |
| `isFp16` | 3 | 1 | 1 | 1 | 0 |
| `DT_FLOAT16` | 5 | 0 | 3 | 0 | 2 |

⇒ **「全文件 0 处 bf16」成立**：`bf16` / `bfloat` / `DT_BFLOAT16` / `C_DT_BF16` 全部 0。`half` 的 7 处全是 fp16 的手写位变换 `RadiusHalf2Float`（`:67` 定义，`:94/:95/:246/:247/:248` 调用），与 bf16 无关。

### 1.3 输入被当成什么类型解码（**这里没有 GlobalTensor，问题前提需修正**）

`GlobalTensor` 与 `SetGlobalBuffer` 在这 4 个文件里都是 **0 次**（见上表）。本 kernel 走裸指针路线，入口在 `op_kernel/radius.cpp:323-333`、初始化在 `:266-272`（逐字）：

```cpp
323: template <typename DT_X>
324: __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
325:                                  GM_ADDR workspace, GM_ADDR tiling) {
...
332:     op.Init(x, y, ptr_x, ptr_y, out);
```

```cpp
266:     __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out) {
267:         args_.x = reinterpret_cast<__gm__ uint8_t *>(x);
268:         args_.y = reinterpret_cast<__gm__ uint8_t *>(y);
269:         args_.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
270:         args_.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
271:         args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
```

**真正的类型解码发生在算距离的两个分支里**，而分支完全由 `td_.isFp16` 决定。`op_kernel/radius.cpp:90-112`（逐字）：

```cpp
 90: template <int DD, bool FP16>
 91: __aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
 92:     if (FP16) {
 93:         __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
 94:         float a0 = RadiusHalf2Float(p[0]) - y0;
 95:         float a1 = RadiusHalf2Float(p[1]) - y1;
 96:         float d2 = a0 * a0 + a1 * a1;
 97:         if (DD == 3) {
 98:             float a2 = RadiusHalf2Float(p[2]) - y2;
 99:             d2 = d2 + a2 * a2;
100:         }
101:         return d2;
102:     }
103:     __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
104:     float a0 = p[0] - y0;
105:     float a1 = p[1] - y1;
106:     float d2 = a0 * a0 + a1 * a1;
107:     if (DD == 3) {
108:         float a2 = p[2] - y2;
109:         d2 = d2 + a2 * a2;
110:     }
111:     return d2;
112: }
```

查询点 `y[i,:]` 的读取同构，`op_kernel/radius.cpp:240-254`（逐字）：

```cpp
240:         // 查询行 y[i, :]
241:         float y0 = 0.0f;
242:         float y1 = 0.0f;
243:         float y2 = 0.0f;
244:         if (FP16) {
245:             __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
246:             y0 = RadiusHalf2Float(yh[0]);
247:             y1 = RadiusHalf2Float(yh[1]);
248:             if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
249:         } else {
250:             __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
251:             y0 = yf[0];
252:             y1 = yf[1];
253:             if (DD == 3) { y2 = yf[2]; }
254:         }
```

⇒ **结论**：`isFp16=1` 时按 IEEE half（fp16）解 16 位；`isFp16=0` 时按 fp32 解 32 位。**没有第三条路**。fp16→fp32 是自写位变换 `RadiusHalf2Float`（`:67-87`，注释 `:66` 称已对 0x0000~0xFFFF 全部 65536 个输入与 numpy 对拍一致）。

---

## 2. 问题二：如果判题端喂 bf16 会怎样（逐行推理 + 定量）

### 2.1 第一步：bf16 的内存布局，以及「按 fp16 解」得到什么

bf16 = 1 符号位 + 8 位指数（bias 127）+ 7 位尾数，是 fp32 的**高 16 位**（低位截断；判题框架按 `:291` 用 float32 golden 转精度，等价于把 fp32 RNE 舍入到 bf16）。fp16 = 1 符号位 + 5 位指数（bias 15）+ 10 位尾数。

把同一个 16 位模式改按 fp16 解，字段被重新切分（记 bf16 的 8 位指数为 `E8`、7 位尾数为 `m7`）：

```
fp16.exp5   = E8 >> 3                （取 E8 的高 5 位）
fp16.mant10 = ((E8 & 7) << 7) | m7
解出来的值   = sign × 2^(exp5-15) × (1 + mant10/1024)
```

**这条公式是整节的关键**：`exp5` 只由 `E8>>3` 决定 ⇒ 真实数值每跨 **8 个二进指数（= 8 倍）** 才换一档，档内的 3 位又被塞进尾数 ⇒ 「真实的宽动态范围」被**折叠**进极窄的几档。

实测折叠表（float32 → bf16（RNE）→ 按 fp16 解，`bits` 为 bf16 位模式）：

| 真实值 v | bf16 bits | 按 fp16 解出的值 | 倍数 |
|---|---|---|---|
| 0.0 | 0x0000 | 0.0 | — |
| 2^-8 = 0.00390625 | 0x3B80 | 0.9375 | 240× |
| 2^-7 = 0.0078125 | 0x3C00 | 1.0 | 128× |
| 2^-5 = 0.03125 | 0x3D00 | 1.25 | 40× |
| 2^-3 = 0.125 | 0x3E00 | 1.5 | 12× |
| 0.5 | 0x3F00 | 1.75 | 3.5× |
| 1.0 | 0x3F80 | **1.875** | 1.875× |
| 2.0 | 0x4000 | 2.0 | 1× |
| 8.0 | 0x4100 | 2.5 | 0.31× |
| 64.0 | 0x4280 | 3.25 | 0.05× |
| 256.0 | 0x4380 | 3.75 | 0.015× |
| 512.0 | 0x4400 | 4.0 | 0.008× |
| 1e-30 | 0x0DA2 | 0.0003438 | 3.4e26× |
| 1e30 | 0x714A | 10832 | 1.1e-26× |

区间级结论（200001 点数值扫描实测）：

- `x ∈ [0, 1]` ⇒ 折叠到 `[0.0, 1.875]`（**128 倍的跨度被压成 1.875 倍**）
- `x ∈ [-1, 1]` ⇒ `[-1.875, 1.875]`（符号位保留，负坐标不会与正坐标合并）
- `x ∈ [0, 10]` ⇒ `[0.0, 2.5625]`；`x ∈ [0, 100]` ⇒ `[0.0, 3.3906]`；`x ∈ [1, 256]` ⇒ `[1.875, 3.75]`

**是不是 NaN / Inf / 次正规？** 逐条位域判定（不是猜）：

- `exp5 = 31`（inf/NaN）⇔ `E8 ∈ [248,255]` ⇔ 真实值 `|v| ≳ 2^121 ≈ 2.66e36`。点云坐标达不到 ⇒ **判题数据上基本不可能出 NaN/Inf**（实测 `v = 2^121` 确实变 inf，`v = 2^120` 还是 61440 的有限大数）。
- `exp5 = 0`（fp16 次正规/零）⇔ `E8 ≤ 7` ⇔ `|v| ≲ 2^-119`。只有「真实值本身是 0 或 f32 次正规」才落到这里；此时解出的是 fp16 次正规数（实测 1e-30 → 3.4e-4，量级 1e-4），`RadiusHalf2Float` 的次正规分支（`:71-81`）会正确还原，**不会变 0、也不会出 NaN**。
- 其余（几乎全部真实数据）都落在**正规数**档，值域约 `[0.5, 8]`（按 8 倍一档折叠）。

### 2.2 第二步：`d2` 会变成什么量级

`d2 = Σ_d (x̂[j,d] - ŷ[i,d])²`，而 `x̂, ŷ` 都被折叠进 `[0.5, 8]` 这个窄带（纯正坐标）或 `±1.875`（含负坐标）。因此：

- 单维差 `|x̂-ŷ|` 上界 ≈ 折叠带宽度：`[0,1]` 数据 ⇒ ≤ 1.875；`[-1,1]` ⇒ ≤ 3.75；`[0,100]` ⇒ ≤ 3.39。
- `d2` 上界 = `D × 带宽²`：D=3、`[0,1]` 数据 ⇒ `≤ 3 × 1.875² ≈ 10.5`；`[-1,1]` ⇒ `≤ 3 × 3.75² ≈ 42`。
- 典型量级 O(0.1 ~ 10)，**与真实距离完全脱钩**（真实距离可以是 1e-6 也可以是 100）。

判题默认 `r = 1.0`（`data/statements.md:277`「| r | float | 1.0 | 搜索半径 |」），`r² = 1`，而折叠后的 `d2` 恰好落在同量级：

> **`d2 <= r*r` 既不会「大面积不命中」也不会「全部命中」，而是落在一个中间命中率上（我实测的 36 格扫描里是 0.4% ~ 100%，典型 5% ~ 99%）。**

**这一点很重要，因为它直接否掉了「bf16 ⇒ 全空」的直觉。** 真正的「全不命中」只会出现在真实坐标跨度 `≫ r`（例如 `[0,100]` 数据 + `r=1`）的时候 —— 而那时候 golden 自己也稀疏。

### 2.3 第三步：输出会变成什么样 —— 用 `p` 模型定量

判分口径（`AGENTS.md` §0.0c）：逐元素，`D = 2E`，`E = M × max_num_neighbors` 个槽、每槽 2 个元素（`row0 = i`、`row1 = j`）；题面 `:257/:269/:310` 规定未命中槽 = `(-1,-1)`。按任务书给的模型：

```
p = (2e + u + m_j) / (2E)
  e   = 两边都是 (-1,-1) 的槽        （双方都没填）
  u   = 两边都非空的槽               （覆盖面对上）
  m_j = 其中 row1（即 j）也对上的槽   （选对上）
  row0 = i 恒对                     ⇒ 每个槽的 row0 白送 1 分
```

#### 情形 A（今天的真实路径）：bf16 被当 **f32** 解 ⇒ 读数**像 0.0**

`isFp16` 只在 `dtype_x == ge::DT_FLOAT16` 时为 1（`op_host/radius.cpp:63`）⇒ bf16 得到 `isFp16 = 0` ⇒ kernel 走 `:103` / `:250` 的 `float` 路径，把 **2 字节/elem 的缓冲区当 4 字节/elem 读**。第 `j` 个「点」实际是第 `2j`、`2j+1` 两个 bf16 拼起来：指数位来自相邻元素的尾数，**与任何真实数值无关**，量级在 `1e±38` 上乱跳，`(x̂-ŷ)²` 大量上溢成 `inf`。

⇒ 命中率 ≈ 0 ⇒ `u = 0`、`m_j = 0`，只剩双方都空的 `e` 个槽还在对：

> **`p = 2e/(2E) = e/E = golden 的未填充比例 = 1/160 = 0.00625`**（用例 2 口径，`build/audit186` 实测 golden 填充率 99.375%）⇒ 读数 ≈ `0.00625`，**看起来就是 `0.0`**。

#### 情形 B（若把 16 位一律按 fp16 解）：读数**像 0.5 及以上**

因为折叠后 `d2` 与 `r²` 同量级（§2.2），命中率是中间值；只要「每查询命中数 ≥ K」（密集数据下成立），我们就会**把 K 个槽全部填满**，只是填的 `j` 是折叠空间的顺序、不是 golden 的：

```
u = E（两边都填满，覆盖全对），e = 0
⇒ p = (0 + E + m_j) / (2E) = (1 + m_j/E) / 2  ∈ [0.5, 1.0)
   m_j = 0      ⇒ p = 0.5       （填满但 row1 全错）
   m_j = 0.425E ⇒ p = 0.7125    ← 与实测用例 2 完全同值
```

反向情形（我们过度填充、golden 稀疏，例如真实坐标 `[0,100]` 配 `r=1`）时 `u` 变小、`e = 0`，`p = (u+m_j)/(2E) ≤ 0.5` 可以一路掉到 0 —— 但那要求 golden 自己也很空，**与「用例 2 golden 填充 99.375%」不符**。

#### 数值复现（`tools/radius_ref.gen_case` 造数据 + 自写 numpy 复刻 v218 语义）

单变量：**只改 dtype 解码**，窗/扫描序/剔除/K 全部固定（符合纪律 10 的「唯一变量」）。`p` = 两边输出的逐元素一致率（= 判分口径）。

| 数据分布 | D | r | golden 填充率 | 我们的填充率 | 命中率(真 / fp16误读) | **p** |
|---|---|---|---|---|---|---|
| [0,1] | 3 | 1.0 | 1.00 | 1.00 | 0.906 / 0.989 | **0.8823** |
| [0,1] | 2 | 1.0 | 1.00 | 1.00 | 0.978 / 0.996 | **0.9344** |
| [-1,1] | 3 | 1.0 | 1.00 | 1.00 | 0.268 / 0.120 | **0.5458** |
| [-1,1] | 2 | 1.0 | 1.00 | 1.00 | 0.491 / 0.246 | **0.5490** |
| [-0.5,0.5] | 3 | 1.0 | 1.00 | 1.00 | 0.906 / 0.120 | **0.5052** |
| [0,10] | 3 | 1.0 | 0.20 | 1.00 | 0.004 / 0.920 | **0.0990** |
| [0,100] | 3 | 1.0 | 0.00 | 1.00 | 0.000 / 0.767 | **0.0000** |
| [0,100] | 2 | 1.0 | 0.01 | 1.00 | 0.000 / 0.881 | **0.0052** |

（完整 36 格扫描：`p` 范围 `[0.0000, 1.0000]`、中位数 `0.5068`。逐格数据见本轮 stdout，未落盘。）

⇒ **回答任务书的判别问题**：

> **问「按现在的代码跑」——像 `0.0`（≈0.006）。**
> **问「把 16 位按 IEEE half 解」——像 `0.5` 及以上，永远不像 `0.0`**（只要 golden 密集填充，`p ≥ 0.5` 是结构性的，与 `E` 无关）。

### 2.4 这两档对「用例 2 = 0.7125」意味着什么

- 0.7125 **在**情形 B 的 `[0.5,1)` 内（对应 `m_j/E = 0.425`）⇒ **单靠这个读数排除不掉 bf16 误读**。
- 0.7125 **不在**情形 A 的 ≈0.006 上（差 100 倍以上）⇒ **可以排除「bf16 被当 f32 读」这一支**。
- 再加一条与读数无关的硬约束：`op_host/radius.cpp:100/104` 只声明 `DT_FLOAT, DT_FLOAT16`，而用例 2 的算子**确实跑起来并给出了 precision**（`build/shotlog.tsv` 里 40+ 行都有用例 2 读数）⇒ 用例 2 的 dtype 是 f32 或 f16（除非框架做了隐式转换，**未验证**）。

⇒ **判读：用例 2 大概率不是 bf16；真正的 bf16 风险在从未执行的用例 3–8。**

---

## 3. 问题三：题面怎么说 dtype（L242–L312 内的原文）

### 3.1 明文提到 bf16 的唯一一行 —— `data/statements.md:291`（逐字）

```
291: 参考实现以 numpy 编写（`radius.py` 的 `impl` 函数），float32 / float16 原生支持；bfloat16 用例由测试框架以 float32 golden 做精度转换后比对。索引类输出（int64）要求与 golden 逐位一致。
```

⇒ **题面允许 bf16**：它不是「不支持」，而是「存在 bf16 用例，由框架用 float32 golden 做精度转换后比对」。这句是**本仓 8 个算子题的通用模板**（同一句话也出现在 `:355`、`:413`、`:476`、`:545`、`:617`、`:690`），对本算子同样生效。

### 3.2 输入输出规格表 —— `data/statements.md:263-269`（逐字）

```
263: | 张量 | 形状 | 数据类型 | 含义 |
264: |------|------|---------|------|
265: | x | (N, D) | float32/float16 | 参考点集 |
266: | y | (M, D) | float32/float16 | 查询点集 |
267: | ptr_x | (Rx) | int64 | x 的 batch 边界，Rx = Bx+1，单调不减且 ptr_x[Bx] = N；单 batch 传 [0, N] |
268: | ptr_y | (Ry) | int64 | y 的 batch 边界，Ry = By+1，单调不减且 ptr_y[By] = M；单 batch 传 [0, M] |
269: | out | (2, E) | int64 | 定槽位索引对，E = M×max_num_neighbors（查询 i 独占槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)）：row 0 = 查询索引，row 1 = 参考 x 索引；未命中槽位 = (-1, -1) |
```

### 3.3 其余与数值精度有关的原文

```
253:   按 j = x 批内起始序号升序扫描，d2 = ||x[j] - y[i]||^2（float32 计算）
277: | r | float | 1.0 | 搜索半径 |
310: **禁止事项**：禁止回退到 CPU；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；禁止未命中槽位填充 (-1, -1) 以外的值（含 0）。
```

（`:308` 讲的是分块/带宽与「batch 边界要避免跨 batch 配对」，不含 dtype 语句，故不整段引。）

### 3.4 判断

| 对象 | 规格表怎么说 | 题面是否允许 bf16 |
|---|---|---|
| `x` | `:265` `float32/float16` | 表里**没有** bf16；但 `:291` 说 bf16 用例存在 |
| `y` | `:266` `float32/float16` | 同上 |
| `out` | `:269` `int64` | 与输入 dtype 无关，**恒 int64** |
| 内部计算 | `:253`「`d2 = ...`（float32 计算）」 | bf16 要先无损展成 float32 再算，与 f16 同构 |

### 3.5 一条加强判断的对照（题面自己泄露的差别）

- 03（上一题）的任务要求 `data/statements.md:235`（逐字）：「针对不同 N、M、nsample 以及 **float32/float16 两种输入数据类型**，设计算子逻辑，保证 int32 索引与 CPU Reference 逐元素一致（atol = 0、rtol = 0）。」，且 `:227` 逐字：「**每种数据类型的 9 组测试**分别传入上表中的 radius 和 nsample，不使用默认值代替 Case 中的属性。」
- 04 Radius 的同一位置 `data/statements.md:306`（逐字）：「针对不同 **shape 维度**，设计算子逻辑，保证算子精度正确（结果满足测试用例中规定的 atol / rtol；索引类输出需逐位一致）。」

⇒ **04 全段（`:242-312`）没有任何「两种数据类型」的限定，也没有「每种 dtype 各 N 组」的分配说明** —— 提到数据类型的只有 `:263` 的表头列名、`:265/:266` 的 `float32/float16` 单元格、`:291` 的 bf16 句。`04` 的 `用例=8`（`:242`）也没说怎么按 dtype 分。
⇒ 所以 **bf16 出现在 04 的 8 个用例里这件事，题面本身排除不掉**（它反而明说 bf16 用例存在）。这比「表格只列 f32/f16」这一条更值得警惕。

⇒ **冲突是真实的**：规格表只列 f32/f16（`:265/:266`），正文却说有 bf16 用例（`:291`）。两种读法都站得住；**保守做法 = 支持 bf16**（补它的成本远低于 3–8 用例因 dtype 崩掉的成本）。
⇒ 题面对 `out` 的 dtype 约束是**硬约束且与 x/y 无关**：`int64`（`:269`），且「未命中槽位 = `(-1, -1)`」（`:269`、`:310`）。

---

## 4. 问题四：要补 bf16，最小改动是什么（**只给方案，未动任何代码**）

### 4.1 需要改的文件与逐处改点

提交面只有 4 个文件（`AGENTS.md` §3），bf16 一个都跑不掉，**至少要动 3 个，实际是 4 个**：

| 文件 | 行号 | 现状（逐字） | 改什么 |
|---|---|---|---|
| `op_kernel/tiling_key_radius.h` | `:7` | `ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),` | 追加 `C_DT_BF16` |
| 同上 | `:12` | `ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),` | **两处都要加**，否则 tiling key 查不到 |
| `op_host/radius.cpp` | `:100` / `:104` | `.DataType({ge::DT_FLOAT, ge::DT_FLOAT16})` | 追加 `ge::DT_BFLOAT16` |
| 同上 | `:101` / `:105` | `.Format({ge::FORMAT_ND, ge::FORMAT_ND});` | **必须同步补成 3 项**（`.DataType` 与 `.Format` 列表长度要配对） |
| 同上 | `:63` | `tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;` | 改成三态写码 |
| `op_kernel/radius_tiling.h` | `:16` | `uint32_t isFp16;    // 1 = x/y 为 float16，0 = float32` | **新增字段**（见 4.2） |
| `op_kernel/radius.cpp` | `:314-320` | 两态 `if (fp16)` 分派 | 三态分派 |
| 同上 | `:92-101` | `if (FP16) { ... uint16_t ... }` | 加 bf16 分支 |
| 同上 | `:244-249` | y 的 fp16 读取 | 加 bf16 分支 |

**bf16→f32 的解码本身是零成本的一行**（不需要查表、不需要新函数）：bf16 就是 fp32 的高 16 位，所以

```cpp
RadiusBitsToFloat(static_cast<uint32_t>(h) << 16)   // h 为 bf16 的 16 位；RadiusBitsToFloat 已有（:59）
```

**这是 bf16 与 fp16 的本质区别**：fp16 必须走 `RadiusHalf2Float` 的 65536 分支位变换（`:67-87`），bf16 只移 16 位、无舍入、无次正规处理，**零风险**。

### 4.2 是不是「kernel 加一个分支」就够？—— **不够，必须加 tiling 字段**

理由（全部可用现有行号支撑）：

1. 现在 host 与 kernel 之间**只有一个 dtype 载体**，就是 `radius_tiling.h:16` 的 `uint32_t isFp16`，语义是 bool（注释逐字：`1 = x/y 为 float16，0 = float32`）。
2. kernel 侧唯一的分发判据是 `radius.cpp:314` 的 `const bool fp16 = (td_.isFp16 != 0u);` —— 它把**任何非 0 值**都归到 f16、0 归到 f32。若 host 硬塞 `isFp16 = 2`，这一行会把它当 **f16**，**静默错**，不会有任何编译错误。
3. `DT_X` 这个模板参数**不能替代它**：`radius.cpp` 的 `DT_X` 只出现在 `:262/:297/:298/:323/:331` 的模板形参上，函数体从未引用 ⇒ 它在 kernel 里是死参数（`ops/radius/v20/NOTES.md` 亦记「`DT_X` 模板参数不使用」）。

**字段名建议**（追加在结构体**末尾**，符合 `radius_tiling.h:8` 自己定的 ABI 规则「加字段一律追加在末尾，且 host 与 kernel 必须同一份」）：

```cpp
    uint32_t dt;      // 0 = float32, 1 = float16, 2 = bfloat16   ← 新加，放在 r 之后
```

保留 `isFp16` 不动（旧值仍可用），kernel 侧改成 `const uint32_t dt = td_.dt;` 三分派；host 侧 `:63` 附近写 `tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u);`，并让 `isFp16 = (dt == 1u)`。这样**旧路径逐位不变**（dt/isFp16 默认都是 0 = f32）。

**代价**（`AGENTS.md` §3 的编译悬崖 390 KB，本 kernel 仅 15040 B）：模板实例从 4 个（2 维 × 2 dtype）变 6 个（2 维 × 3 dtype）⇒ 体量涨约 50%，仍在安全区。若不想加实例，可把模板参数 `bool FP16` 改成 `int DT`，实例数相同但少一份重复源。

### 4.3 不改代码也能验证吗 —— 本地**不能**，但仓里有**一个现成探针**可以

#### (a) `tools/radius_hostsim.py`：只认 f16/f32，喂 bf16 会直接报错退出

```
662:     c.fp16 = (t[5] == "f16");
677:     const int64_t isz = c.fp16 ? 2 : 4;
678:     if ((int64_t)c.xbuf.size() != c.N * c.D * isz) {
679:         fprintf(stderr, "x 字节数 %lld != N*D*isz %lld\n", ...
```

⇒ dtype 字符串只有「等于 `f16`」与「其它」两种；`bf16` 落进「其它」= f32 分支（4 B/elem），而真正的 bf16 缓冲是 2 B/elem ⇒ 在 `:678` 的字节数校验就被打回。`:380/:383` 的实例化也只有 `run_kernel<D,true>` / `run_kernel<D,false>` 两态。**结论：hostsim 今天无法接收 bf16 输入。**

#### (b) `tools/radius_ref.py`：连用例都造不出 bf16

```
226: DTYPES = ('f32', 'f16')
910:     if dtype not in DTYPES:
911:         raise ValueError(f'dtype must be one of {DTYPES}, got {dtype!r}')
```

同类校验还有 `:1028-1029`、`:1065`。⇒ 本地 numpy 参照/用例生成器**结构性不支持 bf16**（`build/cellrank/cases_*.json` 4 个文件 700 条实测 dtype 直方图 `{'f32': 564, 'f16': 136}`，`bf16` **0 条**，与任务书给的一致）。

#### (c) `tools/pre_submit.py`：完全不看 dtype

`dtype|bf16|float16|FLOAT16` 的匹配数 = **0**（文件 8864 B，顶层只有 `run`/`main`/`bad`/`good` 四个函数）。⇒ 门禁**既不会拦你加错 dtype，也不会替你验证 dtype**；dtype 改动在本地是无门禁的裸奔区。

#### (d) 唯一「不改代码」的验证路径：发仓里现成的 dtype 探针 `ops/radius/v20`

这个包**已经写好了**。host 记三档 dtype 码，`ops/radius/v20/op_host/radius.cpp:63-65`（逐字）：

```cpp
63:         tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
64:         // [v20 探针] 三档 dtype 码
65:         tiling->dt = (dtype_x == ge::DT_FLOAT) ? 0u : ((dtype_x == ge::DT_FLOAT16) ? 1u : 2u);
```

字段在 `ops/radius/v20/op_kernel/radius_tiling.h:17-19`（逐字）：

```cpp
17:     // [v20 探针] dtype 码：0 = fp32，1 = fp16，2 = 其它（bf16 等）。
18:     //   默认 0 ⇒ 本地模拟器不过 SetTiling 时行为不变。
19:     uint32_t dt = 0u;    // 1 = x/y 为 float16，0 = float32
```

kernel 真的读了它，`ops/radius/v20/op_kernel/radius.cpp:284-296`（逐字）：

```cpp
284:     // [v20 探针] dtype 既非 fp32 也非 fp16 ⇒ 整段 (-1,-1)。对上的元素数 = golden 的未填充槽位 ×2。
285:     if (td_.dt == 2u) {
286:         __gm__ int64_t *o0 = args_.o0;
287:         __gm__ int64_t *o1 = o0 + static_cast<int64_t>(td_.m) * static_cast<int64_t>(td_.k);
288:         const int64_t kk = static_cast<int64_t>(td_.k);
289:         for (int64_t i = args_.q0; i < args_.q1; ++i) {
290:             for (int64_t c = 0; c < kk; ++c) {
291:                 o0[i * kk + c] = -1;
292:                 o1[i * kk + c] = -1;
293:             }
294:         }
295:         return;
296:     }
```

⇒ **发射 `ops/radius/v20` 就等于量一次「判题端这套用例的 dtype 码是不是 0/1」**：

- 读到 ≈ `0.7125`（或与既有 case 相同的正常值）⇒ dtype 是 f32/f16，**bf16 假设当场作废**。
- 读到 ≈ `2 × golden 未填充比例` = `2 × 1/160 = 0.0125`（用例 2 口径）⇒ dtype 落进第 3 档，**判题端确实喂了非 f32/f16**，bf16 支持必须补。

⚠️ **但这一炮从未发射过**：`build/shotlog.tsv` 里没有 variant 字段等于 `v20` 的行（按 tab 切分、精确前缀匹配筛过，0 行）⇒ 这个探针**造好了但没用**。这是本次审计里最值得马上兑现的一条。

---

## 5. 未验证 / 不敢下结论的

1. **判题框架对未声明 dtype 的行为**：`op_host/radius.cpp:100/104` 只声明 f32/f16。若判题端真送 bf16，是「框架报错、算子根本不跑」还是「框架静默转换/放过」，本地无任何证据，**未验证**。这决定了 §2 的 A/B 哪一支会真实发生。
2. **用例 2 的真实 dtype**：只证明了「不是 bf16 被当 f32 读」（0.7125 vs 预期 0.006），以及「跑起来了 ⇒ 走的是已声明两档之一（除非框架隐式转换）」。到底是 f32 还是 f16，**未验证**；本地没有从 precision 反解 dtype 的仪器（v20 探针可以，但没发过）。
3. **0.7125 与 bf16 折叠模型只是「区间相容」**：0.7125 对应 `m_j/E = 0.425`，36 格扫描里确实见到 `0.5~0.93` 的一整片值，但**这不构成对 bf16 的支持**（任何「填满但 row1 部分对」的解释都落在同一区间）。按纪律 2，中间值只能排除、不能证明。
4. **bf16 是否真在 3–8 里**：题面 `:291` 说有 bf16 用例，但没说 shape、也没说 8 个用例的 dtype 分配（本算子题面**没有**别的题那种「18 组：float32、float16 各 9 组」的说明 —— `:39`、`:122` 属于别的算子）。⇒ bf16 出现在 3–8 的**概率未知**。
5. **bf16 RNE vs 截断**：我按 RNE 造数（与「float32 golden 做精度转换」一致）；若框架用截断，折叠表只差 1 个 bf16 ULP，§2 结论不变（两种都跑过，`p` 变化 < 0.01）。

---

## 附录：命令与计数（可复现）

```powershell
# 1) 4 个提交面文件的 token 计数（§1.2 表）
python -X utf8 -c "import re,io; t=io.open(F,encoding='utf-8',newline='').read(); print(len(re.findall(re.escape(T), t, re.I)))"

# 2) 指纹
(Get-FileHash ops\radius\v218-wrapscan\op_kernel\radius.cpp -Algorithm MD5).Hash
#   -> B2B1D4F8AA337BFDFD45E0F6627F824A
(Get-FileHash ops\radius\v218-wrapscan\op_host\radius.cpp -Algorithm MD5).Hash
#   -> F7C2757B5FD9BF91AF56F943F950F74E

# 3) 折叠表 / 分布扫描 / 36 格 p 扫描：均为 python+numpy 内联运行（不落盘），
#    数据由 tools/radius_ref.gen_case 生成，语义由自写 numpy 复刻 v218（wrap 扫描 + first-K + d2<=r*r）。

# 4) 本地用例 dtype 直方图：glob build/cellrank/cases_*.json
#    -> {'f32': 564, 'f16': 136}，bf16 = 0 条
```

**读过的 kernel 片段（先 grep 定位再读小段，未通读）**：`:40-119`（tiling 字段 / 位变换 / RadiusDist2）、`:228-267`（y 读取 + Init）、`:255-335`（分派 + 入口）。其余靠 grep 行号定位。

**只读声明**：本次只新建了本文件 `build/_dtype_audit/REPORT.md`。未执行 `git commit`、未提交判题、未改 `tools/` `data/` `ops/` `docs/` `AGENTS.md`。
