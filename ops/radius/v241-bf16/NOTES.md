# v241-bf16 —— 在 `v218-wrapscan` 上把 bf16 输入接进来

> 底座：`ops/radius/v218-wrapscan`（本赛事当前最优包，用例 1 `Pass 35.653 µs`、用例 2 `precision 0.7125`）。
> **唯一变量 = x/y 的输入 dtype 多支持一种 `bfloat16`。** 扫描窗、环绕起点、first-K 截断顺序、
> `d2 <= r*r` 判据、`(-1,-1)` 填充、`row0/row1` 坐标系、批号前进、`seg` 开关、`k` 截断——全部保持 v218 原样。
>
> 本包**没有提交**（纪律：本轮由 lead 决定发射与否），也**没有**改 `tools/`、`data/`、`docs/`、`AGENTS.md`、
> `build/shotlog.tsv`、`ops/radius/SHOTS.md`。

## 0. 上传件（8 个，全部 LF）

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 16893 | `71FCB5DB39EA69874378685F5E4F60A1` |
| `op_kernel/radius_tiling.h` | 1292 | `2C733EB4E4248980ABE542AA7397C4A0` |
| `op_kernel/tiling_key_radius.h` | 344 | `523A7B56A20F07A04325F8B36EF3FD66` |
| `op_host/radius.cpp` | 6894 | `32F6C70EBE451F2C9DC9E4AB00D1721B` |
| `op_kernel/CMakeLists.txt` | 293 | `A24F638F4D4A7BCC75A0C6B287D9DC67` |
| `op_host/CMakeLists.txt` | 575 | `156A767197B79D52B68AAAED30BCE2D7` |
| `CMakeLists.txt` | 390 | `4B962BF68579A72538511404C5EE7EBF` |
| `README.md` | 391 | `3C478C6942438C923034115991C73624` |

- 8 件合计 **27072 B**；门禁 S2 复核同值。
- 真正的"4 个逻辑文件"（提交面）= 16893 + 1292 + 344 + 6894 = **25423 B**，
  相对 v218 的 15040 + 975 + 322 + 6165 = 22502 B 涨 **+13.0%**；
  离"源码 390 KB ⇒ 编译超时"的悬崖还有 **6.5%**（详见 §4.5-③）。

## 1. 改了什么 / 为什么这么改

### 1.1 唯一变量

**x/y 可以传 `bfloat16`。** 其余一切（语义、输出格式、并行切分、tiling 其余字段的布局）逐位不变。
本地能给出的最强对照是 §4 的 A 组：**13 条 f32/f16 用例 × 核数 {1,3,7} = 39 组输出文件逐字节相同**，
且 36 组（r=0 那条参照不适用）与 `tools/radius_ref.py` 的 `wrap-attrlocal-global-scan` **逐元素相同**。

### 1.2 bf16 为什么必须新开一条解码路径

bf16 的 16 位就是 **fp32 的高 16 位**（1 符号 + 8 指数 + 7 尾数）。所以同一段内存：

| 读法 | 得到的数 | 后果 |
|---|---|---|
| 当 f32 读（4 B/元素） | 两个相邻 bf16 拼成一个 f32 位型 | 数值与真值差几个数量级（§4-B 实测命中率只剩 **0.34–0.58**） |
| 当 f16 位型解码（复用 `RadiusHalf2Float`） | 把 bf16 的指数当 f16 的指数 | 落在 0.5–1.0 量级，**看起来像正常的邻居距离** ⇒ 是最危险的一种错 |
| 当 bf16 解码（本包） | `bits << 16` | 精确、零舍入（16 → 32 位宽是**无损升精度**） |

第三种的实现只有一行（`op_kernel/radius.cpp:92-94`）：

```cpp
__aicore__ inline float RadiusBf16ToFloat(uint16_t h) {
    return RadiusBitsToFloat(static_cast<uint32_t>(h) << 16);
}
```

`RadiusBitsToFloat` 是 v218 已有的函数（`:59`），没有新增任何数值原语。
**必须 `static_cast<uint32_t>` 零扩展**：`uint16_t` 若被提升成有符号再左移 16，符号位会污染指数高位。

### 1.3 为什么不是复用 `isFp16`

