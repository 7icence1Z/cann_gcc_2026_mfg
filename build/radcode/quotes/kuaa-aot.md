# 逐字原文：kuaa-gnn / aot（代号 **K-AOT**：标量全量扫，只 block 0 干活）

文件：`build/opscomp/kuaa-gnn/aot/radius/op_kernel/radius.cpp`（47 行）
`build/opscomp/kuaa-gnn/aot/radius/op_host/radius.cpp`（108 行）

## 全文（47 行，这是唯一一份**契约合法**的实现：workspace=0、固定槽、int64）

```
 4: extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR r,
 5:                                              GM_ADDR max_num_neighbors,
 6:                                              GM_ADDR edge_index,
 7:                                              GM_ADDR workspace,
 8:                                              GM_ADDR tiling) {
 9:     REGISTER_TILING_DEFAULT(RadiusTilingData);
10:     GET_TILING_DATA(tilingData, tiling);
11:     uint32_t n = tilingData.n;
...
20:     float rr = *r_ptr;
21:     float r2 = rr * rr;
22:     uint32_t k = (uint32_t)(*k_ptr);
23:     if (k == 0) { k = 32; }
24:     // Only block 0 computes; all other blocks are no-ops. This is correct for
25:     // the AscendOpTest wrapper (functional evidence); real performance is
26:     // measured with the ops-gnn production kernel.
27:     if (GetBlockIdx() != 0) { return; }
28:     for (uint32_t q = 0; q < m; ++q) {
29:         int64_t kept = 0;
30:         for (uint32_t i = 0; i < n && kept < k; ++i) {
31:             if (ignoreSame && i == q) continue;
32:             float dist2 = 0.0f;
33:             for (uint32_t d = 0; d < f; ++d) {
34:                 float diff = x_ptr[i * f + d] - y_ptr[q * f + d];
35:                 dist2 += diff * diff;
36:             }
37:             if (dist2 >= r2) continue;
38:             edge_ptr[(uint64_t)q * k + kept] = (int64_t)q;
39:             edge_ptr[(uint64_t)m * k + (uint64_t)q * k + kept] = (int64_t)i;
40:             ++kept;
41:         }
42:         for (uint32_t p = kept; p < k; ++p) {
43:             edge_ptr[(uint64_t)q * k + p] = (int64_t)-1;
44:             edge_ptr[(uint64_t)m * k + (uint64_t)q * k + p] = (int64_t)-1;
45:         }
46:     }
47: }
```

## host（唯一的真 CANN tiling：`SetBlockDim` + `GetWorkspaceSizes(1)[0] = 0`）

```
35:     // Parallelism: distribute queries over AIV cores. Cap block dim at m so
36:     // no block idles with q >= m (avoids any multi-block scheduling overlap
37:     // on the fixed-size output buffer, which we observed corrupts q>=4 writes
38:     // when blockDim > m).
39:     uint32_t core_num = 24;
40:     if (m < core_num) {
41:         core_num = m > 0 ? m : 1;
42:     }
43:     context->SetBlockDim(core_num);
44:
45:     size_t* currentWorkspace = context->GetWorkspaceSizes(1);
46:     currentWorkspace[0] = 0;
```
```
20:     // x is [N, F], y is [M, F]. n = x rows, m = y rows, f = feature dim.
21:     // NB: do NOT multiply all dims (that yields numel and overruns x/y).
```
```
29:     // r and max_num_neighbors are read by the KERNEL directly from GM inputs
30:     // (indices 2,3); tiling only carries shapes + ignore_same_index.
```
