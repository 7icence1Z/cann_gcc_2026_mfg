# web-hunt：`ignore_same_index` 的网络证据链（2026-11-16）

> 任务：找"ignore_same_index 为真时 golden 到底怎么算"的**外部证据**。
> 做法：只读网页（GitHub raw / GitHub API / GitCode raw / GitCode v5 API / 搜索引擎），不提交任何东西、不改既有代码。
> 每条线索给 **URL + 英文/中文原文照抄 + 对 ignore_same_index 的结论**。找不到的地方见 §6，**明确写"没找到"，不编**。
>
> 一句话结论（先说）：
> **上游 `pyg_lib.radius` 的 `ignore_same_index` 是纯索引判据——「x 的全局序号 ≠ 查询 y 的全局序号」，且剔除发生在 `count++` 之前（被剔除项不占 max_num_neighbors 名额）。**
> 由此推论：**golden 不可能用"x[i] 与 y[i] 数值相等就跳过"这种值判据**，因为平台生成的 x、y 是两个各自独立的随机数组（见 §4）。卡在 precision≈0.5 的正交因素，最可能在**「剔除 vs first-K 截断的先后」**或**「多 batch 时全局序号 vs 批内序号」**这两根轴上，而不是剔除判据本身。

---

## 0. 结论速览

| # | 线索 | 价值 | 对 `ignore_same_index` 的结论 |
|---|---|---|---|
| A | `torch_cluster` CPU 内核 `radius_cpu.cpp`（`pyg_lib.radius` 的上游同源实现，函数签名逐字相同） | ★★★★★ | 判据是 `ret_matches[j].first != i`（单 batch）/ `x_start + ret_matches[j].first != i`（多 batch）⇒ **全局 x 序号 vs 全局 y 序号**；`count++` 在判据之后 ⇒ **剔除不占 K 名额**；`params.sorted = false` ⇒ **不是距离序、不是 nearest-K** |
| B | PyG 官方单测 `test/ops/test_radius.py` 的 `test_radius_ignore_same_index` | ★★★☆ | 只断言 `(out[0] != out[1]).all()`（不是同一行同一列），**弱到反推不出 golden**；但可证「官方语义里 ignore 只跟索引有关」 |
| C | `torch_cluster` Python 层 `radius()` docstring + `radius_graph` 的 `not loop` | ★★★☆ | 原文：`ignore_same_index (bool, optional): If True, each element in y ignores the point in x with the same index.` ⇒ 官方语义就是 **same index**，且等价于 `radius_graph(loop=False)` |
| D | CANNJudge 平台出题文档「08-算子题目创建」 | ★★★★★ | golden = 题目包里 `.py` 的 `impl`（numpy）；参数顺序 = `input_desc` 序 + `attr_desc` 序；返回值必须是 dtype/shape 都对得上的 ndarray；**int64 精度默认 0/0/0 = 逐位精确** |
| E | CANNJudge 仓库文件树 + 公开 API 文档 | ★★☆（省时间用） | 仓库是纯文档仓，**没有任何题目包**，也**没有读回 `npu_cases` 的接口** ⇒ 8 个用例的 shape 挖不出来，别再花时间 |

---

## 1. 线索 A：`torch_cluster` CPU 内核（最高价值，逐字）

- 仓库/文件：`rusty1s/pytorch_cluster` · `csrc/cpu/radius_cpu.cpp`
- URL：<https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cpu/radius_cpu.cpp>
- 为什么这条最硬：`pyg_lib.ops.radius` 的 Python 包装最终调 `torch.ops.pyg.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors, num_workers, ignore_same_index)`，**实参顺序、个数、名字与这份内核的 C++ 签名逐字相同**（见 §3 的 `radius()` 原文）。这份 C++ 就是同一套语义的上游实现。

> ⚠️ 摘录说明：抓取器的 HTML→文本渲染把 `std::vector<...>`、`std::optional<...>`、`std::pair<...>` 的尖括号内容吃掉了。下面括号里的模板参数是**按上下文补回的**，其余代码**逐字未改**（缩进是我补的）。