`isFp16` 是既有 ABI 字段（`radius_tiling.h:16`），语义是"x/y 是 float16"。把它当 bf16 标志用，
就变成 f16 与 bf16 共用一个布尔位 ⇒ **三态无法区分**，而且会悄悄改掉老 host 的语义。
所以本次**追加**一个字段（`radius_tiling.h:23`），并保证 **`dt == 1` ⇔ `isFp16 == 1`**（host 侧两行同源）：

```cpp
tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;                                    // :63 逐字未动
tiling->dt     = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u); // :66 新增
```

兼容性因此是双向的：

- **新 host + 老 kernel**：老 kernel 不看 `dt`，仍按 `isFp16` 走 ⇒ f32/f16 行为不变；
- **老 host + 新 kernel**：`dt` 恒 0，kernel 在 `:343-345` 用 `isFp16` 还原成 `dt = 1u` ⇒ f16 行为不变（这条回退路径是构造性的，不是"但愿"）。

### 1.4 改动清单（4 个逻辑文件，+73 / −28 行）

| # | 位置 | 改动 | 作用 |
|---|---|---|---|
| 1 | `op_kernel/radius_tiling.h:20-23` | 末尾追加 `uint32_t dt;`（+3 行注释） | host → kernel 传三态 dtype |
| 2 | `op_host/radius.cpp:66` | 新增 `tiling->dt = ...` | 写三态 |
| 3 | `op_host/radius.cpp:101-122` | x/y `.DataType` 追加 `ge::DT_BFLOAT16`；ptr_x/ptr_y/out 的 `.DataType`/`.Format` 补到 3 项 | OpDef 的"支持组合表"必须等长 |
| 4 | `op_kernel/tiling_key_radius.h:7,12` | `C_DT_BF16` 加进 `ASCENDC_TPL_DATATYPE_DECL` / `_SEL` | host `ASCENDC_TPL_SEL_PARAM` 能选中 bf16 |
| 5 | `op_kernel/radius.cpp:89-94` | 新增 `RadiusBf16ToFloat` | bf16 → f32 位变换 |
| 6 | `op_kernel/radius.cpp:96-133` | `RadiusDist2`：`template <int DD, uint32_t DT>`，`if (DT == 1u)` / `if (DT == 2u)` / 否则 f32 | 距离计算的三态解码 |
| 7 | `op_kernel/radius.cpp:137,218,281` | `RadiusScanQuery` / `RadiusRunRange` 同签名三态；5 个 `RadiusDist2` 调用点传 `<DD, DT>` | 常量下传 |
| 8 | `op_kernel/radius.cpp:265-280` | 查询行 `y[i, :]` 的三态解码（f16 / bf16 / f32） | 查询坐标 |
| 9 | `op_kernel/radius.cpp:342-356` | `Process()` 三态分派（含向后兼容回退与越界钳位） | 选 6 个实例之一 |

**没有改的**（这是"单变量"的证据）：`RadiusScanQuery` 的环绕窗口逻辑与 first-K 截断、`RadiusDist2` 里
`d2 = a0*a0 + a1*a1 (+ a2*a2)` 的累加顺序、`d2 <= a.r2` 的比较、`RadiusScanQuery` 的尾部 `-1` 填充、
`SetTiling` 里 `seg = (td.bx > 1u)`、`o1 = o0 + m*k`、`ignoreSame`、`m <= 0 || k == 0` 的早退。

## 1.5 用例 1 的构造性安全（不依赖"但愿"）

**命题：本包不可能把已经 Pass 的用例 1 打坏。** 三层，从强到弱：

1. **v218 的 OpDef 只登记了 f32/f16**（v218 `op_host/radius.cpp:98-105`：`this->Input("x") ... .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})`），
   而用例 1 在 v218 上实测 Pass ⇒ **用例 1 的输入 dtype ∈ {f32, f16}**，不可能本来就是 bf16
   （框架在组合表里找不到 bf16 就不会把 bf16 送进来）。所以新增的 bf16 分支**在被测用例 1 上根本不会被选中**。
2. **若用例 1 是 f32**：`host:63` 给 `isFp16 = 0`、`host:66` 给 `dt = 0` ⇒ `radius.cpp:342-356` 的
   `dt == 2u`（bf16）与 `dt == 1u`（f16）都不命中 ⇒ 走 `RadiusRunRange<DD, 0u>`，
   而 `DT == 0` 那条分支（`:124-132`）**源码逐字等于** v218 的 f32 分支（diff 里该段 0 行变化，见 §2）。
