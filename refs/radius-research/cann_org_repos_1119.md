# CANN 组织仓里的 Radius 官方参考实现 —— 逐字调研（2026-11-19）

> **任务**：在 GitCode 的 CANN 组织仓里找 `radius`（半径近邻）算子的**官方参考实现 / 测试数据生成器**，把代码逐字抄回。
> **性质**：只读调研，除本文件外未改动任何本地文件。
> **代码来源**：全部经 `https://raw.gitcode.com/<org>/<repo>/raw/master/<path>` 取回**原文**，行号按原文件计（`file:NN` 指该文件第 NN 行）。
> **标记约定**：
> - **【事实】** = 原文可逐字验证，附 `file:NN`。
> - **【推断】** = 我的推测，源码未确认，**不得当结论引用**。

---

## 0. 结论速览（四维 + 形状）

| 待定维度 | 官方答案 | 证据（最硬的一条） | 置信 |
|---|---|---|---|
| ① 扫描窗 | **无批时 = 全数组 `[0,N)`；有批时 = 同批闭区间 `[ptr_x[b], ptr_x[b+1])`**，`b` 由查询号对 `ptr_y` 二分得到 | `csrc/npu/radius/op_host/radius.cpp:427-437` | 高 |
| ② 扫描序 | **全局下标升序 `0,1,2,…`**，first-K 按**扫描序**截断（不是按距离取最近 K） | `radius.cpp:383-399`；`golden.py:22-25` | 高 |
| ③ 剔除基准 | **全局号 `i == q`**，且**必须由 `ignore_same_index` 门控**（不是无条件） | `radius.cpp:384`；`golden.py:23-24` | 高 |
| ④ 空槽填充 | **官方完全不做定槽位填充**：`E` = 命中总数，返回 `[2, E]`；`E==0` 返回 `[2,0]` | `radius.cpp:439`、`radius.cpp:689-713`、`golden.py:28-29` | 高 |
| `E = M*K`？ | **官方任何一处都没有 `E = M*K`**，也没有 `(-1,-1)` 填充 | 同上 | 高 |
| `Bx == By`？ | **官方强制两者相等**：`ptr_x.numel() == ptr_y.numel()` | `radius.cpp:511-513` | 高 |

**一句话**：官方参考实现是 **「升序扫描 + first-K 截断 + 全局 `i==q` 剔除 + 压缩输出 `[2,E]`」**；本次赛题面要求的 **「定槽位 `E=M*K` + `(-1,-1)` 填充」在整个 CANN 组织仓里找不到任何实现或生成器**，那是赛题平台侧追加的契约（见 §7）。

---

## 1. 访问日志

### 1.1 成功的端点

| 端点模式 | 结果 | 备注 |
|---|---|---|
| `https://gitcode.com/api/v5/repos/cann/<repo>/git/trees/<sha-or-ref>?recursive=1&per_page=100&page=N` | ✅ 200 | **必须传 sha 或 ref，不能传路径**；`per_page=100` 生效；不加 `per_page` 时每页被截到 ~20 条 |
| `https://gitcode.com/api/v5/repos/cann/<repo>/git/blobs/<sha>` | ✅ 200 | 返回 `{size, sha, content(base64)}` |
| `https://raw.gitcode.com/cann/<repo>/raw/master/<path>` | ✅ 200 | **返回裸文件文本**（最优路径） |
| `https://gitcode.com/cann/<repo>/raw/master/<path>` | ⚠️ 200 但无用 | body 是 AtomGit HTML 外壳，不是文件 |
| `https://gitcode.com/api/v5/repos/cann/<repo>` | ❌ 400 | `Invalid header parameter: private-token, required`（单仓信息接口要 token，树/内容接口不要） |

### 1.2 失败的端点（**已记录，不重试**）

| URL | 失败形态 |
|---|---|
| `.../git/trees/test` | `direct: application/json 24B`（树接口不接受路径，要 sha/ref） |
| `.../git/trees/csrc/npu` | HTTP 404（同上） |
| `raw.gitcode.com/.../01_community-task-2026/docs/...` | HTTP 404 —— 真实路径带 `04_tasks/` 前缀，补上即 200 |

> 未遇到 403 / 验证码 / 空响应；GitCode 全程可读。

---

## 2. CANN 组织仓库清单

**【事实】** `https://gitcode.com/org/cann/repos?page=1..5`：**91 active + 1 archived = 92 个仓**，20/页 × 5 页。

其中 **`ops-*` 共 16 个**：
`ops-tensor`、`ops-tilelang`、`ops-math`、`ops-transformer`、`ops-nn`、`ops-cv`、`ops-blas`、`ops-sparse`、`ops-test-kit`、`ops-gnn`、`ops-fft`、`ops-solver`、`ops-ras`、`ops-rand`、`ops-collections`、`ops-multimodal-fusion`。