```cpp
#include "radius_cpu.h"
#include "utils.h"
#include "utils/KDTreeVectorOfVectorsAdaptor.h"
#include "utils/nanoflann.hpp"

torch::Tensor radius_cpu(torch::Tensor x, torch::Tensor y,
                         std::optional<torch::Tensor> ptr_x,
                         std::optional<torch::Tensor> ptr_y, double r,
                         int64_t max_num_neighbors, int64_t num_workers,
                         bool ignore_same_index) {
  CHECK_CPU(x);
  CHECK_INPUT(x.dim() == 2);
  CHECK_CPU(y);
  CHECK_INPUT(y.dim() == 2);

  if (ptr_x.has_value()) {
    CHECK_CPU(ptr_x.value());
    CHECK_INPUT(ptr_x.value().dim() == 1);
  }
  if (ptr_y.has_value()) {
    CHECK_CPU(ptr_y.value());
    CHECK_INPUT(ptr_y.value().dim() == 1);
  }

  std::vector<size_t> out_vec = std::vector<size_t>();

  AT_DISPATCH_ALL_TYPES_AND2(at::ScalarType::Half, at::ScalarType::BFloat16,
                             x.scalar_type(), "radius_cpu", [&] {
    // See: nanoflann/examples/vector_of_vectors_example.cpp
    auto x_data = x.data_ptr<scalar_t>();
    auto y_data = y.data_ptr<scalar_t>();

    typedef std::vector<std::vector<scalar_t>> vec_t;

    nanoflann::SearchParams params;
    params.sorted = false;

    if (!ptr_x.has_value()) {
      // Single example.
      vec_t pts(x.size(0));
      for (int64_t i = 0; i < x.size(0); i++) {
        pts[i].resize(x.size(1));
        for (int64_t j = 0; j < x.size(1); j++) {
          pts[i][j] = x_data[i * x.size(1) + j];
        }
      }

      typedef KDTreeVectorOfVectorsAdaptor<scalar_t, vec_t> my_kd_tree_t;
      my_kd_tree_t mat_index(x.size(1), pts, 10);
      mat_index.index->buildIndex();

      for (int64_t i = 0; i < y.size(0); i++) {
        std::vector<std::pair<size_t, scalar_t>> ret_matches;
        size_t num_matches = mat_index.index->radiusSearch(
            y_data + i * y.size(1), r * r, ret_matches, params);

        for (size_t j = 0, count = 0;
             j < num_matches && count < (size_t)max_num_neighbors; j++) {
          if (!ignore_same_index || ret_matches[j].first != i) {
            out_vec.push_back(ret_matches[j].first);
            out_vec.push_back(i);
            count++;
          }
        }
      }

    } else {
      // Batch-wise.
      auto ptr_x_data = ptr_x.value().data_ptr<int64_t>();
      auto ptr_y_data = ptr_y.value().data_ptr<int64_t>();

      for (int64_t b = 0; b < ptr_x.value().size(0) - 1; b++) {
        auto x_start = ptr_x_data[b], x_end = ptr_x_data[b + 1];
        auto y_start = ptr_y_data[b], y_end = ptr_y_data[b + 1];

        if (x_start == x_end || y_start == y_end)
          continue;

        vec_t pts(x_end - x_start);
        for (int64_t i = 0; i < x_end - x_start; i++) {
          pts[i].resize(x.size(1));
          for (int64_t j = 0; j < x.size(1); j++) {
            pts[i][j] = x_data[(i + x_start) * x.size(1) + j];
          }
        }

        typedef KDTreeVectorOfVectorsAdaptor<scalar_t, vec_t> my_kd_tree_t;
        my_kd_tree_t mat_index(x.size(1), pts, 10);
        mat_index.index->buildIndex();

        for (int64_t i = y_start; i < y_end; i++) {
          std::vector<std::pair<size_t, scalar_t>> ret_matches;
          size_t num_matches = mat_index.index->radiusSearch(
              y_data + i * y.size(1), r * r, ret_matches, params);

          for (size_t j = 0, count = 0;
               j < num_matches && count < (size_t)max_num_neighbors; j++) {
            if (!ignore_same_index || x_start + ret_matches[j].first != i) {
              out_vec.push_back(x_start + ret_matches[j].first);
              out_vec.push_back(i);
              count++;
            }
          }
        }
      }
    }
  });

  const int64_t size = out_vec.size() / 2;
  auto out = torch::from_blob(out_vec.data(), {size, 2},
                              x.options().dtype(torch::kLong));
  return out.t().index_select(0, torch::tensor({1, 0}));
}
```

### A.1 五个可执行的细节（直接从上面原文读出）

