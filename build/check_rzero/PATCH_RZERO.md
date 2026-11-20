# PATCH_RZERO —— 可移植的 `r2` 下溢保护（只碰 `op_host`，kernel 一行不动）

> 位置说明：本文件**故意放在包外**（uild/check_rzero/）。	ools/pre_submit.py 的 S1 pack_gate --strict-warn
> 只允许包内有 4 个上传文件 + 平台固定件 + NOTES.md，任何多出来的 .md 都会让 S1 FAIL
> （实测：FAIL [A1] 包内非上传文件 1 个: PATCH_RZERO.md）。所以补丁原文放这里，包内 NOTES.md §1 指过来。

## 用法

这套改动**与底座无关**：任何底座的 `op_host/radius.cpp` 里都是同一行
`tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;`（`v115`/`v198`/`v195`/`v192` 等全部如此），
所以只要把下面这个 hunk 原样搬过去就能用 —— **`op_kernel/` 下一行都不用改**。

## 贴 `git diff` 的 hunk 原文（`-U3`，可直接 `git apply`）

```diff
@@ -65,7 +65,18 @@ namespace optiling {
         tiling->r = r;
         // [v01-fix2] 必须用 "r > 0" 判据而不是 r*r：r 为负时 r*r > 0 会让 kernel 走进扫描分支
         //   并真的产生命中，而契约 C3 要求 r <= 0 一律无命中（题面：r = 0 时整段 (-1,-1)）。
-        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;
+        // [v216-rzero] 唯一变量：r2 的 fp32 下溢保护。
+        //   题面判据是 d2 <= r*r，而 d2 是 fp32，其最小非零值是 denorm_min = 1.401298464e-45f。
+        //   若 0 < r < 2.586e-23，(float)(r*r) 在 fp32 下溢成 0 ⇒ kernel 的 if (r2 > 0.0f)
+        //   把整段扫描跳过 ⇒ 输出 (-1,-1)；但完全重合点的 d2 == 0 本应命中（题面只在 r == 0
+        //   时要求整段 (-1,-1)）。⇒ r > 0 时 r2 不得为 0，取下溢边界 denorm_min：
+        //   fp32 里不存在 0 < d2 < denorm_min，故 d2 <= denorm_min 等价于 d2 == 0。
+        //   r <= 0（含 NaN）时 r2 仍严格为 0 ⇒ r == 0 依旧整段 (-1,-1)，与改前逐位相同。
+        //   r2 先用 double 算（float 乘 float 的精确积可被 double 精确表示），避免在 fp32 上先下溢。
+        double r2d = static_cast<double>(r) * static_cast<double>(r);
+        float r2f = (r > 0.0f) ? static_cast<float>(r2d) : 0.0f;
+        if (r > 0.0f && !(r2f > 0.0f)) { r2f = 1.401298464e-45f; }
+        tiling->r2 = r2f;
 
         // 查询是唯一的并行轴 ⇒ 核数不超过查询数；查询为 0 时也要开 1 个核（框架要求 >= 1）
         int32_t block_dim = num_cores_aiv;
```

如果目标底座的上下文行不一致（比如注释不同），只取这**四行实质改动**手工替换即可：

```cpp
        double r2d = static_cast<double>(r) * static_cast<double>(r);
        float r2f = (r > 0.0f) ? static_cast<float>(r2d) : 0.0f;
        if (r > 0.0f && !(r2f > 0.0f)) { r2f = 1.401298464e-45f; }
        tiling->r2 = r2f;
```

## 到底改了什么（一句话）

`r > 0` 时保证 `r2 > 0`（取 fp32 最小正数 `denorm_min = 1.401298464e-45f`），
好让 kernel 里那句不能动的 `if (r2 > 0.0f)` 不再因为 `(float)(r*r)` 下溢成 `0` 而整段跳过扫描；
`r <= 0`（含 NaN）时 `r2` 仍严格为 `0` ⇒ `r == 0` 的"整段 `(-1,-1)`"语义逐位不变。

## 搬到别的底座时的自检（30 秒）

1. 该底座 `op_host/radius.cpp` 里确有 `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;`（`grep -n 'tiling->r2'`）。
2. 该底座 `op_kernel/radius.cpp` 里门控是 `if (r2 > 0.0f)`（`grep -n 'r2 > 0'`）——**是**才有本 bug；若已被改成
   `if (a.r > 0.0f)` 之类，那它本来就绕过了下溢，**不需要**这个 hunk（也**不许**再叠加，避免双变量）。
3. `git diff --no-index --numstat <底座> ops/radius/v216-rzero` 应当只有 `op_host/radius.cpp` 一个文件
   （本包对 v115：`12  1  .../op_host/radius.cpp`，`op_kernel/*` 逐字节相同、md5 `3d62a5844b0e1975d031aa4f318650dd`）。
4. 搬完照 `NOTES.md` §3 跑 V1/V2/V3 三条（命令可直接复制）。

## 与"赢家底座"的关系

若最终赢家是 `v198-localj` / `v195-nearestk` / `v192-equalbatch`（或任何别的包），
把上面的 hunk 搬到它的 `op_host/radius.cpp` 上即可，**kernel 一行都不用动** ——
因为本修复改的是"host 交给 kernel 的 `r2` 值"，与窗、剔除、选 K、坐标系全部正交。
反过来说：**这个修复不会自己带来 `precision = 1.0`**，它只是把一个"查不出、看不进"的边角缺陷消掉；
是否发这一炮，取决于是否要"在一个已知必错的类别上不再错"，而不是指望它提分。