3. **若用例 1 是 f16**：`dt = 1` ⇒ `RadiusRunRange<DD, 1u>`；v218 是 `<DD, true>`。
   `true` 当 `uint32_t` 常量表达式就是 `1`，`DT == 1u` 命中的代码块与 v218 的 `FP16 == true` 代码块**逐字同源**
   （`:101-111` 与 v218 的 `:97-107` 只差模板形参类型）。本地 A 组里 5 条 f16 用例 × 3 个核数 **15/15 逐字节相同**。

⇒ 用例 1 的输出逐位不变，Pass 结论不变。唯一可能在 µs 上体现的是 `Process()` 里多出的 3 行运行期判断
（每次核调用执行一次、不在内层循环里，量级 ~ns）。

## 2. 逐行 diff

`git diff --no-index --numstat`（v218 → v241）：

```
15  10  op_host/radius.cpp
52  16  op_kernel/radius.cpp
 4   0  op_kernel/radius_tiling.h
 2   2  op_kernel/tiling_key_radius.h
```

非语义差异两处，先声明：

- `op_host/CMakeLists.txt`：底座那份文件本身带 **24 处 CRLF**，本包统一规范成 LF（只动行尾、不动内容；
  门禁 A6 只查 4 个主逻辑文件，所以 v218 当年也能过）。
- `tiling_key_radius.h` **末尾没有换行**，与 v218 一致（不额外加）。

### 2.1 `op_kernel/radius_tiling.h`（+4 −0）

```diff
     float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
+    // [v241] 输入 dtype 三态：0 = float32, 1 = float16, 2 = bfloat16。
+    //   ★ 追加在末尾（isFp16 保留不动 ⇒ 旧 host / 旧本地驱动的布局与语义逐位不变）。
+    //   ★ dt == 1 ⇔ isFp16 == 1（host 侧两行同源）；kernel 只按 dt 分派解码路径。
+    uint32_t dt;
 };
```

`sizeof(RadiusTilingData)` 40 B → 44 B。**所有既有字段的偏移一个都没动**（追加在末尾）。

### 2.2 `op_host/radius.cpp`（+15 −10）

```diff
         tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
+        // [v241] dtype 三态（0 = f32, 1 = f16, 2 = bf16）。与上一行同源 ⇒ dt == 1 ⇔ isFp16 == 1。
+        //   ★ 必须在 OpDef 里登记 DT_BFLOAT16，否则 bf16 输入根本进不到这一行。
+        tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u);
```

```diff
-            this->Input("x")
+            // [v241] 每个参数的类型/格式列表 = "支持的数据类型组合表"，同一列对应同一种组合。
+            //   x/y 追加 bf16 ⇒ 其余 3 个参数（ptr_x/ptr_y/out）也必须补到 3 项，否则组合表长度不一致。
+            this->Input("x")
                 .ParamType(REQUIRED)
-                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
-                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
+                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BFLOAT16})
+                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
             this->Input("y")
                 .ParamType(REQUIRED)
-                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
-                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
+                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BFLOAT16})
+                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
             this->Input("ptr_x")
                 .ParamType(REQUIRED)
-                .DataType({ge::DT_INT64, ge::DT_INT64})
-                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
+                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
+                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
             this->Input("ptr_y")
                 .ParamType(REQUIRED)
-                .DataType({ge::DT_INT64, ge::DT_INT64})
-                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
+                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
+                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
             this->Output("out")
                 .ParamType(REQUIRED)
-                .DataType({ge::DT_INT64, ge::DT_INT64})
-                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
+                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
+                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
```

`ptr_x/ptr_y/out` 在三种组合里**都还是 int64**（索引/输出本来就是 int64），补 3 项只是让组合表等长。

### 2.3 `op_kernel/tiling_key_radius.h`（+2 −2）

```diff
 ASCENDC_TPL_ARGS_DECL(Radius,
-    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
+    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16, C_DT_BF16),
 );
 ASCENDC_TPL_SEL(
     ASCENDC_TPL_ARGS_SEL(
-        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
+        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16, C_DT_BF16),
     ),
 );
```