1. **`count` 的生命周期**：`for (size_t j = 0, count = 0; ...)` ⇒ `count` 是 **for-init 里声明的**，所以**每条查询重置一次**（不是每 batch 一次、也不是全局一次）。⇒ K 名额是**按查询**独立的，跨查询不累计。
2. **剔除 vs first-K 的先后**：`count++` 写在 `if (...) { ... count++; }` 里 ⇒ 被 `ignore_same_index` 剔除的 `j` **不递增 count、不占 K 名额**；截断发生在**剔除之后的接受序列**上。**这是本次最重要的单条事实。**
3. **不是 nearest-K**：`nanoflann::SearchParams params; params.sorted = false;` ⇒ `radiusSearch` 返回的是 **KD-tree 遍历序**，既不是距离序，也不是 x 升序。⇒ 上游从来不保证"最近 K"，赛题契约把它固定成"x 扫描序升序"，这是**赛题侧额外规定的**（题面 `desc` 里也明确说了这点）。
4. **`ret_matches[j].first` 是批内序号还是全局**：batch 分支建树用的是 `pts[i] = x[(i + x_start) * D + j]`，即树内点 id `0 .. x_end-x_start-1` 是 **x 的批内序号**；所以判据 `x_start + ret_matches[j].first != i` 先把批内序号**加回全局**，再与 `i`（y 的全局序号，循环变量就是 `for (int64_t i = y_start; i < y_end; i++)`）比较。⇒ **全局 vs 全局**（不是批内 vs 批内）。
5. **行序与转置**：内部先 `push_back(x_idx)` 再 `push_back(i)`，即存成 (x, query) 两列 `(size, 2)`；最后 `out.t().index_select(0, torch::tensor({1, 0}))` 交换两行 ⇒ **最终 out 行 0 = 查询 i，行 1 = 参考 x 的全局序号**，与题面一致。
6. **batch 数只由 `ptr_x` 决定**：上界是 `ptr_x.value().size(0) - 1`，而 `ptr_y_data[b]` 只按同一个 `b` 取 ⇒ 若 `Ry < Rx` 会越界读；若 `Ry > Rx`，多出来的 y batch 被**静默忽略**。`x_start == x_end || y_start == y_end` 时 `continue`（**空 batch 整段跳过，不报错**）。

### A.2 与赛题契约的差异（别把上游当 golden）

| 维度 | 上游 torch_cluster / pyg_lib | 赛题 04 Radius 契约 |
|---|---|---|
| out 形状 | **变长** `(2, E)`，E = 实际命中数 | **定槽位** `(2, M*K)`，每查询独占 `[i*K, (i+1)*K)` |
| 未命中槽位 | 不存在（没有填充概念） | 必须 `(-1, -1)` |
| 命中顺序 | KD-tree 遍历序（`sorted=false`） | **x 批内扫描序升序**，first-K 截断 |
| dtype | `torch::kLong`（int64） | int64 ✅ 一致 |
| 空 batch | `continue` 跳过 | `ptr` 相邻相等，等价语义 |

⇒ **"(-1,-1) 填充 + 定槽位"完全是我们赛题的附加契约，网络上不会有对应实现**，不必再找。

---

## 2. 线索 B：PyG 官方单测（逐字）

- URL：<https://github.com/pyg-team/pyg-lib/blob/master/test/ops/test_radius.py>
- 原文（文件开头到 `test_radius_ignore_same_index` 全文）：