其余 76 个（按页序）：
`hcomm`、`pypto`、`catlass`、`torchtitan-npu`、`ge`、`npu-simulator`、`pto-isa`、`amct`、`hixl`、`cannbot-skills`、`cann-recipes-infer`、`pypto-gym`、`cmake`、`sip`、`asc-comm`、`release-management`、`hccl`、`community`、`graph-autofusion`、`cann-outreach`、`ascend-transformer-boost`、`runtime`、`cann-bench`、`cann-spack-package`、`infrastructure`、`cannbot-knowledge`、`cannbot-dsl`、`asc-tools`、`metadef`、`asnumpy`、`asc-devkit`、`oam-tools`、`cannbot`、`opbase`、`shmem`、`docs`、`cann-recipes-embodied-ai`、`cann-learning-hub`、`asc-stl`、`pypto-vscode`、`cannbot-sentry`、`xla-npu`、`tensorflow`、`elec-ops-inspection`、`cann-recipes-harmony-infer`、`.gitcode`、`cann-samples`、`gauss-splat`、`cann-ops-competitions`、`cann-local-lm`、`atvoss`、`multimodal-benchmark`、`cann-recipes-train`、`triton-inference-server-ge-backend`、`cann-recipes-docs`、`driver`、`oil-gas-ops-prospect`、`atvc`、`ascend-boost-comm`、`mat-chem-sim-pred`、`cann-launch-camp`、`pyasc`、`catccos`、`cann-recipes-spatial-intelligence`、`bio-ops-molecule`、`crypto`、`its-matrix-computation`、`its-stable-llm`、`asnumpy-docs`、`elec-ops-simulation`、`multimodal-ops`、`its-trip`、`elec-ops-prediction`、`multimodal-samples`、`manifest`。

---

## 3. radius 相关文件总表

### 3.1 `cann/ops-gnn` —— **穷举确认**（全仓 676 条 tree 条目，6 页，第 7 页空）

| 路径 | 行数 | blob sha |
|---|---|---|
| `csrc/npu/radius/op_host/radius.cpp` | 780 | — |
| `csrc/npu/radius/op_host/radius.h` | — | — |
| `csrc/npu/radius/op_kernel/arch35/radius.cpp` | — | — |
| `csrc/npu/radius/op_kernel/arch35/radius.h` | — | — |
| `csrc/npu/radius/op_kernel/arch35/radius_tiling.h` | — | — |
| `python/ops_gnn/radius.py` | 180 | — |
| `test/radius/arch35/golden.py` | 57 | `ab7ede642d21819397a176d0fe83c8b3dc5299e2` |
| `test/radius/arch35/test_radius.py` | 449 | `76b38c228689767e42117722f2539fca533f9585` |
| `test/radius/arch35/benchmark_radius.py` | — | `78e011c897f5a2f8d506be7ee0d28729a4c4e114` |

原始 URL（前缀 `https://raw.gitcode.com/cann/ops-gnn/raw/master/`）：
- `test/radius/arch35/test_radius.py` ← **比赛自测的同源文件**
- `test/radius/arch35/golden.py` ← **numpy/torch golden（本任务最想要的）**
- `csrc/npu/radius/op_host/radius.cpp` ← **CPU 参考实现（最完整的"作者意图"）**
- `python/ops_gnn/radius.py` ← **ptr 构造规则**
- `test/radius/arch35/benchmark_radius.py`

> 注：仓内**没有** `docs/` 下的 radius 文档、没有 `examples/` radius 用例。

### 3.2 `cann/cann-ops-competitions` —— 定向命中（递归扫描受 600 条上限，**未穷举**）

| 路径 | 说明 |
|---|---|
| `04_tasks/01_community-task-2026/docs/202608/radius_task_doc.md` | **8 月社区任务 radius 任务书**（177 行） |
| `04_tasks/01_community-task-2026/docs/202608/self_test_case/ops-gnn/test/test_radius.py` | **比赛下发的自测用例**（159 行），TC-01..TC-04 的判据 |
| `04_tasks/01_community-task-2026/docs/202608/self_test_case/ops-gnn/benchmark/run_benchmark.py` | 官方计时口径 |

同目录还有 `knn`/`fps`/`gather_coo`/`gather_csr`/`graclus_cluster`/`random_walk`/`scatter`/`nearest`/`matrix_exp` 等任务书 —— 说明 **radius 就是 ops-gnn 的社区任务**，两条线是同一份代码。

### 3.3 其它仓

`ops-test-kit`、`cann-bench` 递归扫描各 300 / 200 条**未见** radius blob，但**扫描有上限、不构成否定结论**。

---

## 4. 逐字代码

### 4.1 【最高优先】比赛下发的 golden（`cann-ops-competitions .../self_test_case/ops-gnn/test/test_radius.py:16-35`）

这就是 TC-01..TC-04 的判据本体，**无 ptr、无批**：

```python
def radius_cpu(x, y, r, max_num_neighbors=32, ignore_same_index=False):
    xc = x.cpu().float()
    yc = y.cpu().float()
    rows, cols = [], []
    for i in range(yc.size(0)):
        diff = xc - yc[i].unsqueeze(0)
        dist = diff.pow(2).sum(1)
        neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
        if ignore_same_index:
            neighbors = neighbors[neighbors != i]
        count = 0
        for n in neighbors.tolist():
            if count >= max_num_neighbors:
                break
            rows.append(i)
            cols.append(int(n))
            count += 1
    if not rows:
        return torch.empty(2, 0, dtype=torch.long)
    return torch.tensor([rows, cols], dtype=torch.long)
```

同文件形状常量（`:11`、`:13`）：

```python
TEST_SHAPES = [(128, 3), (1024, 64), (256, 3), (2048, 32), (512, 128)]
GENERAL_SHAPES = [(1, 3), (8, 3), (4, 64), (10000, 3)]
```