host 侧 `ASCENDC_TPL_SEL_PARAM(context, DT_X)`（`:44`，逐字未动）传的是 `static_cast<uint32_t>(dtype_x)`，
即 `ge::DataType` 的枚举值；`C_DT_*` 就是同一套数值（v218 的 f32/f16 已经这样跑了 40+ 炮）⇒ bf16 只需把第三个候选加进来。

### 2.4 `op_kernel/radius.cpp`（+52 −16）

(a) 新增 bf16 位变换（`RadiusHalf2Float` 之后）：

```diff
+// [v241] bf16 -> fp32：bf16 就是 fp32 的**高 16 位**（fp32 -> bf16 的舍入由框架/golden 侧完成）。
+//   零扩展成 uint32 再左移 16 位即得 fp32 位型 —— 无舍入、无次正规处理、无循环。
+//   ★ 必须先 static_cast<uint32_t> 零扩展；有符号扩展会污染符号位以外的指数高位。
+__aicore__ inline float RadiusBf16ToFloat(uint16_t h) {
+    return RadiusBitsToFloat(static_cast<uint32_t>(h) << 16);
+}
```

(b) `RadiusDist2` 的第二维由 `bool FP16` 换成三态 `uint32_t DT`，**f32 分支原样留在最后当默认**：

```diff
-// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。
-template <int DD, bool FP16>
+// 一对点的平方距离。DD 与 DT 都是编译期常量 ⇒ 内层没有任何运行期分支。
+// [v241] 第二维从 bool FP16 扩成三态 uint32_t DT（0 = f32, 1 = f16, 2 = bf16）。
+//   旧的 true/false 实参仍按 1/0 解释 ⇒ RadiusRunRange<DD, true/false> 逐位不变（本地驱动兼容）。
+template <int DD, uint32_t DT>
 __aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
-    if (FP16) {
+    if (DT == 1u) {
         __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
         float a0 = RadiusHalf2Float(p[0]) - y0;
         ...
         return d2;
     }
+    if (DT == 2u) {
+        // bf16：2 字节/元素，步长与 fp16 相同，只是位域含义不同（fp32 高 16 位）。
+        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
+        float a0 = RadiusBf16ToFloat(p[0]) - y0;
+        float a1 = RadiusBf16ToFloat(p[1]) - y1;
+        float d2 = a0 * a0 + a1 * a1;
+        if (DD == 3) {
+            float a2 = RadiusBf16ToFloat(p[2]) - y2;
+            d2 = d2 + a2 * a2;
+        }
+        return d2;
+    }
     __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;   // ← v218 原文，逐字未动
```

`d2` 的累加顺序（`(a0² + a1²) + a2²`）与 v218 完全一致，**bf16 只改"读进来的是什么数"，不改算术**。

(c) `RadiusScanQuery` / `RadiusRunRange` 同签名三态 + 5 个调用点（4 个 4 点展开 + 1 个标量尾）：

```diff
 // 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
-template <int DD, bool FP16>
+template <int DD, uint32_t DT>
 __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
 ...
         // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
         for (; j + 4 <= jend; j += 4) {
-            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
-            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
-            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
-            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
+            const float q0 = RadiusDist2<DD, DT>(xbase, j + 0, y0, y1, y2);
+            const float q1 = RadiusDist2<DD, DT>(xbase, j + 1, y0, y1, y2);
+            const float q2 = RadiusDist2<DD, DT>(xbase, j + 2, y0, y1, y2);
+            const float q3 = RadiusDist2<DD, DT>(xbase, j + 3, y0, y1, y2);
 ...
         for (; j < jend; ++j) {
-            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
+            const float d2 = RadiusDist2<DD, DT>(xbase, j, y0, y1, y2);
 ...
-template <int DD, bool FP16>
+template <int DD, uint32_t DT>
 __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
 ...
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, DT>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
```

`d2 <= r2`、`o0[slot + cnt] = i`、`o1[...] = abs_j`、`ignSame` 的剔除判断、环绕的两段 `pass` 循环、
收满 `k` 就 `goto radius_done`——**这些行一行都没出现在 diff 里**（numstat 的 16 个删除行全部是
`bool FP16` → `uint32_t DT` 的签名与调用点、`if (FP16)` → `if (DT == 1u)`、以及上面那个 helper 的位置）。

(d) 查询行 `y[i, :]` 三态解码（f16 分支仅是格式化，bf16 是新增）：