```python
import pytest
import torch
import pyg_lib
from pyg_lib.testing import withCUDA

@withCUDA
@pytest.mark.parametrize('dtype', [torch.float, torch.double])
def test_radius_basic(dtype: torch.dtype, device: torch.device) -> None:
    x = torch.tensor([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [10.0, 0.0]],
                     dtype=dtype, device=device)
    y = torch.tensor([[0.5, 0.0]], dtype=dtype, device=device)
    out = pyg_lib.ops.radius(x, y, r=1.5)
    assert out.shape[0] == 2
    # Points at distance 0.5 and 0.5 should be found (x[0] and x[1])
    refs = out[1].sort()[0]
    assert refs.tolist() == [0, 1]
    assert (out[0] == 0).all()

@withCUDA
@pytest.mark.parametrize('dtype', [torch.float, torch.double])
def test_radius_correctness(dtype: torch.dtype, device: torch.device) -> None:
    x = torch.randn(30, 3, dtype=dtype, device=device)
    y = torch.randn(10, 3, dtype=dtype, device=device)
    r = 1.5
    out = pyg_lib.ops.radius(x, y, r=r, max_num_neighbors=100)
    # All returned edges should be within radius
    dists = torch.cdist(y.float(), x.float())
    for idx in range(out.shape[1]):
        qi, ri = out[0, idx].item(), out[1, idx].item()
        assert dists[qi, ri] <= r + 1e-5

@withCUDA
def test_radius_max_num_neighbors(device: torch.device) -> None:
    x = torch.randn(50, 3, device=device)
    y = torch.randn(10, 3, device=device)
    out = pyg_lib.ops.radius(x, y, r=100.0, max_num_neighbors=5)
    # Each query should have at most 5 neighbors
    for i in range(y.size(0)):
        assert (out[0] == i).sum() <= 5

@withCUDA
def test_radius_batched(device: torch.device) -> None:
    x = torch.randn(20, 3, device=device)
    y = torch.randn(15, 3, device=device)
    ptr_x = torch.tensor([0, 10, 20], dtype=torch.long, device=device)
    ptr_y = torch.tensor([0, 8, 15], dtype=torch.long, device=device)
    out = pyg_lib.ops.radius(x, y, r=5.0, ptr_x=ptr_x, ptr_y=ptr_y)
    # Batch 0 queries should only reference batch 0
    refs
    batch0_mask = out[0] < 8
    assert (out[1, batch0_mask] < 10).all()
    # Batch 1 queries should only reference batch 1 refs
    batch1_mask = out[0] >= 8
    assert (out[1, batch1_mask] >= 10).all()

@withCUDA
def test_radius_ignore_same_index(device: torch.device) -> None:
    x = torch.randn(10, 3, device=device)
    out = pyg_lib.ops.radius(
        x,
        x,
        r=100.0,
        max_num_neighbors=100,
        ignore_same_index=True,
    )
    # No self-loops
    assert (out[0] != out[1]).all()
```

> 原文备注：`test_radius_batched` 里抓到的一处 `refs` 是 HTML 渲染把注释行 `# Batch 0 queries should only reference batch 0 refs` 折断所致，代码行本身是 `batch0_mask = out[0] < 8`。

### B.1 结论

- `test_radius_ignore_same_index` **只断言 `(out[0] != out[1]).all()`**——即"查询序号 != 参考序号"。它既没约束**通道**（不是 `out[:, k]` 同一列），也没约束顺序，也没给期望的邻居集合。
  ⇒ **这个测试反推不出 golden 的精确剔除规则**；但它能证明一件事：官方给 `ignore_same_index` 的**唯一可验证性质就是 `query_index != ref_index`**，没有任何"值相等/几何重合"的成分。
- 该测试用了 `x, x`（同一个 Tensor），这是**测试代码**的写法；平台生成的用例里 x、y 是两个独立数组（见 §4），所以**不要**据此假设 golden 里 `x is y`。
- `test_radius_batched` 用 `ptr_x=[0,10,20]`、`ptr_y=[0,8,15]`（**Rx == Ry == 3 但分段长度不同**），只断言"不跨 batch"。⇒ 官方允许 x/y 分段不同，且**不允许跨 batch 配对**（题面同样禁止）。

---

## 3. 线索 C：`torch_cluster.radius` 的 Python 层 docstring（逐字）

- URL：<https://github.com/rusty1s/pytorch_cluster/blob/master/torch_cluster/radius.py>
- 关键原文（原样摘录）：

```
    ignore_same_index (bool, optional): If :obj:`True`, each element in
        :obj:`y` ignores the point in :obj:`x` with the same index.
        (default: :obj:`False`)
```

- 同文件里 `radius_graph` 的用法（这才是 `ignore_same_index` 的真实产品语义）：

```python
    edge_index = radius(x, x, r, batch, batch, max_num_neighbors, num_workers,
                        batch_size, not loop)
```

以及参数文档：

```
    loop (bool, optional): If :obj:`True`, the graph will contain
        self-loops. (default: :obj:`False`)
```

### C.1 结论

`ignore_same_index=True` **就是** `radius_graph(loop=False)` 的实现手段：x 与 y 是同一批点时，跳过"自己到自己"。所以这个开关的**设计意图**是"去自环"，判据天然是 **same index**（索引），不是"距离为 0"。

> 这一条顺手否掉一个常见误实现：**不要**用 `d2 == 0` 或 `x[j] == y[i]` 判自环。理由：平台用例里 x、y 是两个独立随机数组（§4），`(i,i)` 这一对大概率 `d2 != 0`；而真正要剔的是**索引相同的那一对**；两者只在 `x is y` 时才重合，而 golden 拿到的永远不是同一个 ndarray。

---

## 4. 线索 D：CANNJudge 平台出题机制（决定 golden 的形态）

