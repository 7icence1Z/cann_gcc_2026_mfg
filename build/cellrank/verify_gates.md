# 语义核心逐行核实（v125 / v134 / v151 vs v173）
生成：`python build/cellrank/verify_gates.py`  
方法：抽取每个包 `[CORE-BEGIN]..[CORE-END]` 段，去 `//` 注释与空行后做 unified diff。  
**任何「标签相同但代码另有差异」都会在这里现形。**

## A 关键语义行的 file:line 与原文

### `ops/radius/v173-closedattrg/op_kernel/radius.cpp`

```
L143                  if (!(ignSame && (j + 0) == i)) {
L145                      o1[slot + cnt] = j + 0;
L151                  if (!(ignSame && (j + 1) == i)) {
L153                      o1[slot + cnt] = j + 1;
L159                  if (!(ignSame && (j + 2) == i)) {
L161                      o1[slot + cnt] = j + 2;
L167                  if (!(ignSame && (j + 3) == i)) {
L169                      o1[slot + cnt] = j + 3;
L178                  if (!(ignSame && (j) == i)) {
L180                      o1[slot + cnt] = j;
L234          int64_t xe = 0;
L235          if (b < a.bx) {
L236              xb = a.px[b];
L237              xe = a.px[b + 1];
L274          args_.m = static_cast<int64_t>(td.m);
L275          args_.k = static_cast<int64_t>(td.k);
L276          args_.by = static_cast<int64_t>(td.by);
L277          args_.bx = static_cast<int64_t>(td.bx);
L278          args_.n = static_cast<int64_t>(td.n);
L279          args_.r2 = td.r2;
L285          args_.seg = (td.bx > 1u);
L286          args_.ignSame = (td.ignoreSame != 0u);   // C4: 剔除条件在此基础上判 j == i（全局号）
L298      const int64_t m = static_cast<int64_t>(td_.m);
L302      const int64_t bn = static_cast<int64_t>(GetBlockNum());
L303      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
```

### `ops/radius/v125-closedglobal/op_kernel/radius.cpp`

```
L133                  if (!(ignSame && (j + 0) == i)) {
L135                      o1[slot + cnt] = j + 0;
L141                  if (!(ignSame && (j + 1) == i)) {
L143                      o1[slot + cnt] = j + 1;
L149                  if (!(ignSame && (j + 2) == i)) {
L151                      o1[slot + cnt] = j + 2;
L157                  if (!(ignSame && (j + 3) == i)) {
L159                      o1[slot + cnt] = j + 3;
L168                  if (!(ignSame && j == i)) {
L170                      o1[slot + cnt] = j;
L217          const int64_t yb = a.seg ? a.py[b] : 0;
L219          int64_t xe = a.n;
L221              if (b < a.bx) {
L222                  xb = a.px[b];
L223                  xe = a.px[b + 1];
L226                  xe = 0;
L264          args_.m = static_cast<int64_t>(td.m);
L265          args_.k = static_cast<int64_t>(td.k);
L266          args_.by = static_cast<int64_t>(td.by);
L267          args_.bx = static_cast<int64_t>(td.bx);
L268          args_.n = static_cast<int64_t>(td.n);
L269          args_.r2 = td.r2;
L270          args_.ignSame = (td.ignoreSame != 0u);
L272      args_.seg = (td.ignoreSame != 0u);
L274      args_.ignSame = (td.ignoreSame != 0u);   // [v125] 契约字面：打开剔除
L286      const int64_t m = static_cast<int64_t>(td_.m);
L290      const int64_t bn = static_cast<int64_t>(GetBlockNum());
L291      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
```

### `ops/radius/v134-closedlocal/op_kernel/radius.cpp`