**逐条读出来的【事实】**：
- `:17-18` 全部点先转 **float32**（`x.cpu().float()`），距离在 fp32 里算。
- `:21-22` `diff = xc - yc[i]` —— 拿**整个 `xc`** 比，**扫全数组 `[0, N)`**，没有 ptr、没有批。
- `:23` `.nonzero()` 在 1-D mask 上返回**升序下标** ⇒ 扫描序 = 全局下标升序。
- `:27-32` 按 `neighbors.tolist()` 的**顺序**取，取满 `max_num_neighbors` 就 `break` ⇒ **first-K 按扫描序**，不是最近 K。
- `:24-25` 剔除 = `neighbors != i`，`i` 是 y 的行号、`neighbors` 是 x 的行号 ⇒ **全局号 `j == i`**，且**由属性门控**。
- `:33-35` **没有任何填充**：命中多少写多少，全无命中才返回 `[2,0]`。
- `:23` 判据是 `dist <= r * r`（**闭区间**）。

### 4.2 `cann/ops-gnn` 的 golden（`test/radius/arch35/golden.py:14-30` 与 `:33-56`）

**同一套语义，多了一个带批的辅助函数**：

```python
def radius_cpu(x, y, r, max_num_neighbors=32, ignore_same_index=False):
    xc = x.cpu().float()
    yc = y.cpu().float()
    rows = []
    cols = []
    for i in range(yc.size(0)):
        diff = xc - yc[i].unsqueeze(0)
        dist = diff.pow(2).sum(1)
        neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
        if ignore_same_index:
            neighbors = neighbors[neighbors != i]
        for n in neighbors[:max_num_neighbors].tolist():
            rows.append(i)
            cols.append(int(n))
    if not rows:
        return torch.empty(2, 0, dtype=torch.long)
    return torch.tensor([rows, cols], dtype=torch.long)


def full_neighbors(x, y, r, ignore_same_index, batches=None):
    """Return every in-radius x index per query in ascending order."""
    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    n, m = x.shape[0], y.shape[0]
    if batches is None:
        bx = torch.zeros(n, dtype=torch.long)
        by = torch.zeros(m, dtype=torch.long)
    else:
        bx, by = batches
    full = [[] for _ in range(m)]
    r2 = float(r) * float(r)
    for q in range(m):
        idx = torch.arange(n, dtype=torch.long)
        mask = bx == by[q].item()
        if ignore_same_index:
            mask = mask & (idx != q)
        if mask.sum().item() == 0:
            continue
        valid_idx = torch.nonzero(mask).flatten()
        diff = x[valid_idx].double() - y[q].double()
        dist2 = (diff * diff).sum(dim=-1)
        full[q] = valid_idx[dist2 <= r2].tolist()
    return full
```

**【事实】**：
- `:14-30` 与 4.1 的 `radius_cpu` **逐条同义**（只把 for-break 换成切片 `[:k]`）。
- `:47` 带批版本用 **`mask = bx == by[q]`（批标签相等）** 选窗，**不是** `[ptr_x[b], ptr_x[b+1])` 的字面写法 —— 但两者在"ptr 由标签前缀和生成"时等价（见 4.4）。
- `:48-49` 剔除仍是 **全局 `idx != q`**，仍由属性门控。
- `:52` `torch.nonzero(mask)` ⇒ 升序。
- `:53` **`full_neighbors` 用 float64（`.double()`）**，而 `radius_cpu` 用 float32 —— 两个函数数值路径不同。
- `:55` 返回**全部**命中，**不截断到 K**（K 由调用方切）。

> 所以 ops-gnn 里**并存两套窗**：`radius_cpu` 全量扫（无 ptr）、`full_neighbors` 批标签交集。这正是 AGENTS.md 纪律 6 记的那件事，**现在有了逐字出处**。

### 4.3 C++ 侧 CPU 参考实现（`csrc/npu/radius/op_host/radius.cpp`）

**`BatchOf`（`:359-373`）** —— 由查询号求批号：

```cpp
// Find the batch containing query q from a prefix-sum pointer, via binary
// search. Returns the batch id in [0, batch_size).
int64_t BatchOf(int64_t q, const int64_t* ptr_y, int64_t batch_size) {
    int64_t low = 0;
    int64_t high = batch_size;
    while (low < high) {
        int64_t mid = (low + high) >> 1;
        if (ptr_y[mid + 1] <= q) {
            low = mid + 1;
        } else {
            high = mid;
        }
    }
    return low;
}
```

⇒ **`ptr_y[b] <= q < ptr_y[b+1]`**，即查询按 `ptr_y` 落批。

**`ScanQueryCpu`（`:375-401`）** —— **四维在这里一次钉死**：

```cpp
// Scan one query's batch on CPU, appending in-radius neighbors (in x-index
// ascending order) to row0/row1, up to max_neighbors.
void ScanQueryCpu(int64_t q, int64_t x_start, int64_t x_end,
                  const double* x_ptr, const double* y_ptr,
                  int64_t feature_dim, double r2, int64_t max_neighbors,
                  bool ignore_same_index, std::vector<int64_t>& row0,
                  std::vector<int64_t>& row1) {
    int64_t kept = 0;
    for (int64_t i = x_start; i < x_end; ++i) {
        if (ignore_same_index && i == q) {
            continue;
        }
        double dist2 = 0.0;
        for (int64_t d = 0; d < feature_dim; ++d) {
            double diff = x_ptr[i * feature_dim + d] - y_ptr[q * feature_dim + d];
            dist2 += diff * diff;
        }
        if (dist2 > r2) {
            continue;
        }
        if (kept < max_neighbors) {
            row0.push_back(q);
            row1.push_back(i);
            ++kept;
        }
    }
}
```