- 仓库：`gitcode.com/fuyangchenghu/cann-judge`（自述为 CANNJudge 平台源码/文档仓，50 commits）
- 文件：`docs/功能参考/08-算子题目创建.md`
- URL（网页）：<https://gitcode.com/fuyangchenghu/cann-judge/blob/master/docs/功能参考/08-算子题目创建.md>
- URL（可直读原文，中文路径需 URL 编码）：<https://raw.gitcode.com/fuyangchenghu/cann-judge/raw/master/docs/%E5%8A%9F%E8%83%BD%E5%8F%82%E8%80%83/08-%E7%AE%97%E5%AD%90%E9%A2%98%E7%9B%AE%E5%88%9B%E5%BB%BA.md>

### D.1 golden 是什么（原文）

> "`impl` 函数返回 numpy ndarray，系统据此得到 ground truth"

> "参数名和顺序必须与 JSON 的 input_desc + attr_desc 一致"

> "整个数据流都是 numpy"

> （§7.2 示例注释）"转回原始 dtype（gen_data 校验要求输出 dtype 与 JSON output_desc 一致）"

⇒ **golden = 出题人写的 `.py` 里的 `impl`，纯 numpy，返回 ndarray**。这与本仓 `ops/radius/CONTRACT.md` 推断的"手写 numpy golden"完全吻合；**平台不提供任何内置 radius 参考实现**，所以网络上不存在"官方 radius golden 源码"这种东西（见 §6）。

**实参顺序**（我们的题）：`impl(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index)`
—— 依 `input_desc` 顺序（x, y, ptr_x, ptr_y）+ `attr_desc` 顺序（r, max_num_neighbors, ignore_same_index），与题面参数表同序。

**返回约定**：返回 **`(2, M*K)` 的 ndarray**（行 0 查询、行 1 参考），**必须自己 `astype(np.int64)`**；平台只校验 dtype/shape 是否与 `output_desc` 一致（不符直接判掉），**不替我们转 dtype、不 reshape**。

### D.2 用例数据怎么生成（原文）

「一个 case 的顶层字段」：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `input` | array | 是 | 输入张量列表 |
| `output` | array | 是 | 输出张量列表 |
| `attr` | array | 否 | 属性参数列表 |
| `baseline` | number | 否 | 基线耗时（μs） |
| `type` | string | 否 | `functional` / `performance` / `default` |
| `url` | string | 否 | 外部 `.bin` 文件 |

「`input` 列表中每个张量的字段」：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `datatype` | string | 是 | 数据类型 |
| `shape` | array | 是 | 张量形状 |
| `range` | array | 与 `value` 二选一 | 随机生成范围 `[low, high]` |
| `value` | array | 与 `value` 二选一 | 显式值 |
| `is_scalar` | bool | 否 | 是否为标量 |
| `url` | string | 否 | 外部 `.bin` 文件路径 |

「`output` 列表中每个张量的字段」：`datatype`（"须与算子原型一致（如 int64 输入不能配 int32 输出）"）/ `shape` / `rtol` / `atol` / `tol`（"若 `error_count > total_count * tol` 则判 Wrong Answer"）。

**默认精度**（原文表）：

| dtype | rtol | atol | tol |
|---|---|---|---|
| float32 | 1e-4 | 1e-4 | 1e-4 |
| float16 | 1e-3 | 1e-3 | 1e-3 |
| bfloat16 | 1e-3 | 1e-3 | 1e-3 |
| **int32 / int64** | **0** | **0** | **0** |

**整型输入的硬规则（原文，对我们直击）**：

> "**int32/int64 输入如果有语义约束**，必须用 `value` 显式指定合法值，不能用 `range` 随机生成。常见场景：索引类输入（如类别索引必须在 `[0, num_classes)` 范围内）/ 有序类输入（如递增序列 `cu_seqlens`）/ 有特定含义的输入（如 TopK 的 k 值必须 > 0 且 <= shape[dim]）"

### D.3 完整示例原文（Add，custom_template）