```diff
-        if (FP16) {
+        if (DT == 1u) {
             __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
             y0 = RadiusHalf2Float(yh[0]);
             ...
+        } else if (DT == 2u) {
+            __gm__ uint16_t *yb16 = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
+            y0 = RadiusBf16ToFloat(yb16[0]);
+            y1 = RadiusBf16ToFloat(yb16[1]);
+            if (DD == 3) { y2 = RadiusBf16ToFloat(yb16[2]); }
         } else {
             __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;   // ← v218 原文
```

(e) `Process()` 里的三态分派（含向后兼容与钳位）：

```diff
-    const bool fp16 = (td_.isFp16 != 0u);
+    // [v241] dtype 三态分派：0 = f32, 1 = f16, 2 = bf16（td_.dt 由 host 写入）。
+    //   向后兼容：老 host 只写 isFp16（dt 恒 0）时按 isFp16 还原 f16；未知值一律退回 f32 原路径。
+    uint32_t dt = td_.dt;
+    if (dt == 0u && td_.isFp16 != 0u) {
+        dt = 1u;
+    }
+    if (dt > 2u) {
+        dt = 0u;
+    }
     const bool d3 = (td_.d == 3u);
-    if (fp16) {
-        if (d3) { RadiusRunRange<3, true>(args_); } else { RadiusRunRange<2, true>(args_); }
+    if (dt == 2u) {
+        if (d3) { RadiusRunRange<3, 2u>(args_); } else { RadiusRunRange<2, 2u>(args_); }
+    } else if (dt == 1u) {
+        if (d3) { RadiusRunRange<3, 1u>(args_); } else { RadiusRunRange<2, 1u>(args_); }
     } else {
-        if (d3) { RadiusRunRange<3, false>(args_); } else { RadiusRunRange<2, false>(args_); }
+        if (d3) { RadiusRunRange<3, 0u>(args_); } else { RadiusRunRange<2, 0u>(args_); }
     }
```

## 3. 门禁

在共享闸锁（`build/.gate.lock`，`build/_v230_lock.py` 的 `gate_lock`）下**串行**跑，
`PYTHONIOENCODING=utf-8`，日志 `build/_v241_gate.log`（由 `build/_v241_io/run_gate.py` 写）：