**【事实】逐维**：
- **窗**：`i` 从 `x_start` 到 `x_end`（升序闭开区间），窗由调用方给。
- **序**：`++i` 升序；`kept < max_neighbors` 先到先得 ⇒ **first-K by scan order**。
- **剔除**：`ignore_same_index && i == q`，`i`/`q` 都是**全局下标**，且**属性门控**。
- **判据**：`if (dist2 > r2) continue` ⇒ 保留 `dist2 <= r2`（闭区间），与 golden 的 `<=` 一致，**与任务书文字 `< r` 不一致**（见 §7）。
- **`row0 = q`、`row1 = i`，两者都是全局号**（不是批内局部号）。

**`RadiusCpuFallback`（`:403-437`）** —— 窗怎么来的：

```cpp
// Scalar CPU reference for the float64 fallback (no NPU kernel path). Mirrors
// torch_cluster.radius: for each query q, scan its batch for points within r
// in x-index ascending order, keeping at most max_neighbors.
torch::Tensor RadiusCpuFallback(torch::Tensor x, torch::Tensor y,
                                const torch::Tensor& ptr_x_cpu,
                                const torch::Tensor& ptr_y_cpu,
                                int64_t batch_size, double r, int64_t max_neighbors,
                                bool ignore_same_index) {
    auto x_cpu = x.cpu().contiguous().to(torch::kDouble);
    auto y_cpu = y.cpu().contiguous().to(torch::kDouble);
    const int64_t n = x_cpu.size(0);
    const int64_t m = y_cpu.size(0);
    const int64_t feature_dim = x_cpu.size(1);
    const double* x_ptr = x_cpu.data_ptr<double>();
    const double* y_ptr = y_cpu.data_ptr<double>();
    const int64_t* ptr_x = batch_size > 1 ? ptr_x_cpu.data_ptr<int64_t>() : nullptr;
    const int64_t* ptr_y = batch_size > 1 ? ptr_y_cpu.data_ptr<int64_t>() : nullptr;
    const double r2 = r * r;

    std::vector<int64_t> row0;
    std::vector<int64_t> row1;
    row0.reserve(static_cast<size_t>(n));
    row1.reserve(static_cast<size_t>(n));

    for (int64_t q = 0; q < m; ++q) {
        int64_t batch = (batch_size > 1) ? BatchOf(q, ptr_y, batch_size) : 0;
        int64_t x_start = 0;
        int64_t x_end = n;
        if (batch_size > 1) {
            x_start = ptr_x[batch];
            x_end = ptr_x[batch + 1];
        }
        ScanQueryCpu(q, x_start, x_end, x_ptr, y_ptr, feature_dim, r2,
                     max_neighbors, ignore_same_index, row0, row1);
    }

    const int64_t e = static_cast<int64_t>(row0.size());
    auto row0_tensor =
        torch::from_blob(row0.data(), {e},
                         torch::TensorOptions().dtype(torch::kLong))
```

**【事实】**：
- `:428-434` **`batch_size > 1` ⇒ 窗 = `[ptr_x[batch], ptr_x[batch+1])`（同批闭区间）；`batch_size == 1` ⇒ 窗 = `[0, n)`（全数组）**。
- `:428` **批号取自 `ptr_y`，再用同一批号去索引 `ptr_x`** ⇒ 这是「**按批号对齐**」，不是「按标签交集」；两者只在 `ptr` 由标签前缀和生成时一致。
- `:411-412` 走 **float64**。
- `:439` `e = row0.size()` ⇒ **输出长度 = 命中总数**，不补、不 pad。

**`CompactResult`（`:686-713`）** —— 输出形状的最终裁决：

```cpp
// the compressed result. row0[q*K+p] is always q, so it is rebuilt from counts
// with repeat_interleave; out_row1 is compressed with masked_select. Both ops
// run on the NPU.
torch::Tensor CompactResult(const torch::Tensor& x, const LaunchBundle& b,
                            int64_t m, int64_t max_num_neighbors) {
    const int64_t e = b.counts.sum().item<int64_t>();
    if (e == 0) {
        return torch::stack(
                   {torch::empty({0}, torch::TensorOptions().dtype(torch::kLong)),
                    torch::empty({0}, torch::TensorOptions().dtype(torch::kLong))},
                   0)
            .to(x.device());
    }
    auto long_dev = torch::TensorOptions().dtype(torch::kLong).device(x.device());
    auto arange_k = torch::arange(max_num_neighbors, long_dev);
    // mask = (arange_k[None, :] < counts[:, None]) flattened; [m*K] bool.
    auto mask_t =
        arange_k.unsqueeze(0)
            .expand({m, max_num_neighbors})
            .lt(b.counts.unsqueeze(1).expand({m, max_num_neighbors}))
            .reshape({-1});
    auto compact1 = b.out_row1.masked_select(mask_t);
    auto compact0 = torch::arange(m, long_dev).repeat_interleave(b.counts);
    // The grid-path kernel k-way merges neighbor cells in ascending x-index
    // order, so compact0/compact1 are already in the exact order the CPU
    // reference produces (matches official test_radius.py torch.equal).
    return torch::stack({compact0, compact1}, 0).cpu().to(x.device());
}
```