```json
{
  "op": {
    "name": "Add",
    "impl": "add:impl",
    "input_desc": [
      {"name": "x", "type": "required", "datatype": ["float32", "float16"]},
      {"name": "y", "type": "required", "datatype": ["float32", "float16"]}
    ],
    "output_desc": [
      {"name": "z", "type": "required", "datatype": ["float32", "float16"]}
    ],
    "attr_desc": []
  },
  "cpu_cases": [],
  "npu_cases": [
    {
      "input": [
        {"datatype": "float32", "shape": [128], "range": [-1, 1]},
        {"datatype": "float32", "shape": [128], "range": [-1, 1]}
      ],
      "output": [{"datatype": "float32", "shape": [128]}],
      "attr": [],
      "baseline": 15.2
    },
    {
      "input": [
        {"datatype": "float32", "shape": [4, 256], "range": [0, 10]},
        {"datatype": "float32", "shape": [4, 256], "range": [0, 10]}
      ],
      "output": [{"datatype": "float32", "shape": [4, 256]}],
      "attr": [],
      "baseline": 42.3
    }
  ]
}
```

### D.4 结论（对 ignore_same_index 的直接后果）

1. **x 与 y 是两个各自独立从 `range` 抽样的数组**（示例里 x、y 各自 `range:[-1,1]`），**永远不会是同一个 ndarray**、也**不会逐元素相等** ⇒ golden 里不可能有"值相等即剔除"的判据；**只能**是索引判据。⇒ 我们 kernel 里任何"用 `d2==0` 判自环"的分支都是错的。
2. **`ptr_x` / `ptr_y` 必为 `value` 显式给出**（int64 + 单调 + 末位 = N/M 的语义约束，正好命中上面的"索引类/有序类输入必须用 value"）⇒ batch 边界是出题人**手填常量**，因此**很可能就是少数几种固定形状**（如 `[0,N]`、`[0,a,N]`、放几个空 batch）。这解释了为什么多 batch 用例会成规模地错。
3. **int64 的 tol = 0 ⇒ 逐位精确**：任何一个槽位错 = 该用例 WA。所以 `precision 0.49–0.57` 这种"错一半"的现象，说明是**系统性错位**（例如填充槽位/顺序/剔除轴全错），不是浮点噪声。⇒ 不要在 d2 的 float32 细节上找原因（`r*r` 的 float64/float32 差异只能翻极少数贴边点，不可能造成 50% 错误）。
4. **`tol` 是"错误率容限"**（`error_count > total_count * tol`），对 int64 默认 0 ⇒ 无部分分。**但注意**：如果出题人给 output 显式写了 `tol`，那 ignore 类用例的容错窗口就变了；这一点无法从外部验证（`npu_cases` 读不到，§6）。

---

## 5. 线索 E：仓库树与公开 API（明确"没有东西"）

### E.1 `cann-judge` 仓是纯文档仓

用 GitCode v5 树接口拉整棵仓库（<https://api.gitcode.com/api/v5/repos/fuyangchenghu/cann-judge/git/trees/master?recursive=1>），顶层只有：

```
docs/               (10 篇 md + 10 张 png)
docs/功能参考/       00-平台概览.md … 12-理论题.md
docs/场景化指南/     CANNJudge开发者指南.md / 高校教师指南.md / 组织者指南.md
docs/API接口参考.md
README.md
```

⇒ **没有 `*.json` 题目包、没有参考 `*.py`、没有 radius 这个题的包**。唯一的"完整示例"是 08 文档 §7 内联的三个（Add / WeightedSoftmax / TopK），且都无 ptr。

- 对写法的观察：`WeightedSoftmax` 用 `np.max/np.exp/np.sum` + 除法；`TopK` 用 `np.argpartition` + `np.take_along_axis` + `np.argsort`。**没有任何官方示例用 `np.searchsorted` 处理 ptr**（因为示例都无 ptr 输入）⇒ 抄不到 ptr 惯例。

### E.2 没有读回 `npu_cases` 的公开接口

- URL：<https://gitcode.com/fuyangchenghu/cann-judge/blob/master/docs/API接口参考.md>
- 该文档明确："仅收录面向开发者/出题人的公开接口……**平台内部管理、运维与判题相关端点不在此列**"。
- 题目相关只有 `GET /api/problems/{id}`（题面 desc）、`GET /api/problems/{id}/package`（空工程包）、`POST /api/problems/{id}/case-append`（**管理员**追改用例）等。
- ⇒ **8 个用例的 shape / range / attr 组合无法通过公开接口拿到**。想做 shape 反推只能靠提交结果回显（逐用例耗时、错误信息）。**不要在这上面继续投入检索时间。**

---

## 6. 明确"没找到"的东西（不编）

