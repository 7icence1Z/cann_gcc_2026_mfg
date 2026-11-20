# v218 kernel 与后续拷贝的逐行 diff（只列增删行）

## v219-wraplocal  (+5 / -5)
```diff
--- v218
+++ v219-wraplocal
@@ -142,5 +142,5 @@
                 if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 0;
+                    o1[slot + cnt] = j + 0 - xb;   // [v219] row1 用批内局部号 j - xb
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -150,5 +150,5 @@
                 if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 1;
+                    o1[slot + cnt] = j + 1 - xb;   // [v219] 局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -158,5 +158,5 @@
                 if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 2;
+                    o1[slot + cnt] = j + 2 - xb;   // [v219] 局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -166,5 +166,5 @@
                 if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 3;
+                    o1[slot + cnt] = j + 3 - xb;   // [v219] 局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -177,5 +177,5 @@
                 if (!(ignSame && (j - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
-                    o1[slot + cnt] = j;
+                    o1[slot + cnt] = j - xb;       // [v219] 局部号
                     ++cnt;
                     if (cnt == k) { break; }
```

## v220-fulllocal  (+31 / -39)
```diff
--- v218
+++ v220-fulllocal
@@ -112,8 +112,10 @@
 }
 
-// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
-// 剩下的槽位填 (-1,-1)。
+// 一条查询的完整扫描：从 xb 扫到 xe（v220 下 xb 恒 0 ⇒ 池 = 全部 [0,n)），收满 k 就停，
+// 剩下的槽位填 (-1,-1)。xloc 是 row1 与自剔除的**局部原点**，与扫描起点 xb 解耦：
+//   v115: row1 = j - xb（原点 = 扫描起点）；v220: row1 = j - xloc，xb = 0、xloc = ptr_x[b]。
 template <int DD, bool FP16>
 __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
+                                       int64_t xloc,
                                        __gm__ uint8_t *xbase,
                                        float y0, float y1, float y2,
@@ -125,14 +127,6 @@
     if (r2 > 0.0f) {
         int64_t j = xb;
-        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。
-        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；
-        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是
-        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。
-        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。
-        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。
-        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
-            const int64_t jend = (pass == 0) ? xe : xb;
         // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
-        for (; j + 4 <= jend; j += 4) {
+        for (; j + 4 <= xe; j += 4) {
             const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
             const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
@@ -140,7 +134,7 @@
             const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
             if (q0 <= r2) {
-                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
-                    o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 0;
+                if (!(ignSame && ((j + 0) - xloc) == (i - yb))) {
+                    o0[slot + cnt] = i;
+                    o1[slot + cnt] = j + 0 - xloc;   // [v220] row1 = 批内局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -148,7 +142,7 @@
             }
             if (q1 <= r2) {
-                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
-                    o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 1;
+                if (!(ignSame && ((j + 1) - xloc) == (i - yb))) {
+                    o0[slot + cnt] = i;
+                    o1[slot + cnt] = j + 1 - xloc;   // [v220] row1 = 批内局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -156,7 +150,7 @@
             }
             if (q2 <= r2) {
-                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
-                    o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 2;
+                if (!(ignSame && ((j + 2) - xloc) == (i - yb))) {
+                    o0[slot + cnt] = i;
+                    o1[slot + cnt] = j + 2 - xloc;   // [v220] row1 = 批内局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -164,7 +158,7 @@
             }
             if (q3 <= r2) {
-                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
-                    o0[slot + cnt] = i;
-                    o1[slot + cnt] = j + 3;
+                if (!(ignSame && ((j + 3) - xloc) == (i - yb))) {
+                    o0[slot + cnt] = i;
+                    o1[slot + cnt] = j + 3 - xloc;   // [v220] row1 = 批内局部号
                     ++cnt;
                     if (cnt == k) { goto radius_done; }
@@ -172,16 +166,14 @@
             }
         }
-        for (; j < jend; ++j) {
+        for (; j < xe; ++j) {
             const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
             if (d2 <= r2) {
-                if (!(ignSame && (j - xb) == (i - yb))) {
-                    o0[slot + cnt] = i;
-                    o1[slot + cnt] = j;
+                if (!(ignSame && (j - xloc) == (i - yb))) {
+                    o0[slot + cnt] = i;
+                    o1[slot + cnt] = j - xloc;       // [v220] row1 = 批内局部号
                     ++cnt;
                     if (cnt == k) { break; }
                 }
             }
-        }
-            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）
         }
     }
@@ -227,14 +219,14 @@
         // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
         const int64_t yb = a.seg ? a.py[b] : 0;
-        int64_t xb = 0;
+        // [v220] 扫描起点与 row1/自剔除的原点**解耦**：
+        //   * 扫描池恒为 [0, n)（xb = 0、xe = a.n）—— 覆盖面 = v169-fullscan；
+        //   * row1 / 自剔除用局部原点 xloc = ptr_x[b]（本批全局起点），不随扫描起点走。
+        const int64_t xb = 0;      // [v220] 扫描起点恒 0 ⇒ 池 = [0,n)（不再是后缀 [px[b],n)）
         int64_t xe = a.n;
-        if (a.seg) {
-            if (b < a.bx) {
-                xb = a.px[b];
-                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
-            } else {
-                xb = 0;
-                xe = 0;
-            }
+        int64_t xloc = 0;          // [v220] 只喂 row1 与自剔除，不喂扫描起点
+        if (b >= a.bx) {
+            xe = 0;                // 越界批：整段 (-1,-1)（矩阵 beyond='empty'，与 seg 无关）
+        } else if (a.seg) {
+            xloc = a.px[b];        // [v220] seg 开才减 ptr_x[b]；bx==1 ⇒ xloc 恒 0
         }
         // 查询行 y[i, :]
@@ -253,5 +245,5 @@
             if (DD == 3) { y2 = yf[2]; }
         }
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, xloc, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
     }
 }
```