**【事实】—— 这是"定槽位 vs 压缩"的判决书**：
- `:579` `tiling.workspace_pairs = m * max_num_neighbors;` ⇒ **内部确实开了 `m*K` 的密集槽**（与本题面的 `E = M*K` 同构！）。
- 但 `:691` `e = counts.sum()`、`:707-708` `masked_select` + `repeat_interleave` ⇒ **对外输出被压缩成 `[2, e]`**，`e` = 命中总数，**没有 `(-1,-1)`**。
- `:710-711` 注释明确：kernel 按 **x 升序** 归并，所以输出序 == CPU 参考序 == `test_radius.py` 的 `torch.equal`。
- `:686` `row0[q*K+p] is always q` ⇒ 只有**填满**的槽上 `row0` 恒等于查询号（空槽不参与，因为被压掉了）。

### 4.4 Python 层：`ptr` 是怎么造出来的（`python/ops_gnn/radius.py`）

**`:46-61`**：

```python
def _resolve_batch_size(x, y, batch_x, batch_y, batch_size):
    if batch_size is None:
        batch_size = 1
        if batch_x is not None:
            if x.size(0) != batch_x.numel():
                raise ValueError(
                    "radius: batch_x length must equal x.size(0)")
            batch_size = int(batch_x.max()) + 1
        if batch_y is not None:
            if y.size(0) != batch_y.numel():
                raise ValueError(
                    "radius: batch_y length must equal y.size(0)")
            batch_size = max(batch_size, int(batch_y.max()) + 1)
    if batch_size <= 0:
        raise ValueError("radius: batch_size must be positive")
    return batch_size
```

**`:99-118`**：

```python
    batch_size = _resolve_batch_size(x, y, batch_x, batch_y, batch_size)

    ptr_x: Optional[Tensor] = None
    ptr_y: Optional[Tensor] = None
    if batch_size > 1:
        if batch_x is None or batch_y is None:
            raise ValueError(
                "radius: batch_x and batch_y are required when batch_size > 1")
        arange = torch.arange(batch_size + 1, device=x.device())
        ptr_x = torch.bucketize(arange, batch_x)
        ptr_y = torch.bucketize(arange, batch_y)

    # Pass the torch framework's current NPU stream so the kernel is enqueued
    # on the same stream as the prior H2D / zero-fill work (correct ordering
    # without a device-wide barrier) and the C++ side never Create/Destroy a
    # stream per call.
    stream_handle = int(torch.npu.current_stream().npu_stream)

    return _pybind.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors,
                          num_workers, ignore_same_index, stream_handle)
```

**【事实】—— `Bx/By` 的官方生成规则就在这里钉死**：
- `:99` + `:53/:58`：**`batch_size = max(batch_x.max(), batch_y.max()) + 1`**，`Bx` 与 `By` **被统一成同一个 `B`**。
- `:107-109`：**`ptr = torch.bucketize(arange(B+1), batch_ids)`** ⇒ `ptr[b] = #{j : batch_ids[j] < b}` = 批 `b` 的起始偏移，`ptr[B] = n`。这正是"单调不减 + `ptr[0]=0` + `ptr[B]=N`"的来源，**不是**赛题自己拍的。
- `:91-92` 空输入直接 `torch.empty(2, 0, dtype=torch.long, device=x.device())`。
- `:86-89` `max_num_neighbors` 必须 > 0，**torch_cluster 的 `-1`（不限）模式未实现**。
- `:172-174` `radius_graph` = `radius(x, x, r, batch, batch, K, ..., ignore_same_index=not loop)` —— 即 **`loop` 与 `ignore_same_index` 反向绑定**。

### 4.5 `ptr` 的合法性校验（`radius.cpp:460-478`、`:511-519`）

```cpp
// A prefix-sum batch pointer must start at 0, end at the data length, stay
// non-decreasing and never leave [0, data_len]; otherwise the kernel can
// dereference out-of-range GM addresses.
void ValidatePtr(const torch::Tensor& ptr, int64_t data_len, const char* name) {
    const int64_t* p = ptr.data_ptr<int64_t>();
    const int64_t numel = ptr.numel();
    TORCH_CHECK(numel >= 2, "radius_npu: ", name, " must contain at least 2 elements");
    TORCH_CHECK(p[0] == 0, "radius_npu: ", name, " must start with 0");
    TORCH_CHECK(p[numel - 1] == data_len,
                "radius_npu: ", name, " must end with the data length");
    for (int64_t i = 0; i < numel; ++i) {
        TORCH_CHECK(p[i] >= 0 && p[i] <= data_len,
                    "radius_npu: ", name, " value out of range");
        if (i > 0) {
            TORCH_CHECK(p[i - 1] <= p[i],
                        "radius_npu: ", name, " must be non-decreasing");
        }
    }
}
```

```cpp
    TORCH_CHECK(ctx.ptr_x_npu.numel() == ctx.ptr_y_npu.numel(),
                "radius_npu: ptr_x and ptr_y sizes must match");
    ctx.batch_size = ctx.ptr_x_npu.numel() - 1;
    TORCH_CHECK(ctx.batch_size > 0, "radius_npu: batch_size must be positive");
    ctx.ptr_x_cpu = ctx.ptr_x_npu.cpu().contiguous();
    ctx.ptr_y_cpu = ctx.ptr_y_npu.cpu().contiguous();
    ValidatePtr(ctx.ptr_x_cpu, x.size(0), "ptr_x");
    ValidatePtr(ctx.ptr_y_cpu, y.size(0), "ptr_y");
    ctx.has_batch = ctx.batch_size > 1;
```