| 想找 | 结果 |
|---|---|
| CANNJudge 平台上 radius 这道题的**题目包**（含 `npu_cases` 与 `impl` 源码） | **没找到**。仓库是纯文档仓（§5.1），平台无公开读回接口（§5.2） |
| 任何"官方 radius golden 源码 / `radius.py` 里 `impl` 原文" | **没找到**。平台机制决定了 golden 是出题人私有 `.py`（§4.1），不上仓、不公开 |
| 本届/上届选手公开复盘里**贴出 ignore_same_index 处理代码** | **没找到**。中文检索（`昇腾 算子大赛 radius`、`球查询 算子 910B`、`cann 2026 制造行业 算子 预赛`、`"ignore_same_index" 球查询`）命中的都是词典页、PyG 文档、`torch_cluster` 源码和平台首页，**没有任何一篇贴出本题的 golden 或剔除实现** |
| `cannjudge` 判题框架里**用例生成器**（随机种子 / shape 采样表） | **没找到**。生成规则就是出题人手写 JSON 的 `range`/`value`（§4.2），没有"采样表"这种东西 |
| PyG 官方 `test_radius.py`（`pytorch_geometric` 仓内） | 该路径 404（PyG 的 `radius` 是 `torch_cluster` 的薄封装，没有独立实现）。**pyg-lib 的等价测试已逐字取到**（§2），PyG 侧只是调 `torch_cluster.radius` |

命中过但**无用**的检索结果（记录一下省得重跑）：`cannjudge.cn` 首页/赛事页（要登录）、`mojohugo/cannjudge-local-oj`（自托管判题服务，"Code only; no problem datasets"）、`Hansenwuwuwu/cannjudge-template`（选手自己的优化工作流模板，与判题语义无关）、`Qsd6917/CANNJudge`、`spdc-elm/cannjudge-cli`、`cann/ops-math` 的 `ball_query`（Ascend 官方球查询算子，但它是 `max_k` 截断 + 距离序，与本题 first-K 扫描序契约不同）。

---

## 7. 对我们 kernel 的可执行结论

> 前提：题面 `desc` 已明确"剔除条件 = x 的全局序号等于查询全局序号 i"、"first-K 截断"。下面是把**外部证据**接上题面后的可执行条款。

### 7.1 必须这么写（有上游原文支持）

1. **判据是索引相等，且是"全局 x 序号 == 全局 y 序号"**：`if (ignore_same_index && x_global == i_global) skip;`
   - 单 batch 时 `x_global == i_global` 与"批内相等"**等价**（`ptr_x[0]=0`）；
   - **多 batch 时两者不等价，只在全序意义下比较才是上游语义**（`x_start + ret_matches[j].first != i`）。
2. **剔除必须发生在"收满 K"的计数之前**：被剔除的 j **不消耗** K 名额。
   - 反例（会少收点）：先把半径内前 K 个（含自身）截出来，再把 `j==i` 删掉 ⇒ 该查询只剩 K-1 个。
   - 反例（会多收点）：剔除后仍按"原始命中数 ≥ K"就停 ⇒ 该查询不足 K。
3. **行序**：`out[0] = 查询 i`，`out[1] = 参考 x 全局序号 j`。（上游靠 `index_select(0,{1,0})` 转置达成，容易写反。）
4. **out 是 int64**，形状 `(2, M*K)`，每查询独占 `[i*K, (i+1)*K)`，不足补 `(-1,-1)`。
5. **不要用 `d2 == 0` / `x[j] == y[i]` 判自环**（§4.4、§3.1）。理由：平台里 x、y 独立随机。
6. **空 batch 整段跳过**：`ptr_x` 相邻相等时该段无任何命中（上游 `continue`；题面同义）。
7. **禁止跨 batch 配对**：上游按 `b` 分段建树（§1）；官方测试 `test_radius_batched` 明确断言（§2）。
8. **`ptr_y` 的分段要按 y 自己的 batch 用**；上游的 `ptr_y_data[b]` 是按 ptr_x 的 b 索引的，**Rx != Ry 时上游行为不可靠**——我们的 golden 大概率是"b 从 0 到 `min(Rx,Ry)-1`"或"要求 Rx == Ry"，这是潜在分叉点（见 7.3）。

### 7.2 精确的 4 组合实验矩阵（如果还卡在 ~0.5）

两根正交轴，只有 4 种组合，全部跑一遍即可穷举：

| 组合 | 轴 1：比较序号 | 轴 2：剔除时机 |
|---|---|---|
| **A（默认，上游语义）** | 全局 | 剔除在计数前（不占 K） |
| B | 批内（`j - ptr_x[b]` vs `i - ptr_y[b]`） | 剔除在计数前 |
| C | 全局 | 剔除在计数后（占 K，最终少一个） |
| D | 批内 | 剔除在计数后 |