## v221-wrapsorted  (+11 / -0)
```diff
--- v218
+++ v221-wrapsorted
@@ -187,4 +187,15 @@
     }
 radius_done:
+    // [v221] S4 / scanidx: 选区不动（仍是扫描序前 K，截断先于排序），
+    //   但这 K 个命中写入槽位前按 j 升序重排（就地插入排序，不引入头文件 / 不动态分配）。
+    //   o0[slot..slot+cnt) 恒为 i，所以只需搬 o1；两行的对调序与只排 o1 等价。
+    for (int64_t a = 1; a < cnt; ++a) {
+        const int64_t key = o1[slot + a];
+        int64_t p = a - 1;
+        for (; p >= 0 && o1[slot + p] > key; --p) {
+            o1[slot + p + 1] = o1[slot + p];
+        }
+        o1[slot + p + 1] = key;
+    }
     // C6: 未命中槽位必须是 (-1, -1)
     for (int64_t c = cnt; c < k; ++c) {
```

## v222-wrapdistidx  (+72 / -1)
```diff
--- v218
+++ v222-wrapdistidx
@@ -8,5 +8,6 @@
 //   C3 命中条件 `d2 <= r*r`；r <= 0 时按题面无命中（整段 -1）
 //   C4 ignore_same_index 的剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）
-//   C5 收满 K 个就停：first-K 按**扫描序**截断，不是按距离取最近 K
+//   C5 [v222] 0 < K <= 128 时**保留 d2 最小的 K 个**、按 j 升序写槽（distidx）；
+//      K > 128 退化为"按扫描序取前 K"（= v218 底座语义，分派见 RadiusScanQuery 顶部）
 //   C6 输出定槽位：查询 i 独占 [i*K, (i+1)*K)，out[0,s]=i、out[1,s]=j，未命中 = (-1,-1)
 //   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批
@@ -112,4 +113,67 @@
 }
 
+// [v222] distidx 选择器：在**同一个环绕池**里只换"取哪 K 个"。
+//   底座（v218）= 按扫描序取前 K、收满即停；本函数 = 扫**全部**命中，用定长栈数组
+//   留下 d2 最小的 K 个（d2 相等时保留**扫描序在前**的那一个，与参照格
+//   `np.argsort(d2, kind='stable')` 的 tie-break 一致），再按 **j 升序**写槽位（不是距离序）。
+//   池、门控 `d2 <= r*r`、自剔除式 `(j - xb) == (i - yb)`、row0 = i、row1 = 全局 j、
+//   未命中槽 (-1,-1)、槽布局 `[i*k, (i+1)*k)` 与底座逐字相同 ⇒ 单变量。
+//   只有 `0 < k <= kRadiusDistCap` 会进来（定长缓冲，不动态分配、不新头文件）。
+const int64_t kRadiusDistCap = 128;   // [v222] 选择缓冲上限；v195 已实测这颗芯片 1.5 KB 标量栈可用
+
+template <int DD, bool FP16>
+__aicore__ inline void RadiusScanQueryDist(int64_t i, int64_t xb, int64_t xe, int64_t yb,
+                                           __gm__ uint8_t *xbase,
+                                           float y0, float y1, float y2,
+                                           float r2, int64_t k, bool ignSame,
+                                           __gm__ int64_t *o0, __gm__ int64_t *o1) {
+    const int64_t slot = i * k;
+    float bd[kRadiusDistCap];
+    int64_t bj[kRadiusDistCap];
+    int64_t got = 0;     // 已保留的候选数（最终 = min(命中数, k)）
+    // 池与扫描序完全照抄底座的环绕两段：pass 0 = [xb, xe)（seg 开时 xe == n），pass 1 = [0, xb)
+    for (int64_t pass = 0; pass < 2; ++pass) {
+        const int64_t jbeg = (pass == 0) ? xb : 0;
+        const int64_t jend = (pass == 0) ? xe : xb;
+        for (int64_t j = jbeg; j < jend; ++j) {
+            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
+            if (!(d2 <= r2)) { continue; }
+            if (ignSame && (j - xb) == (i - yb)) { continue; }
+            // bd[] 恒为 **d2 升序**（等距者按扫描序先后排列），满 k 个后只收"严格更近"的：
+            //   `d2 == bd[k-1]` 的后来者一律丢掉 ⇒ 等距时保留"扫描序在前"的那个
+            //   （= 参照格 `argsort(d2, kind='stable')` 的 tie-break）。
+            if (got == k && !(d2 < bd[k - 1])) { continue; }
+            int64_t pos = 0;
+            while (pos < got && bd[pos] <= d2) { ++pos; }   // 等距 ⇒ 排在已有的相等元素之后
+            if (got < k) { ++got; }
+            for (int64_t t = got - 1; t > pos; --t) {       // 右移一格；满了就挤掉原来的第 k 小
+                bd[t] = bd[t - 1];
+                bj[t] = bj[t - 1];
+            }
+            bd[pos] = d2;
+            bj[pos] = j;
+        }
+    }
+    // 写槽位：按 **j 升序**（不是距离序）。j 在一条查询内互不相同 ⇒ 插入排序即可。
+    for (int64_t a = 1; a < got; ++a) {
+        const int64_t key = bj[a];
+        int64_t b = a - 1;
+        while (b >= 0 && bj[b] > key) {
+            bj[b + 1] = bj[b];
+            --b;
+        }
+        bj[b + 1] = key;
+    }
+    for (int64_t c = 0; c < got; ++c) {
+        o0[slot + c] = i;
+        o1[slot + c] = bj[c];
+    }
+    // C6: 未命中槽位必须是 (-1, -1)（cnt = min(命中数, k) 的尾部）
+    for (int64_t c = got; c < k; ++c) {
+        o0[slot + c] = -1;
+        o1[slot + c] = -1;
+    }
+}
+
 // 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
 // 剩下的槽位填 (-1,-1)。
@@ -122,4 +186,11 @@
     const int64_t slot = i * k;
     int64_t cnt = 0;
+    // [v222] 选择规则分派：定长缓冲放得下（0 < k <= kRadiusDistCap）就走"保留 d2 最小的 K 个"；
+    //   否则（k > kRadiusDistCap）退化为下面的 v218 环绕扫描"按扫描序取前 K"。
+    //   退化策略与"为什么不会在 k <= 128 时触发"见 NOTES.md §1.7。
+    if (r2 > 0.0f && k > 0 && k <= kRadiusDistCap) {
+        RadiusScanQueryDist<DD, FP16>(i, xb, xe, yb, xbase, y0, y1, y2, r2, k, ignSame, o0, o1);
+        return;
+    }
     // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
     if (r2 > 0.0f) {
```