```
== 提交前门禁: ops/radius/v241-bf16 (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 27072 B
  OK   [S3] 相对 v218-wrapscan 变化 5 个文件: .../NOTES.md", op_host/radius.cpp", op_kernel/radius.cpp", op_kernel/radius_tiling.h", op_kernel/tiling_key_radius.h"
  OK   [S6] 实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分） ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

- 退出码 0，`RESULT: PASS 可以提交`（本文件落地后又重跑了一次，日志同上）。
- S3 的 5 个文件 = 4 个逻辑文件 + 本 `NOTES.md`。`op_host/CMakeLists.txt` 的 24 处 CRLF 被规范成 LF，
  但 git 在 `core.autocrlf` 下把两边都当 LF，所以它**不出现在 S3 的清单里**（字节确实变了，见 §2 声明）。
- S4 的 `64/519` 与 v218 **同值**（v218 自己也是 64/519）⇒ 那批分歧是"参照内置的题面字面窗假设"，不是本包引入的。

## 3.1 S6 对 dtype 这一维是**零分辨率**（vacuous pass）

**必须写清楚：§3 那个 `S6 OK` 不构成对 bf16 的任何验证。**

- `tools/radius_ref.py` 的语义矩阵（`_build_matrix()`）**没有 dtype 轴**：
  `DTYPES = ('f32', 'f16')`（`radius_ref.py:226`），cell 的 `dtype` 只决定参照怎么把输入扩成 float32；
  `tools/cell_diff.py` 的 plan 也只跑 f32/f16 输入。**矩阵里没有 bf16 这一格，S6 就无从判它。**
- 所以 S6 的 `PASS` 只能读成：**"在 f32/f16 输入上，这个包仍然逐元素等于 `wrap-attrlocal-global-scan`"**
  ⇒ 它证明"没把 v218 的语义改坏"，**不证明 bf16 解对**。
- 它的判定方式还是"包等于矩阵里的哪一格"，一个**语义格**的匹配，不是**数据类型维度**的测试
  ⇒ 拿它当"bf16 已验证"是口径错误。
- bf16 的正确性证据在 §4 的 B 组：**自造 bf16 用例 + 独立 numpy 精确参照（`d2 <= r*r` 逐元素）**，
  以及"v218 在同样输入上只有 0.34–0.58 命中率"这个反证。
- 更一般地说：**S6/S4 是"没回归"的门，不是"新功能对"的门**。本包的"新功能对"完全由 §4-B 承担。

## 4. 证据（A 组无回归 / B 组真分岔 / C 组退化）

全部读数由**私有驱动**产出（`build/_v241_io/run_evidence.py` + `build/_v241_io/REPORT.md`），
**刻意不用**共享的 `tools/radius_hostsim.py` / `build/radius_io.*`：那套工具写固定路径的临时文件、
且其 IO 模式只有 `f32|f16`（`c.fp16` 是布尔），既支持不了 bf16，又存在并发串味（纪律 8.3）。

私有驱动的做法：从两个包的 `op_kernel/radius.cpp` 里抽出 `[CORE-BEGIN]..[CORE-END]` 的**原样代码**，
外层套自己的 `main`，用 `g++ -O1 -std=c++17` 各编一个 exe；**分派代码逐字取自真实 `Process()`**
（脚本里有 `assert real_dispatch in source`，改不动就拒绝出证据），host 侧语义也逐条复刻
（`r2 = (r>0) ? r*r : 0`、`seg = (bx>1)`、`o1 = o0 + m*k`、核数按 `m*bid/bn` 切查询、`m<=0 || k==0` 早退）。
输出缓冲两侧各 64 个 `424242` 哨兵（能否写坏），正文预填 `777`（是否漏写槽位）。

### 4.1 A 组：f32/f16 无回归（13 例 × 核数 {1,3,7} = 39 组）

| 用例 | dtype | E | 覆盖点 | v218==v241（逐字节） | 与参照一致 |
|---|---|---|---|---|---|
| A01_f32_single | f32 | 256 | `bx=by=1` 基线 | 3/3 | 3/3 |
| A02_f16_single | f16 | 256 | `bx=by=1` + f16 | 3/3 | 3/3 |
| A03_f32_bx3by3 | f32 | 256 | `bx=3, by=3`（`seg` 打开） | 3/3 | 3/3 |
| A04_f16_bx3by3 | f16 | 256 | 同上 + f16 | 3/3 | 3/3 |
| A05_f32_k_gt_n | f32 | 112 | `k=16 > n=5` | 3/3 | 3/3 |
| A06_f16_k_gt_n_d3 | f16 | 112 | `k>n` + D=3 | 3/3 | 3/3 |
| A07_f32_m_gt_n | f32 | 800 | `m=200 > n=8` | 3/3 | 3/3 |
| A08_f16_n_gt_m | f16 | 96 | `n=500 > m=3` | 3/3 | 3/3 |
| A09_f32_emptybatch | f32 | 80 | 空 batch（`px=[0,15,15,40]`） | 3/3 | 3/3 |
| A10_f32_r0 | f32 | 40 | `r=0` | 3/3 | 参照不适用 |
| A11_f16_k128 | f16 | 6400 | `k=128`（本项目首次覆盖 `k>64`） | 3/3 | 3/3 |
| A12_f32_n1m1 | f32 | 1 | `n=m=k=1` | 3/3 | 3/3 |
| A13_f16_ignsame | f16 | 300 | `ignore_same_index=1` | 3/3 | 3/3 |

**合计 39/39 组逐字节相同**，其中 36 组还与 `wrap-attrlocal-global-scan` **逐元素相同**（A10 因 `r=0` 时
参照直接返回全 `-1`、而 kernel 用 `r2=0` 会命中 `d2==0` 的重合点，两者口径不同，故只比 v218↔v241——

**注意这是 v218 就有的既有口径差，不是本包引入的**，本包对它的行为逐字节未变）。

### 4.2 B 组：bf16 真实分岔（6 例，自造）

造法：先取随机 fp32，按 RNE 量化成 bf16 位型 `h`；同一份数据写两份用例——
**bf16 用例**（原始位型）与 **f32 孪生**（精确扩宽值 `h << 16` 当 fp32）。于是
"bf16 解码正确" ⇔ "bf16 用例的输出 == f32 孪生的输出"，而后者可以直接和 numpy 参照比。

| 用例 | E | 参照命中槽 | v241(bf16) 命中率 | v241(f32 孪生) 命中率 | **v218 误解码命中率** |
|---|---|---|---|---|---|
| B1 `bx=by=1`, D=2, k=3 | 24 | 11 | **1.000000** | 1.000000 | 0.375000 |
| B2 `by=2`, D=3, k=4 | 64 | 28 | **1.000000** | 1.000000 | 0.335938 |
| B3 `bx=3,by=3`, D=3, k=5 | 60 | 2 | **1.000000** | 1.000000 | 0.466667 |
| B4 `bx=by=1`, D=2, k=6 | 60 | 38 | **1.000000** | 1.000000 | 0.575000 |
| B5 `by=2`, D=3, k=8 | 160 | 39 | **1.000000** | 1.000000 | 0.418750 |
| B6 `bx=by=1`, D=2, k=4 | 24 | 12 | **1.000000** | 1.000000 | 0.437500 |

- **6/6 例：`v241(bf16)` 与 `v241(f32 孪生)` 都逐元素等于 numpy 精确参照**（命中率 1.0，`E = m*k`，分母 `2E`）。
  这就是"bf16 解码零舍入"的直接证据，也是"bf16 不影响语义"的直接证据。
- **6/6 例：v218 在**同一份 bf16 输入**上命中率只有 0.336–0.575（均值 0.4348）**，全部远低于 1
  ⇒ 在 v218 的 `{f32, f16}` 支持面下，bf16 输入**根本不可能跑对**，这条分支是**必需**的，不是"锦上添花"。
- 6 例覆盖：`bx=by=1`（3 例）、`by=2`（2 例）、`bx=3&by=3`（1 例）、D=2/D=3、`k` 从 3 到 8、
  命中稀疏（2 槽）与稠密（38 槽）两端。

### 4.3 C 组：退化输入（7 例 × dtype{f32,f16,bf16} × 核数{1,3} = 42 组）

| 用例 | 退化点 | 42 组结果 |
|---|---|---|
| C1 `bx=0` | `seg=false`，`px` 只有 1 项 | rc=0、哨兵 0 处破损、无 777 残留、与 v218 逐字节相同 |
| C2 `by=0` | `py` 只有 1 项，`(b+1)<a.by` 恒假 | 同上 |
| C3 `n=0` | x 空数组 | 同上 |
| C4 `m=0` | 查询为 0 ⇒ `E=0`、`Process` 早退 | 同上 |
| C5 `k=0` | `E=0`、早退 | 同上 |
| C6 `r=0` | `r2=0`，塞了一对完全重合的点让 `d2==0` 的边被踩到 | 同上 |
| C7 `n=m=0` | 全空 | 同上 |

**合计 42/42 组：`rc=0`、424242 哨兵 0 处破损、777 残留 0 个、且与 v218 逐字节相同。**
（bf16 那 21 组与 v218 相同是预期的：C 组数据全是 0 或完全重合，两种解码都得到同一个数。）

## 4.5 风险

1. **bf16→f32 的精度方向是"升精度、零舍入"，不会引入误差。**
   bf16 的 16 位放进 fp32 的高 16 位、低 16 位补 0 ⇒ **无损**（bf16 的每个值都是 fp32 的精确子集）。
   真正的风险在下一步：`d2` 用 **float32** 累加（与 f32/f16 路径同一套算术），
   若 golden 对 bf16 输入是**在 bf16 精度里累加**（例如把 `d2` 也压成 bf16 再比），那么贴边的
   `d2 <= r*r` 会偶发翻转。**缓解**：我们的做法是"读精确、算 f32"，这在三种 dtype 上是同一套算术 ⇒ 与 f32 结果自洽；
   但**无法**从本地证明 golden 也这样，见 §4.6-③。
2. **`__gm__` 对齐**：bf16 与 fp16 一样按 2 字节步长读 `uint16_t`（`j * DD`）。v218 的 f16 路径在真机
   40+ 炮里从未因对齐报错 ⇒ bf16 走**同一段寻址方式**，只是位变换不同，对齐风险与 f16 **同级**。
   本次没有动 `out`（int64）的写路径，32 B 写粒度那条真机纪律不受影响。
3. **模板实例化 4 → 6 个**（`DD∈{2,3}` × `DT∈{0,1,2}`），编译面变大：
   - kernel 单文件 15040 → **16893 B（+12.3%）**；4 个逻辑文件 22502 → **25423 B（+13.0%）**；
   - 离 390 KB 悬崖还有 **6.5%**，离"404 KB 超时"更远 ⇒ 编译超时风险**低但非零**（bf16 分支是"复制 f16 的取数 + 换成位变换"，
     不是算法级膨胀；`RadiusBf16ToFloat` 会被内联成一条移位）。
   - 若哪天还要加 dtype，建议把"f16/bf16 共用 2 字节取数、只换解码函数"抽象成模板实参，省掉一整份 `RadiusDist2` 副本。
4. **三态分派是运行期判断，但在热路径之外**：`dt` 在 `Process()` 里读一次、选一个 `DD×DT` 实例；
   内层扫描循环里仍然是编译期常量 `DD`/`DT`，**没有任何运行期分支**（沿用 v218 的零偏振设计）。
   代价 = 每核 3 个 `if`（~ns 级），与 v218 的"一次分派"同阶。
5. **`C_DT_BF16` 若在线上 CANN 版本里不存在 ⇒ 编译期失败、8 格全 0**。这是本包唯一的"全灭"风险，见 §4.6-①。
6. **OpDef 组合表从 2 列变 3 列**：若线上框架对"哪些输入允许 bf16"另有校验（例如错误地要求 `ptr_x` 也声明
   `DT_BF16`），可能被拒。判据：`ptr_x/ptr_y/out` 的三种组合里都是 `DT_INT64`，列表长度只表示**组合数**，不是"每个参数都要 bf16"。

## 4.6 未验证项（本地做不到的，全部列出）

1. **`C_DT_BF16` 符号是否存在、数值是否等于 `ge::DT_BF16`**：本仓没有 CANN 头
   （`ascendc/host_api/tiling/template_argument.h` 不在仓库里，也没有安装 CANN）。
   现有证据只有两条：(a) CANN 9.0 官方 API 文档 `ASCENDC_TPL_DATATYPE_DECL` 的取值列表包含 bf16；
   (b) v218 用 `ASCENDC_TPL_SEL_PARAM(context, static_cast<uint32_t>(dtype_x))`（传 `ge` 数值）选 `C_DT_*`
   已经在 f32/f16 上跑了 40+ 炮从未出错 ⇒ 两者是同一套数值。**结论：假设，未实测。**
   - 文档：[atlasascendc_api_07_00011.html](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/API/ascendcopapi/atlasascendc_api_07_00011.html)
2. **线上框架是否真的把 bf16 输入送进来**（而不是先替我们转成 f32，或直接按"不支持"拒绝）：无法本地验证。
   若框架先转 f32，本包退化成 v218（结果仍然对，只是白改）。
3. **golden 对 bf16 的处理方式**（是否也升 f32 再算）：B 组只验证了"升 f32"这一种读法。若 golden 用别的读法
   （比如 bf16 精度累加），B 组的 1.0 仍然成立（我们是精确值），但线上可能贴边翻转。
4. **`ASCENDC_TPL_*` 宏与 6 个实例能否真的编过**：本地只编了 `[CORE-BEGIN]..[CORE-END]` 那段纯标量代码
   （PC 侧 g++），`ASCENDC_TPL_ARGS_DECL/SEL`、`GET_TILING_DATA_WITH_STRUCT`、`KERNEL_TASK_TYPE_DEFAULT`
   **一行都没有编译过**。
5. **`sizeof(RadiusTilingData)` 40 → 44 B 之后，线上 tiling 结构体的长度/序列化是否仍宽松**：
   若框架对 tiling 结构体长度有固定假设（例如按旧版本 memcpy），会读错 `dt`。本地无 CANN 无法验证。
6. **真机性能**：bf16 分支理论上是"同一次 GM 读 + 一次左移 16"，与 f16 同价；未上机。
   ⚠️ 加代码会惩罚没碰的 shape（上届实测），所以真正发射时必须与**同夜重交的 v218 基线**逐格比，不能只比本包自己的 A/B/C。
7. **`bx≠by` 这一维**：本地 A 组有 `bx=3,by=1`（A08）与 `bx=1,by=1/2`，但没有 `bx=2,by=3` 这种"x 批多、y 批少"
   的组合下的 v218↔v241 对照（B 组有 `bx=3,by=3`）。这一维与 dtype 无关（`seg` 只看 `bx`），但没测就是没测。