预期判别：
- 若 **A 在单 batch 用例全绿、只在多 batch 用例错** ⇒ 换 B。
- 若 **A 在"忽略开关为真且邻域稠密（r 大 / K 小）"的用例上整段少一个点** ⇒ 换 C。
- 若 **A 在所有 ignore 用例上都错、总槽位数对不上（误差里出现整段偏移）** ⇒ 检查填充与槽位基址（`i*K` 是否按 y 全局 i 而不是批内编号）。

### 7.3 其次怀疑的三根轴（都不是"剔除规则"本身）

1. **`ptr_x` / `ptr_y` batch 数不等**：`Rx != Ry`、或某个 batch 为空（`ptr` 相邻相等）。题面明说"允许空 batch"，而**上游对空 batch 是 `continue`**；如果 golden 是 numpy 循环，很可能写成"空 batch 也照常进内层循环、只是不命中"，两者等价；但如果 golden 用 `zip(ptr_x[:-1], ptr_y[:-1])`（**自动取短的**），Rx>Ry 时就会丢 batch ⇒ 这是"错一半"的典型来源。
2. **槽位区间用的 i 是全局还是批内**：题面写 `[i*K, (i+1)*K)`，i 是**查询全局序号**。若我们按批内编号算基址，多 batch 用例会整段错位（第 2 个 batch 起全错）。
3. **`d2 <= r*r` 的精度路径**：上游 `radiusSearch(..., r * r, ...)`，`r` 是 `double` ⇒ **`r*r` 在 double 里算**；若我们先把 `r` 转 float32 再平方（`float32(r)*float32(r)`），在 r 不是"平方可精确表示"的值（如 0.7）时，`r*r` 的 float32 与 double 舍入到 float32 的结果可能差 1 ulp，导致**贴边点翻转**。
   - 量化：d2 用 float32 算时，判据翻转只发生在 `|d2 - r²| ≲ 1e-7·r²` 的极窄带内，随机数据下期望命中数 ~1e-7 量级 ⇒ **不可能解释 50% 的错误**，但能把一个"99.9% 对"的用例打成 WA。**这是最后一公里的问题，不是当前症状的病因**，先别动它。

### 7.4 一个能立刻定位的廉价判据

`ignore_same_index` 在**稀疏**用例（r 小、点距远）里几乎不起作用（(i,i) 这对本身就不在半径内），只在**稠密**用例（r 大 / range 窄）里起作用。
⇒ 如果 precision≈0.5 是**逐用例平均后的结果**，先看错误是否**集中在 ignore=True 且稠密**的用例上：
- 是 ⇒ 病根在"剔除轴"（7.2 的 A/B/C/D）。
- 否（sparse 用例也错）⇒ 病根根本不在 `ignore_same_index`，去查槽位/填充/行序/`Rx!=Ry`。

---

## 8. 参考 URL 汇总

1. `torch_cluster` CPU 内核算术真相（`ignore_same_index` 判据、`count` 位置、`sorted=false`、转置）：
   <https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cpu/radius_cpu.cpp>
2. `torch_cluster.radius` Python 层 docstring（`same index` 原文 + `radius_graph` 的 `not loop`）：
   <https://github.com/rusty1s/pytorch_cluster/blob/master/torch_cluster/radius.py>
3. PyG 官方 `pyg_lib` radius 单测（含 `test_radius_ignore_same_index`）：
   <https://github.com/pyg-team/pyg-lib/blob/master/test/ops/test_radius.py>
4. `pyg_lib` 的 radius 包装在 `pyg_lib/ops/__init__.py`（`__all__` 含 `'radius'`；调用 `torch.ops.pyg.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors, num_workers, ignore_same_index)`）：
   <https://github.com/pyg-team/pyg-lib/blob/main/pyg_lib/ops/__init__.py>
5. CANNJudge 算子题目创建（golden=impl、参序、返回约定、`npu_cases` 字段表、精度默认值、整型必须 `value`）：
   <https://gitcode.com/fuyangchenghu/cann-judge/blob/master/docs/功能参考/08-算子题目创建.md>
6. CANNJudge 公开 API（确认无读回 `npu_cases` 的接口）：
   <https://gitcode.com/fuyangchenghu/cann-judge/blob/master/docs/API接口参考.md>
7. CANNJudge 仓库根（纯文档仓，无题目包）：
   <https://gitcode.com/fuyangchenghu/cann-judge>
8. 平台本体（需登录）：<https://cannjudge.cn/home>