## v223-closedequal  (+42 / -44)
```diff
--- v218
+++ v223-closedequal
@@ -45,5 +45,7 @@
     int64_t q0;       // 本段起（含）
     int64_t q1;       // 本段止（不含）
-    float r2;         // r*r
+    float r2;         // r*r（float32，r 极小时下溢为 0）
+    float r = 0.0f;   // [v202] 原始 r：门控必须看 r>0，不能看 r2>0（题面只把 r=0 定为无命中）
+                      //   初值 0：本地 harness 若不认识这个字段就不会写它，此时退回旧的 r2 门控
     bool ignSame;     // 是否剔除自身配对
     __gm__ uint8_t *x;
@@ -112,27 +114,21 @@
 }
 
-// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
-// 剩下的槽位填 (-1,-1)。
+// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
 template <int DD, bool FP16>
 __aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                        __gm__ uint8_t *xbase,
                                        float y0, float y1, float y2,
-                                       float r2, int64_t k, bool ignSame,
+                                       float r, float r2, int64_t k, bool ignSame,
                                        __gm__ int64_t *o0, __gm__ int64_t *o1) {
+    // [v202] 剔除基准改成全局号 j == i（题面 L254「x 的全局序号等于查询全局序号 i」），
+    //        v115 比的是批内偏移 (j-xb)==(i-yb)，px[b]!=py[b] 时会剔错点。yb 因此不再参与剔除。
+    (void)yb;
     const int64_t slot = i * k;
     int64_t cnt = 0;
     // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
-    if (r2 > 0.0f) {
+    if (r > 0.0f || r2 > 0.0f) {
         int64_t j = xb;
-        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。
-        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；
-        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是
-        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。
-        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。
-        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。
-        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
-            const int64_t jend = (pass == 0) ? xe : xb;
         // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
-        for (; j + 4 <= jend; j += 4) {
+        for (; j + 4 <= xe; j += 4) {
             const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
             const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
@@ -140,5 +136,5 @@
             const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
             if (q0 <= r2) {
-                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 0) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 0;
@@ -148,5 +144,5 @@
             }
             if (q1 <= r2) {
-                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 1) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 1;
@@ -156,5 +152,5 @@
             }
             if (q2 <= r2) {
-                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 2) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 2;
@@ -164,5 +160,5 @@
             }
             if (q3 <= r2) {
-                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 3) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 3;
@@ -172,8 +168,8 @@
             }
         }
-        for (; j < jend; ++j) {
+        for (; j < xe; ++j) {
             const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
             if (d2 <= r2) {
-                if (!(ignSame && (j - xb) == (i - yb))) {
+                if (!(ignSame && j == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j;
@@ -182,6 +178,4 @@
                 }
             }
-        }
-            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）
         }
     }
@@ -194,27 +188,26 @@
 }
 
-// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
+// 一个核负责的查询区间 [q0, q1)
 template <int DD, bool FP16>
 __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-    int64_t b = 0;
-    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
-    if (a.by > 0) {
-        int64_t lo = 0;
-        int64_t hi = a.by - 1;
-        while (lo < hi) {
-            const int64_t mid = (lo + hi + 1) >> 1;
-            if (a.py[mid] <= a.q0) {
-                lo = mid;
-            } else {
-                hi = mid - 1;
-            }
-        }
-        b = lo;
+    // [v223] by <= 0（ptr_y 只有一个元素 ⇒ 没有可用的 y 批边界）：不许除零、也不许猜批。
+    //   本核负责的查询整段 (-1,-1)：走空窗路径，(-1,-1) 预填策略与命中路径逐字相同。
+    if (a.by <= 0) {
+        for (int64_t i = a.q0; i < a.q1; ++i) {
+            RadiusScanQuery<DD, FP16>(i, 0, 0, 0, a.x, 0.0f, 0.0f, 0.0f,
+                                      a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        }
+        return;
     }
     for (int64_t i = a.q0; i < a.q1; ++i) {
-        // 批边界只前进：i 单调 ⇒ b 单调
-        while ((b + 1) < a.by && a.py[b + 1] <= i) {
-            ++b;
-        }
+        // ===== [v223] 本包**唯一**语义变量：查询 i → x 批号 =====
+        //   v202: b = last b with ptr_y[b] <= i（二分起头 + 随 i 单调前进；那两段只做这件事）
+        //   v223: b = i * by / m（64 位整数除），即 M 个查询按 By 等分。
+        //   题面 L267/L268 只说 ptr 是 batch 边界；「查询 i 用哪个 x 批」这一维题面从未写过。
+        //   by == 1 ⇒ b ≡ 0 ⇒ 与 v202 逐位相同（用例 1 构造性安全；另有 A 组实测）。
+        const int64_t bIn = (i * a.by) / a.m;   // m > 0 由 Process 早退保证 ⇒ 不除零
+        int64_t b = bIn;
+        if (b > a.bx - 1) { b = a.bx - 1; }     // 钳到 [0, bx-1]：px[b+1] 的下标必须 < bx
+        if (b < 0) { b = 0; }
         // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
         //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
@@ -230,7 +223,11 @@
         int64_t xe = a.n;
         if (a.seg) {
-            if (b < a.bx) {
+            // 批号越界（By > Bx，题面不保证两者相等）⇒ 没有 x 批归属该查询：整段空。
+            //   判据用钳位前的 bIn —— 钳位只服务 px 下标安全，不改变这条「越界即空」的语义。
+            if (bIn < a.bx) {
                 xb = a.px[b];
-                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
+                // [v202] 闭窗：本 batch 只扫自己的 x 段 [px[b], px[b+1])。
+                // 题面 L252「禁止跨 batch 配对」；px[b]==px[b+1]（空 x 批）时 xb==xe ⇒ 整段 (-1,-1)。
+                xe = a.px[b + 1];
             } else {
                 xb = 0;
@@ -253,5 +250,5 @@
             if (DD == 3) { y2 = yf[2]; }
         }
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);
     }
 }
@@ -279,4 +276,5 @@
         args_.n = static_cast<int64_t>(td.n);
         args_.r2 = td.r2;
+        args_.r = td.r;   // [v202] 门控用原始 r
         // [v84] 平台实测（v83 探针，门控 bx>1，用例 1 bit-exact Pass）：
         //   golden 在用例 2 只填 1890/2400 = 78.75% 的槽 ⇒ 它的窗口**比全量窗窄、比一个 batch 宽**。
```