```
L133                  if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
L135                      o1[slot + cnt] = j + 0;
L141                  if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
L143                      o1[slot + cnt] = j + 1;
L149                  if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
L151                      o1[slot + cnt] = j + 2;
L157                  if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
L159                      o1[slot + cnt] = j + 3;
L168                  if (!(ignSame && (j - xb) == (i - yb))) {
L170                      o1[slot + cnt] = j;
L217          const int64_t yb = a.seg ? a.py[b] : 0;
L219          int64_t xe = a.n;
L221              if (b < a.bx) {
L222                  xb = a.px[b];
L223                  xe = a.px[b + 1];
L226                  xe = 0;
L264          args_.m = static_cast<int64_t>(td.m);
L265          args_.k = static_cast<int64_t>(td.k);
L266          args_.by = static_cast<int64_t>(td.by);
L267          args_.bx = static_cast<int64_t>(td.bx);
L268          args_.n = static_cast<int64_t>(td.n);
L269          args_.r2 = td.r2;
L270          args_.ignSame = (td.ignoreSame != 0u);
L272      args_.seg = (td.ignoreSame != 0u);
L274      args_.ignSame = (td.ignoreSame != 0u);   // [v125] 契约字面：打开剔除
L286      const int64_t m = static_cast<int64_t>(td_.m);
L290      const int64_t bn = static_cast<int64_t>(GetBlockNum());
L291      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
```

### `ops/radius/v151-closedby/op_kernel/radius.cpp`

```
L133                  if (!(ignSame && (j + 0) == i)) {
L135                      o1[slot + cnt] = j + 0;
L141                  if (!(ignSame && (j + 1) == i)) {
L143                      o1[slot + cnt] = j + 1;
L149                  if (!(ignSame && (j + 2) == i)) {
L151                      o1[slot + cnt] = j + 2;
L157                  if (!(ignSame && (j + 3) == i)) {
L159                      o1[slot + cnt] = j + 3;
L168                  if (!(ignSame && j == i)) {
L170                      o1[slot + cnt] = j;
L217          const int64_t yb = a.seg ? a.py[b] : 0;
L219          int64_t xe = a.n;
L221              if (b < a.bx) {
L222                  xb = a.px[b];
L223                  xe = a.px[b + 1];
L226                  xe = 0;
L264          args_.m = static_cast<int64_t>(td.m);
L265          args_.k = static_cast<int64_t>(td.k);
L266          args_.by = static_cast<int64_t>(td.by);
L267          args_.bx = static_cast<int64_t>(td.bx);
L268          args_.n = static_cast<int64_t>(td.n);
L269          args_.r2 = td.r2;
L270          args_.ignSame = (td.ignoreSame != 0u);
L272      args_.seg = (td.by > 1u);   // [v151] 闭合批窗：by==1 保持全量窗（用例 1 路径不变）
L274      args_.ignSame = (td.ignoreSame != 0u);   // [v125] 契约字面：打开剔除
L286      const int64_t m = static_cast<int64_t>(td_.m);
L290      const int64_t bn = static_cast<int64_t>(GetBlockNum());
L291      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
```

### `ops/radius/v115-suffixlocal/op_kernel/radius.cpp`

```
L133                  if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
L135                      o1[slot + cnt] = j + 0;
L141                  if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
L143                      o1[slot + cnt] = j + 1;
L149                  if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
L151                      o1[slot + cnt] = j + 2;
L157                  if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
L159                      o1[slot + cnt] = j + 3;
L168                  if (!(ignSame && (j - xb) == (i - yb))) {
L170                      o1[slot + cnt] = j;
L217          const int64_t yb = a.seg ? a.py[b] : 0;
L219          int64_t xe = a.n;
L221              if (b < a.bx) {
L222                  xb = a.px[b];
L223                  xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
L226                  xe = 0;
L264          args_.m = static_cast<int64_t>(td.m);
L265          args_.k = static_cast<int64_t>(td.k);
L266          args_.by = static_cast<int64_t>(td.by);
L267          args_.bx = static_cast<int64_t>(td.bx);
L268          args_.n = static_cast<int64_t>(td.n);
L269          args_.r2 = td.r2;
L275          args_.seg = (td.bx > 1u);
L276          args_.ignSame = (td.ignoreSame != 0u);   // [v115] 打开 v84 已有的「批内号剔除」开关
L288      const int64_t m = static_cast<int64_t>(td_.m);
L292      const int64_t bn = static_cast<int64_t>(GetBlockNum());
L293      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
```

## B 去注释归一化 diff（对 v173）

基线 `v173-closedattrg` 的 CORE 段归一化后共 **181** 行。

### `v125-closedglobal`（187 行）