**【事实】**
- 四条约束 **`p[0]==0` / `p[-1]==data_len` / `非减` / 值域∈[0,data_len]** —— 与本题面 `L267/L268` **完全一致**。
- **`:511-512` `ptr_x.numel() == ptr_y.numel()` 是硬校验** ⇒ **官方不许 `Bx != By`**（`batch_size` 只取一个数）。
- `:519` `batch_size == 1` 时 `has_batch=false`，批逻辑整体关闭 ⇒ **单批时窗退化为 `[0, n)`**。

### 4.6 任务书原文的关键五行（`radius_task_doc.md`）

| 行 | 原文 |
|---|---|
| `:12` | 超出 `max_num_neighbors` 时 **随机** 采样邻居（与 GPU 一致，非确定性） |
| `:13` | 输出：`edge_index [2, E]` |
| `:62` | **空输入**：返回 `[2, 0]` LongTensor。 |
| `:80-81` | 1. batch sorted；同 batch 内搜索；2. 邻居数超限时的 **随机子采样** 须与 torch_cluster 语义一致（允许非确定性） |
| `:125` / `:172` | 超限随机截断时 **集合等价**（固定 seed 下 bit-wise） / 验收用 **集合等价** 而非 edge 顺序一致 |

---

## 5. 四维逐条对账

### ① 扫描窗

| 候选 | 官方是否采用 | 出处 |
|---|---|---|
| 全数组 `[0,N)` | **✅ 单批时（`batch_size==1`）就是它** | `radius.cpp:429-434`（`x_start=0, x_end=n`）；`golden.py:20`；自测 `:21` |
| 同批闭区间 `[ptr_x[b],ptr_x[b+1])` | **✅ 多批时就是它** | `radius.cpp:431-434` |
| 后缀 `[ptr_x[b], N)` | **❌ 无任何出处** | — |
| 从 `ptr_x[b]` 环绕 | **❌ 无任何出处** | — |

**关键补充【事实】**：两条路的分界是 **`batch_size > 1`**（`radius.cpp:519` `has_batch = batch_size > 1`），而 `batch_size` 由 **`ptr` 长度 - 1** 决定（`:513`）。所以**传了 `ptr_x=[0,N]`（即 `Bx=1`）时窗就是全数组** —— 这解释了为什么 `radius_cpu` 完全没有 ptr 参数却与实现一致。

**批号对齐 vs 标签交集【事实】**：C++ 用 `BatchOf(q, ptr_y)` 得批号再用**同一个号**索引 `ptr_x`（`:428-433`）；golden 的 `full_neighbors` 用 `bx == by[q]`（`golden.py:47`）。在 `ptr = bucketize(arange(B+1), labels)`（`radius.py:107-109`）下二者**恒等**；但若 `Bx != By` 或 `ptr` 不是由连续标签生成，二者会分道 —— 而官方用 `:511` 的 `numel` 相等校验把 `Bx != By` 禁掉了。

### ② 扫描序

- **升序**：`radius.cpp:383` `for (int64_t i = x_start; i < x_end; ++i)`；`golden.py:22` `.nonzero()`；`golden.py:52` `torch.nonzero`。三处一致。
- **first-K 按扫描序**：`radius.cpp:395` `if (kept < max_neighbors)`。**不是按距离排序**。
- **测试强制精确序**：`test/radius/arch35/test_radius.py:252-263`：

```python
    # Exact-order assertion matching the official test_radius.py (torch.equal):
    # the kernel must emit neighbors in x-index ascending order.
    full = full_neighbors(x.cpu(), y.cpu(), 0.6, False)
    exp_row = []
    exp_col = []
    for q, nb in enumerate(full):
        for i in nb[:5]:
            exp_row.append(q)
            exp_col.append(i)
    expected = torch.tensor([exp_row, exp_col], dtype=torch.long)
    assert torch.equal(edge.cpu(), expected), \
        "radius truncation output must be exact x-index ascending order"
```

**⚠️ 官方材料内部矛盾【事实】**：任务书 `:12/:81/:172` 说超限要**随机子采样**、验收用**集合等价**；但下发的 golden（自测 `:27-32`、`golden.py:25`）与 ops-gnn 实现（`radius.cpp:395`）**都是确定性升序 first-K**，且 ops-gnn 自己的测试 `:252-263` 用 `torch.equal` 要求精确序。⇒ **对判分而言，确定性升序才是实际生效的契约**（随机那一套只写在任务书散文里，没有任何代码实现它）。

### ③ 剔除基准

| 候选 | 是否采用 | 出处 |
|---|---|---|
| 全局 `j == i` | **✅ 三处全部采用** | `radius.cpp:384`；`golden.py:24`；`golden.py:49` |
| 批内 `(j-ptr_x[b]) == (i-ptr_y[b])` | **❌ 零出处** | — |
| 无条件恒剔除 `j==i` | **❌** 三处都是 `if (ignore_same_index)` 门控 | `radius.cpp:384`、`golden.py:23`、`golden.py:48` |

**注意【事实】**：`ScanQueryCpu` 的 `i == q` 里，`i` 是 **x 的全局下标**、`q` 是 **y 的全局下标**。在 `x` 与 `y` 是同一张量的常见用法（`radius_graph`，`radius.py:172`）下全局号与局部号只差一个 `ptr` 基址；但**代码写的是全局号**，没有减 `ptr_x[b]`。

