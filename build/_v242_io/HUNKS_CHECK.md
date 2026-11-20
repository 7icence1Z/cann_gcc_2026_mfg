# v242-robust 合并正确性断言（build/_v242_io/cmp_hunks.py）

- 底座 `ops/radius/v218-wrapscan/op_kernel/radius.cpp` md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`
- 目标 `ops/radius/v242-robust/op_kernel/radius.cpp` md5 `D600F101038E872BBEB76F64A74E1E9F`
- `op_kernel/radius_tiling.h`：底座 `500DA3238C8F7E409D1BE9A6F48967DA` → 目标 `2C733EB4E4248980ABE542AA7397C4A0`
- `op_kernel/tiling_key_radius.h`：底座 `617ECDA0A215F355F7493123EB2FEFC3` → 目标 `523A7B56A20F07A04325F8B36EF3FD66`
- `op_host/radius.cpp`：底座 `F7C2757B5FD9BF91AF56F943F950F74E` → 目标 `32F6C70EBE451F2C9DC9E4AB00D1721B`

- 合成点 `CE-2  通用 D 块吃下 DT 三态` 落在 v242 `op_kernel/radius.cpp` 第 135-247 行
- 合成点 `CE-1  Process 分派合成 dt×D 九分支` 落在 v242 `op_kernel/radius.cpp` 第 456-481 行

## 正向：源包每个 hunk 在 v242 的落地

| 源包 | 文件 | hunk | v218 行 | 新增行 | 落地 | v242 行（出现次数） |
|---|---|---|---|---|---|---|
| v235-bxfallback | `op_kernel/radius.cpp` | #0 insert | 236-236 | 2 | 逐字节原样 | 371-372（1 处） |
| v235-bxfallback | `op_kernel/radius.cpp` | #1 replace | 237-237 | 1 | 逐字节原样 | 239-239（2 处） |
| v236-dgeneric | `op_kernel/radius.cpp` | #0 insert | 113-113 | 110 | **合成点 CE-2**（见下） | 135-247 |
| v236-dgeneric | `op_kernel/radius.cpp` | #1 replace | 315-315 | 5 | **合成点 CE-2**（见下） | 135-247 |
| v236-dgeneric | `op_kernel/radius.cpp` | #2 replace | 317-317 | 3 | **合成点 CE-2**（见下） | 135-247 |
| v236-dgeneric | `op_kernel/radius.cpp` | #3 replace | 319-319 | 3 | **合成点 CE-2**（见下） | 135-247 |
| v241-bf16 | `op_kernel/radius.cpp` | #0 replace | 89-90 | 11 | 逐字节原样 | 89-99（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #1 replace | 92-92 | 1 | 逐字节原样 | 101-101（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #2 insert | 99-99 | 12 | 逐字节原样 | 108-119（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #3 replace | 116-116 | 1 | 逐字节原样 | 251-251（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #4 replace | 137-140 | 4 | 逐字节原样 | 272-275（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #5 replace | 175-175 | 1 | 逐字节原样 | 310-310（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #6 replace | 197-197 | 1 | 逐字节原样 | 332-332（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #7 replace | 244-244 | 1 | 逐字节原样 | 381-381（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #8 insert | 249-249 | 5 | 逐字节原样 | 386-390（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #9 replace | 255-255 | 1 | 逐字节原样 | 397-397（1 处） |
| v241-bf16 | `op_kernel/radius.cpp` | #10 replace | 314-314 | 9 | **合成点 CE-1**（见下） | 456-481 |
| v241-bf16 | `op_kernel/radius.cpp` | #11 replace | 316-317 | 4 | **合成点 CE-1**（见下） | 456-481 |
| v241-bf16 | `op_kernel/radius.cpp` | #12 replace | 319-319 | 1 | **合成点 CE-1**（见下） | 456-481 |
| v241-bf16 | `op_kernel/radius_tiling.h` | #0 insert | 20-20 | 4 | 逐字节原样 | 20-23（1 处） |
| v241-bf16 | `op_kernel/tiling_key_radius.h` | #0 replace | 7-7 | 1 | 逐字节原样 | 7-7（1 处） |
| v241-bf16 | `op_kernel/tiling_key_radius.h` | #1 replace | 12-12 | 1 | 逐字节原样 | 12-12（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #0 insert | 64-64 | 3 | 逐字节原样 | 64-66（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #1 insert | 98-98 | 2 | 逐字节原样 | 101-102（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #2 replace | 100-101 | 2 | 逐字节原样 | 105-106（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #3 replace | 104-105 | 2 | 逐字节原样 | 109-110（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #4 replace | 108-109 | 2 | 逐字节原样 | 113-114（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #5 replace | 112-113 | 2 | 逐字节原样 | 117-118（1 处） |
| v241-bf16 | `op_host/radius.cpp` | #6 replace | 116-117 | 2 | 逐字节原样 | 121-122（1 处） |

合计 **29 个源包 hunk：逐字节原样落地 22 个（76%），合成点 7 个，落不到 0 个**。

✅ 没有落不到的 hunk。

## 合成点明细（逐行 diff + 逐字节相同行数）

### CE-2  通用 D 块吃下 DT 三态 — `op_kernel/radius.cpp`

原因：v236 的 110 行通用块里 3 个模板头是 `template <bool FP16>`、`RadiusDist2Generic` 体只有 f32/f16 两态。为了同时支持 bf16，必须把这 3 个头改成 `template <uint32_t DT>`、并给距离函数加 f16/bf16 共用 2 字节解码支（否则"D 通用"与"bf16"两个修复正交冲突）。

v242 区间：第 135-247 行（113 行）

源块 110 行 → v242 区间 113 行；其中**逐字节相同 100 行**（差异见下）。

```diff
--- v236-dgeneric hunk 新增侧
+++ v242 实际
@@ -1,3 +1,2 @@
-
 // ======== [v236] 通用 D 路径（运行期 D；只在 D 不属于 {2, 3} 时进入） ========
 //