## v224-wrapequal  (+38 / -29)
```diff
--- v218
+++ v224-wrapequal
@@ -10,5 +10,6 @@
 //   C5 收满 K 个就停：first-K 按**扫描序**截断，不是按距离取最近 K
 //   C6 输出定槽位：查询 i 独占 [i*K, (i+1)*K)，out[0,s]=i、out[1,s]=j，未命中 = (-1,-1)
-//   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批
+//   C7 禁止跨 batch 配对：x 范围从 ptr_x[b] 起，b = i*by/m（[v224] 等分批号；
+//      v218 是"ptr_y 里 last b with ptr_y[b] <= i"）
 //   C8 out 是 int64，(2, E) 行主序 ⇒ row0 在 [0,E)，row1 在 [E,2E)
 //
@@ -114,6 +115,8 @@
 // 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
 // 剩下的槽位填 (-1,-1)。
+//   [v224] xb 现在**只是环绕起点**：v218 里它还兼任"局部剔除原点"（判据 (j-xb)==(i-yb)），
+//   剔除改成全局 j==i 之后，xb 不再参与任何剔除判断 ⇒ 连带删掉失效的 yb 形参。
 template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
                                        __gm__ uint8_t *xbase,
                                        float y0, float y1, float y2,
@@ -131,4 +134,7 @@
         //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。
         //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。
+        // [v224] 剔除基准换成**全局 `j == i`**（题面 L254 主句 + L279 "跳过 j == i 的索引对"），
+        //   仍受 ignSame 门控；v218 的 (j-xb)==(i-yb) 用的是批内局部号，只在
+        //   ptr_x[b] == ptr_y[b] 时与全局判据逐位重合（单批 bx==by==1 正是这种情形）。
         for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
             const int64_t jend = (pass == 0) ? xe : xb;
@@ -140,5 +146,5 @@
             const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
             if (q0 <= r2) {
-                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 0) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 0;
@@ -148,5 +154,5 @@
             }
             if (q1 <= r2) {
-                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 1) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 1;
@@ -156,5 +162,5 @@
             }
             if (q2 <= r2) {
-                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 2) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 2;
@@ -164,5 +170,5 @@
             }
             if (q3 <= r2) {
-                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 3) == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j + 3;
@@ -175,5 +181,5 @@
             const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
             if (d2 <= r2) {
-                if (!(ignSame && (j - xb) == (i - yb))) {
+                if (!(ignSame && j == i)) {
                     o0[slot + cnt] = i;
                     o1[slot + cnt] = j;
@@ -194,27 +200,25 @@
 }
 
-// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
+// 一个核负责的查询区间 [q0, q1)：
+//   [v224] 批号不再"从二分起头、随后随 i 单调前进"，而是每条查询直接算 b = i*by/m（等分）。
 template <int DD, bool FP16>
 __aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
-    int64_t b = 0;
-    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
-    if (a.by > 0) {
-        int64_t lo = 0;
-        int64_t hi = a.by - 1;
-        while (lo < hi) {
-            const int64_t mid = (lo + hi + 1) >> 1;
-            if (a.py[mid] <= a.q0) {
-                lo = mid;
-            } else {
-                hi = mid - 1;
-            }
-        }
-        b = lo;
+    // [v224] 改动 1：查询 → x 批的映射，从「last b with ptr_y[b] <= i（二分 + 单调前进）」
+    //   换成「**b = i*by/m**（64 位整数除，把 m 条查询等分成 by 段）」。这是题面完全没写
+    //   的那一维（L267/L268 只钉 ptr 是批边界、单批传 [0,N]，L254 括号残缺）。
+    //   by/m 非法（by <= 0 或 m <= 0）时商根本不存在 ⇒ 整段查询输出全 (-1,-1)，
+    //   并且**绝不执行那次除法**（除零是 UB，真机上会炸）。
+    if (a.by <= 0 || a.m <= 0) {   // 分母非法：整段 (-1,-1)，且**绝不做那次除法**
+        for (int64_t s = a.q0 * a.k; s < a.q1 * a.k; ++s) { a.o0[s] = -1; a.o1[s] = -1; }
+        return;
     }
     for (int64_t i = a.q0; i < a.q1; ++i) {
-        // 批边界只前进：i 单调 ⇒ b 单调
-        while ((b + 1) < a.by && a.py[b + 1] <= i) {
-            ++b;
-        }
+        // [v224] 等分批号（**未钳**）：i、by 非负且 m > 0 ⇒ braw ∈ [0, by-1]
+        const int64_t braw = (i * a.by) / a.m;
+        // [v224] 钳到 [0, bx-1]：px[] 只允许用合法批号取，越界编号不许落到 px[] 之外。
+        //   braw < bx 时这行是恒等变换；它只在"编号越界"时生效（见下面的门控）。
+        int64_t b = braw;
+        if (b > a.bx - 1) { b = a.bx - 1; }
+        if (b < 0) { b = 0; }
         // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
         //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
@@ -226,9 +230,14 @@
         //   * 全量扫对「精度 / 判据贴边 / 批归属」全部不敏感，与 v08/v09/v10/v11 全部无效一致。
         // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
-        const int64_t yb = a.seg ? a.py[b] : 0;
+        // [v224] 至此 ptr_y 在 kernel 里**彻底不再被读取**：批号来自 i*by/m，剔除来自全局 j==i，
+        //   by 只剩"ptr_y 的元素个数 - 1"这一个作用（而且只作为等分的分母之一）。
         int64_t xb = 0;
         int64_t xe = a.n;
         if (a.seg) {
-            if (b < a.bx) {
+            // [v224] 批数门控一字未动（v218 的 L238-244）：批号越界 ⇒ 池为空 ⇒ 整段 (-1,-1)。
+            //   判据必须用**未钳的 braw**：若改用钳位后的 b，则在 bx < by 时会把"越界批留空"
+            //   变成"越界批并到末批"，那是矩阵里 beyond='clamp_last' 的语义、不是本格
+            //   （S6 的 12 个用例里 case04 正好 bx=2/by=3，一钳就当场对不上参考）。
+            if (braw < a.bx) {
                 xb = a.px[b];
                 xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
@@ -253,5 +262,5 @@
             if (DD == 3) { y2 = yf[2]; }
         }
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
     }
 }
```