### ④ 空槽填充

- **官方零填充**：`E` = 命中总数。证据链：
  - `radius.cpp:439` `const int64_t e = static_cast<int64_t>(row0.size());`
  - `radius.cpp:691` `const int64_t e = b.counts.sum().item<int64_t>();`
  - `radius.cpp:692-697` `e == 0` ⇒ 返回 `[2,0]`
  - `radius.cpp:707-708` `masked_select` / `repeat_interleave` 压缩
  - `golden.py:28-29`、自测 `:33-34`：`if not rows: return torch.empty(2, 0, ...)`
  - `radius.py:91-92`：空输入 ⇒ `[2,0]`
- **`(-1,-1)` 在整个 CANN 组织仓里不存在**（ops-gnn 15 个 radius 路径 + cann-ops-competitions 两份 radius 文件全文检索均无）。
- 内部**确实**有 `m*K` 的密集缓冲（`radius.cpp:579` `workspace_pairs = m * max_num_neighbors`），但那是 kernel 的工作区，**不上交**。

---

## 6. `E / m / k / n / Bx / By` 的形状与数据生成规则 —— 钉死了什么

### 6.1 钉死的【事实】

| 量 | 官方规则 | 出处 |
|---|---|---|
| `k` | 默认 32；必须 > 0；**`-1`（不限）模式不支持**；测试里出现过 `K=4/5/7/10/32/64/96` | `radius.py:39`、`:86-89`；`test_radius.py:120,226,250,323,335,344,351,368` |
| `n` | 由 `x.size(0)` 决定；测试形状 `(128,3)(1024,64)(256,3)(2048,32)(512,128)(1,3)(8,3)(4,64)(10000,3)` | `test_radius.py:46-50` |
| `m` | 由 `y.size(0)` 决定；多数用例 `m = n`（`x` 与 `x` 比），批用例 `m=2/96` | `test_radius.py:230-236`、`:331-335` |
| `D` | 由 `x.size(1)` 决定；测试用到 `D=3`（主）、`D=64`、`D=32`、`D=128`、`D=2`（known case）、`D=1`（1-D 输入） | `test_radius.py:48-50`、`:149`、`:311` |
| `r` | 绝大多数用例 **`r=1.0`**；另有 `1e-9`（空结果）、`1e9`（全命中）、`1.1`、`1.5`、`0.35`、`0.4`、`0.6`、`0.75`、`0.9` | `test_radius.py:89-124`、`:147-157`、`:318-352` |
| `Bx/By` | **`ptr = bucketize(arange(B+1), batch_labels)`**；`B = max(bx.max(), by.max()) + 1`；`ptr[0]=0`、`ptr[B]=N`、非减 | `radius.py:46-61`、`:107-109` |
| `Bx vs By` | **必须相等**（`numel` 校验） | `radius.cpp:511-513` |
| **`E`** | **`E = Σ_q min(hit_q, K)`（命中总数），不是 `M*K`** | `radius.cpp:439,691`；`golden.py:28-30` |
| 空 | `E==0` ⇒ `[2,0]`；`x` 或 `y` 为空 ⇒ `[2,0]` | `radius.cpp:692`；`radius.py:91-92` |

**唯一一个"数值锚点"用例【事实】**（`test_radius.py:147-157`）：

```python
    def test_known_case():
        torch.manual_seed(42)
        x = torch.tensor([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
        y = torch.tensor([[0.0, 0.0], [1.0, 0.0]])
        expected = radius_cpu(x, y, r=1.1)
        assert expected.size(1) == 6
        assert expected.size(0) == 2
```

我按 `radius_cpu` 手算复核：`r²=1.21`；查询 0（`y=(0,0)`）命中 `x[0,1,2]`（`d²=0,1,1`），查询 1（`y=(1,0)`）命中 `x[0,1,3]`（`d²=1,0,1`）⇒ 共 **6** 条，`row0=[0,0,0,1,1,1]`、`row1=[0,1,2,0,1,3]`。与 `size(1)==6` 相符。**【推断】** 这个用例是判 `<=` vs `<` 与"命中即写、无填充"的最小反例，可直接拿来当本地自测。

### 6.2 没有钉死的

- **`E = M*K` 在任何官方文件里都不出现**。官方 `E` 是数据相关的命中数。
- **`(-1,-1)` 填充没有生成器**。
- **`Bx != By` 没有生成器**（被 `radius.cpp:511` 禁掉）。
- **`m` 与 `n` 的独立采样规则没有**：所有测试都是 `radius(x, x, ...)`（`m=n`，同一点集）或写死的 `y`。⇒ **官方从未测过 `m != n` 的"查询集 ≠ 参考集"场景**（`test_known_case` 是唯一例外，`N=4, M=2`）。
- **批的样本数据生成器不存在**：`test_batch_radius`（`:230-236`）与 `test_grid_path_batched`（`:331-335`）都是**手写标签**（`[0,0,1,1]`、`repeat_interleave(arange(3),32)`），没有随机生成批的代码。

---

## 7. 与本题面（`data/statements.md` L242-L312）的差异表