@@ -12,13 +11,15 @@
 
 // 运行期 D 的平方距离：x 的第 j 行 vs 查询 i 的 y 行（yrow 指向 y[i*D]）。FP16 先无损转 fp32。
-template <bool FP16>
+template <uint32_t DT>
 __aicore__ inline float RadiusDist2Generic(__gm__ uint8_t *xbase, int64_t j,
                                            __gm__ uint8_t *yrow, int64_t d) {
     float d2 = 0.0f;
-    if (FP16) {
+    if (DT == 1u || DT == 2u) {
         __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(xbase) + j * d;
         __gm__ uint16_t *q = reinterpret_cast<__gm__ uint16_t *>(yrow);
         for (int64_t t = 0; t < d; ++t) {
-            const float a = RadiusHalf2Float(p[t]) - RadiusHalf2Float(q[t]);
+            const float xv = (DT == 1u) ? RadiusHalf2Float(p[t]) : RadiusBf16ToFloat(p[t]);
+            const float yv = (DT == 1u) ? RadiusHalf2Float(q[t]) : RadiusBf16ToFloat(q[t]);
+            const float a = xv - yv;
             d2 = d2 + a * a;
         }
@@ -37,5 +38,5 @@
 //   pass 0 = [xb, xe)，pass 1 = [0, xb)，两段共用一个 cnt 与同一个上限 k；
 //   满 k 立即停，剩余槽位补 (-1,-1)。
-template <bool FP16>
+template <uint32_t DT>
 __aicore__ inline void RadiusScanQueryGeneric(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                               __gm__ uint8_t *xbase, __gm__ uint8_t *yrow, int64_t d,
@@ -50,5 +51,5 @@
             const int64_t jbeg = (pass == 0) ? xb : 0;
             for (int64_t j = jbeg; j < jend; ++j) {
-                const float d2 = RadiusDist2Generic<FP16>(xbase, j, yrow, d);
+                const float d2 = RadiusDist2Generic<DT>(xbase, j, yrow, d);
                 if (d2 <= r2) {
                     if (!(ignSame && (j - xb) == (i - yb))) {
@@ -70,5 +71,5 @@
 
 // 一个核负责的查询区间 [q0, q1)：批号二分起头 + 单调前进，xb/xe/yb 的计算与 RadiusRunRange 逐条相同。
-template <bool FP16>
+template <uint32_t DT>
 __aicore__ inline void RadiusRunRangeGeneric(const RadiusCoreArgs &a, int64_t d) {
     int64_t b = 0;
@@ -86,5 +87,5 @@
         b = lo;
     }
-    const int64_t elem = FP16 ? 2 : 4;   // 每个坐标占的字节数（fp16 / fp32）
+    const int64_t elem = (DT == 0u) ? 4 : 2;   // 每个坐标占的字节数（f32 / f16,bf16）
     for (int64_t i = a.q0; i < a.q1; ++i) {
         while ((b + 1) < a.by && a.py[b + 1] <= i) {
@@ -99,11 +100,13 @@
                 xe = a.n;
             } else {
+                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
+                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                 xb = 0;
-                xe = 0;
+                xe = a.n;
             }
         }
         // 查询行 y[i, :] 的起始地址；直接用运行期 D 步进读 GM（不开数组）
         __gm__ uint8_t *yrow = a.y + i * d * elem;
-        RadiusScanQueryGeneric<FP16>(i, xb, xe, yb, a.x, yrow, d, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQueryGeneric<DT>(i, xb, xe, yb, a.x, yrow, d, a.r2, a.k, a.ignSame, a.o0, a.o1);
     }
 }
```

### CE-1  Process 分派合成 dt×D 九分支 — `op_kernel/radius.cpp`

原因：v236 与 v241 的最后一个 hunk 改的是 **同一段 Process 分派**（v218:314-320）。v236 要三态 D（twoD/threeD/其它），v241 要三态 dtype（0/1/2）；两者必须合成为 3x3=9 个 `<DD, DT>` 实例，各自单独照抄都会丢掉对方的修复。

v242 区间：第 456-481 行（26 行）

源块 9 行 → v242 区间 26 行；其中**逐字节相同 9 行**（差异见下）。

```diff
--- v241-bf16 hunk 新增侧
+++ v242 实际
@@ -8,2 +8,19 @@
         dt = 0u;
     }
+    // [v236] 三态分派（底座只有两态：`d3 ? <3> : <2>`）：
+    //   D == 2 / D == 3 → 与 v218 **同一个**模板实例（<2> / <3>），逐字节不动；
+    //   其余 D（D == 1 或 D >= 4）→ 通用标量路径（运行期 D），修掉"按 2 维算"的错误。
+    const bool twoD = (td_.d == 2u);
+    const bool threeD = (td_.d == 3u);
+    if (dt == 2u) {
+        if (twoD) { RadiusRunRange<2, 2u>(args_); }
+        else if (threeD) { RadiusRunRange<3, 2u>(args_); }
+        else { RadiusRunRangeGeneric<2u>(args_, static_cast<int64_t>(td_.d)); }
+    } else if (dt == 1u) {
+        if (twoD) { RadiusRunRange<2, 1u>(args_); }
+        else if (threeD) { RadiusRunRange<3, 1u>(args_); }
+        else { RadiusRunRangeGeneric<1u>(args_, static_cast<int64_t>(td_.d)); }
+    } else {
+        if (twoD) { RadiusRunRange<2, 0u>(args_); }
+        else if (threeD) { RadiusRunRange<3, 0u>(args_); }
+        else { RadiusRunRangeGeneric<0u>(args_, static_cast<int64_t>(td_.d)); }
```

## 反向：v218 -> v242 的每个新增块都必须有出处

v242 kernel 相对 v218 的新增块 15 个，有出处 15 个（源包 hunk 子串，或整块落在合成点区间内）。

✅ 无来路不明的代码：v242 相对 v218 的每一处新增都能追到源包 hunk 或已登记的合成点。