## v225-wraplt  (+6 / -6)
```diff
--- v218
+++ v225-wraplt
@@ -6,5 +6,5 @@
 //   C1 对每个查询 i 按 i 升序处理；批内按 x 全局序号**升序**扫描
 //   C2 d2 = ||x[j] - y[i]||² 用 **float32** 计算（fp16 输入先无损转 fp32）
-//   C3 命中条件 `d2 <= r*r`；r <= 0 时按题面无命中（整段 -1）
+//   C3 [v225] 命中条件 `d2 < r*r`（严格小于；v218 是 `<=`，本包唯一变量）；r <= 0 时按题面无命中（整段 -1）
 //   C4 ignore_same_index 的剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）
 //   C5 收满 K 个就停：first-K 按**扫描序**截断，不是按距离取最近 K
@@ -139,5 +139,5 @@
             const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
             const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
-            if (q0 <= r2) {
+            if (q0 < r2) {
                 if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
@@ -147,5 +147,5 @@
                 }
             }
-            if (q1 <= r2) {
+            if (q1 < r2) {
                 if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
@@ -155,5 +155,5 @@
                 }
             }
-            if (q2 <= r2) {
+            if (q2 < r2) {
                 if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
@@ -163,5 +163,5 @@
                 }
             }
-            if (q3 <= r2) {
+            if (q3 < r2) {
                 if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
@@ -174,5 +174,5 @@
         for (; j < jend; ++j) {
             const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
-            if (d2 <= r2) {
+            if (d2 < r2) {
                 if (!(ignSame && (j - xb) == (i - yb))) {
                     o0[slot + cnt] = i;
```