| 项 | 本题面 | 官方（ops-gnn / 比赛自测 golden） | 判定 |
|---|---|---|---|
| 输出形状 | `[2, E]`，**`E = M×K` 定槽位**（`L269`） | `[2, e]`，`e` = 命中总数，**压缩**（`radius.cpp:691`） | **冲突** |
| 空槽 | **`(-1,-1)`**，两行都填（`L257/L269/L310`） | **无空槽概念**，不填 | **冲突** |
| 判据 | `d2 <= r*r`（`L253`） | `d2 <= r*r`（`radius.cpp:392`、`golden.py:22`） | **一致** |
| 扫描序 | 批内 x 升序（`L253/L255`） | 全局 x 升序（`radius.cpp:383`） | **一致**（同批内等价） |
| first-K | 按扫描序截断，非距离（`L255`） | 同（`radius.cpp:395`） | **一致** |
| 剔除 | 全局 `j == i`（`L254` + `L279` 钉死） | 全局 `i == q`，属性门控（`radius.cpp:384`） | **一致** |
| 窗 | 跨 batch 禁止配对（`L271`） | 同批闭区间（`radius.cpp:431-434`） | **一致** |
| `ptr` 端点 | `ptr_x[0]=0`、`ptr_x[Bx]=N`、非减（`L267/268`） | 同（`radius.cpp:467-475`） | **一致** |
| `Bx` vs `By` | **未要求相等**（`Rx=Bx+1`、`Ry=By+1` 分开写） | **强制相等**（`radius.cpp:511`） | **题面更宽** |
| `r` 语义 | `r ≥ 0`（`L271`） | `>0`（任务书 `:60`）；`r=0` 时 `d2<=0` 仅重合点命中 | 轻微差 |
| 随机截断 | 未提 | 任务书说随机，代码是确定性升序 first-K | 官方内部矛盾 |

**核心判断【事实】**：**官方参考实现在"扫描语义"（窗/序/剔除/判据）上与本赛题面逐条吻合；在"输出编码"（定槽位 + `(-1,-1)`）上完全不同。** 前者可以直接抄；后者**没有任何官方源码可抄**，只能按题面自己实现。

---

## 8. 未能确认 / 访问失败

1. **内核侧（`op_kernel/arch35/radius.cpp`）未读**：已确认文件存在且路径可达，但体量较大、对四维无新增信息（作者意图已由 host 的 CPU 参考实现在 `:375-401` 完整给出，且 `:710-711` 注释承认 kernel 与 CPU 参考同序）。**没有读过，不作断言。**
2. **`cann-ops-competitions` 里 4 支队伍提交的 radius 设计文档/实现未定位**：`tasklist` 目录有 200+ 任务目录，递归扫描被 600 条上限截断，未能找到 radius 任务目录名。AGENTS.md 记的 `KuaaMU L83 / gcw L83 / ty1202 L308 / zhouzirui L200` 四份文档**本次未重新取证**，不作引用。
3. **`ops-test-kit` / `cann-bench` 是否含 radius**：扫描各 300 / 200 条未见，但受上限限制，**不构成否定结论**。
4. **`gitcode.com` 单仓信息接口**（`/api/v5/repos/cann/<repo>`）需要 `private-token`，未取。

---

## 9. 对本项目 TP2 的含义（**全部为【推断】**，不是事实）

> 下面几条是我基于以上事实的推测，**未经真机验证**，引用时必须标注为推断。

1. **【推断】** 本题面要求的 `(-1,-1)` 定槽位是**平台侧改写**，不是官方语义。所以"官方 golden 与题面一致、与最强读数冲突"这条历史结论，现在可以拆细：**扫描语义那一半官方确实支持题面；填充那一半官方没有表态（因为它压根不填充）**。⇒ 历史读数里关于"填充/坐标"的困惑，不能靠官方源码裁决。
2. **【推断】** `radius.cpp:395` 的 `if (kept < max_neighbors)` 是在**扫描循环内**判断的，意味着**命中超过 K 时后续点仍被访问但不写入**（不是提前 break）。这解释了为什么 ops-gnn 的 benchmark 在 `N=64K, r=0.3` 上要 20 ms 量级 —— 早退没做。对我们自己的 kernel 而言，**提前 break 是合法的**（题面 `L308` 也写"first-K 截断允许早退"），官方没早退不构成约束。
3. **【推断】** `radius.cpp:511` 的 `ptr_x.numel() == ptr_y.numel()` 说明**官方世界不存在 `Bx != By`**。而我们的题面允许 `Rx != Ry`，历史台账里 `bx != by` 的格子是**我们自己造的**，官方没有任何参考实现覆盖它 —— 这正是 `AGENTS.md §0.0b` 记的"13 维本地从未覆盖"的来源。若判题输入真的出现 `bx != by`，官方语义给不出答案（`BatchOf` 只查 `ptr_y`，`ptr_x` 越界即 UB）。
4. **【推断】** 若要在本地拿一个**逐字可信**的 oracle，最该抄的是 `radius.cpp:375-401` 的 `ScanQueryCpu`（40 行，无依赖，纯 double 计算），把"窗"改成题面的 `[ptr_x[b], ptr_x[b+1])`、把输出改成"定槽位 + `(-1,-1)`"即可。它比任何 Python 版都更接近作者意图（它有明确注释 `Mirrors torch_cluster.radius`）。
5. **【推断】** `test_known_case`（`N=4,M=2,D=2,r=1.1 ⇒ E=6`）是现成的、可手算、能同时区分 `<=`/`<`、能否跳自身、是否填充的**四合一最小用例**，建议直接搬进本地 UT。