```diff
--- v173-closedattrg
+++ v125-closedglobal
@@ -73,3 +73,3 @@
 template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
 __gm__ uint8_t *xbase,
@@ -123,3 +123,3 @@
 if (d2 <= r2) {
-if (!(ignSame && (j) == i)) {
+if (!(ignSame && j == i)) {
 o0[slot + cnt] = i;
@@ -158,4 +158,6 @@
 }
+const int64_t yb = a.seg ? a.py[b] : 0;
 int64_t xb = 0;
-int64_t xe = 0;
+int64_t xe = a.n;
+if (a.seg) {
 if (b < a.bx) {
@@ -163,2 +165,6 @@
 xe = a.px[b + 1];
+} else {
+xb = 0;
+xe = 0;
+}
 }
@@ -178,3 +184,3 @@
 }
-RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
 }
```

### `v134-closedlocal`（187 行）

```diff
--- v173-closedattrg
+++ v134-closedlocal
@@ -73,3 +73,3 @@
 template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
 __gm__ uint8_t *xbase,
@@ -88,3 +88,3 @@
 if (q0 <= r2) {
-if (!(ignSame && (j + 0) == i)) {
+if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -96,3 +96,3 @@
 if (q1 <= r2) {
-if (!(ignSame && (j + 1) == i)) {
+if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -104,3 +104,3 @@
 if (q2 <= r2) {
-if (!(ignSame && (j + 2) == i)) {
+if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -112,3 +112,3 @@
 if (q3 <= r2) {
-if (!(ignSame && (j + 3) == i)) {
+if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -123,3 +123,3 @@
 if (d2 <= r2) {
-if (!(ignSame && (j) == i)) {
+if (!(ignSame && (j - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -158,4 +158,6 @@
 }
+const int64_t yb = a.seg ? a.py[b] : 0;
 int64_t xb = 0;
-int64_t xe = 0;
+int64_t xe = a.n;
+if (a.seg) {
 if (b < a.bx) {
@@ -163,2 +165,6 @@
 xe = a.px[b + 1];
+} else {
+xb = 0;
+xe = 0;
+}
 }
@@ -178,3 +184,3 @@
 }
-RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
 }
```

### `v151-closedby`（187 行）

```diff
--- v173-closedattrg
+++ v151-closedby
@@ -73,3 +73,3 @@
 template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
 __gm__ uint8_t *xbase,
@@ -123,3 +123,3 @@
 if (d2 <= r2) {
-if (!(ignSame && (j) == i)) {
+if (!(ignSame && j == i)) {
 o0[slot + cnt] = i;
@@ -158,4 +158,6 @@
 }
+const int64_t yb = a.seg ? a.py[b] : 0;
 int64_t xb = 0;
-int64_t xe = 0;
+int64_t xe = a.n;
+if (a.seg) {
 if (b < a.bx) {
@@ -163,2 +165,6 @@
 xe = a.px[b + 1];
+} else {
+xb = 0;
+xe = 0;
+}
 }
@@ -178,3 +184,3 @@
 }
-RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
 }
```

### `v115-suffixlocal`（187 行）

```diff
--- v173-closedattrg
+++ v115-suffixlocal
@@ -73,3 +73,3 @@
 template <int DD, bool FP16>
-__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
+__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
 __gm__ uint8_t *xbase,
@@ -88,3 +88,3 @@
 if (q0 <= r2) {
-if (!(ignSame && (j + 0) == i)) {
+if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -96,3 +96,3 @@
 if (q1 <= r2) {
-if (!(ignSame && (j + 1) == i)) {
+if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -104,3 +104,3 @@
 if (q2 <= r2) {
-if (!(ignSame && (j + 2) == i)) {
+if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -112,3 +112,3 @@
 if (q3 <= r2) {
-if (!(ignSame && (j + 3) == i)) {
+if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -123,3 +123,3 @@
 if (d2 <= r2) {
-if (!(ignSame && (j) == i)) {
+if (!(ignSame && (j - xb) == (i - yb))) {
 o0[slot + cnt] = i;
@@ -158,7 +158,13 @@
 }
+const int64_t yb = a.seg ? a.py[b] : 0;
 int64_t xb = 0;
-int64_t xe = 0;
+int64_t xe = a.n;
+if (a.seg) {
 if (b < a.bx) {
 xb = a.px[b];
-xe = a.px[b + 1];
+xe = a.n;
+} else {
+xb = 0;
+xe = 0;
+}
 }
@@ -178,3 +184,3 @@
 }
-RadiusScanQuery<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
 }
```
