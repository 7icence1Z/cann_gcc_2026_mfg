# Radius 算子实现调研：空间结构、K 语义与可移植性

> **范围**：纯文献 / 源码调研。没有跑机器、没有提交判题、没有修改任何既有包。
> **证据标签**：`【源码实证】`＝直接读到上游源码或官方 docstring；`【论文实证】`＝论文原文；`【二手转述】`＝博客/摘要/他人总结；`【推导】`＝从已读材料推出、但未在上游实现中出现；`【推测】`＝未验证的性能判断。
> **本地副本**：`build/research/impl-survey/_sources/`。行号按本次下载版本，上游默认分支之后可能变化；每个 §2 小节都给了上游 URL。
> **性能数字**：项目现有读数只作背景，**不是本报告实测**；所有收益预期都标 `[UNVERIFIED]`。

---

## §0 一句话结论

1. 成熟实现里，“按输入扫描序取前 K”只出现在**逐查询线性扫描**的暴力 ball-query / radius kernel 中：PyG/pyg-lib CUDA、torch_cluster CUDA、PyTorch3D `ball_query`、PointNet++ `ball_query` 都是“每个 query 内部按 `j` 升序扫、第 K 个命中即停”（前两者与 PyTorch3D 是一线程一 query，PointNet++ 是一线程按 stride 处理多个 query）；PCL `OrganizedNeighbor` 在默认 `sorted_results=false`、调用者传 `max_nn=K` 时，也是按存储序扫描一个投影窗口后截断。
2. 本次调研到的**树/哈希类**空间索引实现都不保索引序：PCL `KdTreeFLANN`/FLANN 返回**最近** `max_nn` 并按距离排序，PCL `OctreePointCloudSearch` 返回八叉树 DFS（Morton）序的前 `max_nn`，PyG 的 CPU 路径用 nanoflann kd-tree 的 **unsorted** 结果截断（官方 docstring 自认“偏向某些象限”），HOOMD/CompactNSearch 的网格/哈希按 cell 序输出；唯一的例外是 PCL `OrganizedNeighbor`——它用投影窗口做预筛，但仍按图像存储序扫描并截断。
3. 因此，“每核只扫自己的连续索引块 + 不建全局表 + 全局扫描序前 K”在本次调研的成熟实现中**没有先例**；但它可以用“连续块划分 + 每核局部前 K + 按核序拼接”精确做到（§3.1），这是本 survey 认为最值得先试的方向。

---

## §1 六类实现对比表

| 类别 | ① 空间结构 | ② 构建代价 / 是否每 query 重建 | ③ 查询代价 | ④ 内存 / 局部性 | ⑤ 与“扫描序前 K”兼容性 | ⑥ 映射到几十 SIMD 核 + 192 KB + 无随机写 |
|---|---|---|---|---|---|---|
| **1. PyG `radius`/`radius_graph`**（pyg-lib；torch_cluster 同构） | CUDA：**无结构**，逐查询线性扫描。CPU：nanoflann kd-tree。 | CUDA：0，不建表。CPU：每次调用建 kd-tree，约 O(n log n)。 | CUDA：O(n)/query，命中 K 即停。CPU：O(log n + hits)，但返回遍历序。 | 只读 x/y 连续数组；无额外结构；GPU 一个线程/查询，读合并。 | **CUDA 完全兼容**：升序 `j`、前 K、`-1` 填充。**CPU 不兼容**：kd-tree 遍历序 + 截断。 | 线性扫描可直接移植；n 大时 O(n)/query 是瓶颈。kd-tree 不可移植。 |
| **2. PyTorch3D `ball_query`/`knn`** | 两者都**无索引**；`ball_query` 线性扫描，`knn` 线性扫描 + `MinK`。 | 0。 | `ball_query`：O(n)/query，命中 K 即停；`knn`：全扫 O(n)/query。 | 连续读；输出 m×K；无额外结构。 | `ball_query` **兼容**（`p2` 中前 K 个）；`knn` **不兼容**（最近 K、距离序）。 | 直接可移植；`skip_points_outside_cube` 的逐点 AABB 预筛也可移植。 |
| **3. PointNet++ `ball_query`** | **无索引**；block per batch，thread 覆盖 query。 | 0。 | O(n)/query，命中 `nsample` 即停。 | 连续读；输出 m×K；无额外。 | **兼容**（升序 `k` 的前 `nsample` 个），但 padding 是“重复首命中/0”，不是 `-1`。 | 直接可移植；需把 padding 改成 `(-1,-1)`。 |
| **4. PCL**（Organized / KdTreeFLANN / Octree） | Organized：**投影图像窗口**；KdTree：kd-tree；Octree：八叉树。 | Organized：O(1)（要求 organized cloud）；KdTree/Octree：一次 O(n log n)。 | Organized：窗口像素数；KdTree：O(log n + k)；Octree：O(log n + 访问节点)。 | Organized：图像局部性好；KdTree/Octree：指针跳转、随机读，树内存 O(n)。 | Organized 默认 **兼容存储序前 `max_nn`**；KdTree **不兼容**（最近 `max_nn`、距离排序）；Octree **不兼容**（DFS/Morton 序）。 | 只有 Organized 的“窗口 + 保序扫描”可移植；树不可移植。 |
| **5. GPU 通用**（Uniform Grid / Spatial Hash / Tiled / Sort-then-Range） | 固定网格 + cell list；哈希表；分块距离矩阵；按 cell 排序。 | Grid/Hash：O(n) + 可选 O(n log n) 排序；Tiled：0；Sort：O(n log n)。 | Grid：27 邻域；Hash：27 格；Tiled：O(mn) 距离；Sort：排序 + range。 | cell/hash 数组 O(n)；tiled 用寄存器/共享内存；排序多趟 GM 往返。 | **均不保索引序**：grid/hash 按 cell 序，tiled 输出全 pair 或最近 K，sort 按 cell 序。 | 只有“tiled 距离 + 保序 compaction”可移植；全局 grid/hash/sort 不可。 |
| **6. “扫描序前 K”专门实现** | 无索引；或候选位图 / 逐点 AABB；或连续块局部前 K。 | 0 或 O(n) 位图。 | O(n) 或 O(candidates)，满 K 停。 | 连续读；输出 K；位图 n bits。 | **定义即兼容**。 | **最可移植**：线性扫描、两遍 compaction、连续块局部前 K（§3）。 |

---

## §2 六类实现逐个看

### 2.1 PyG `radius` / `radius_graph`：CUDA 是扫描序，CPU 是 kd-tree 序

**上游**：
- PyG 入口：[`torch_geometric/nn/pool/__init__.py`](https://github.com/pyg-team/pytorch_geometric/blob/master/torch_geometric/nn/pool/__init__.py)
- pyg-lib CUDA：[`pyg_lib/csrc/ops/cuda/radius_kernel.cu`](https://github.com/pyg-team/pyg-lib/blob/main/pyg_lib/csrc/ops/cuda/radius_kernel.cu)
- pyg-lib CPU：[`pyg_lib/csrc/ops/cpu/radius_kernel.cpp`](https://github.com/pyg-team/pyg-lib/blob/main/pyg_lib/csrc/ops/cpu/radius_kernel.cpp)
- torch_cluster CUDA：[`csrc/cuda/radius_cuda.cu`](https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cuda/radius_cuda.cu)

现代 PyG 的 `radius` **不再回退 torch_cluster**，而是要求 `pyg-lib>=0.6.0`；`radius_graph` 直接把 `x` 同时当 reference 和 query，并把 `ignore_same_index = not loop` 传下去（`__init__.py` L207–L333）。pyg-lib CUDA 的实际循环（L29–L51）是：

```cpp
for (int64_t n_x = ptr_x[example_idx]; n_x < ptr_x[example_idx + 1]; n_x++) {
  scalar_t dist = 0;
  for (int64_t d = 0; d < dim; d++) {
    scalar_t diff = x[n_x * dim + d] - y[n_y * dim + d];
    dist += diff * diff;
  }
  if (scalar_lt(dist, r) && !(ignore_same_index && n_y == n_x)) {
    row[n_y * max_num_neighbors + count] = n_y;
    col[n_y * max_num_neighbors + count] = n_x;
    count++;
  }
  if (count >= max_num_neighbors)
    break;
}
```

`【源码实证】` 这段的语义很硬：

- 一个线程负责一个 query `n_y`；`n_x` 从批起点**严格升序**。
- 命中就写 `(row=n_y, col=n_x)`，写满 `max_num_neighbors` **立即 break**。
- 没有 grid、没有 hash、没有 shared memory、没有排序。
- `row/col` 在 host 侧预分配为 `y.size(0) * max_num_neighbors` 并填 `-1`；所以空槽是 `-1`，不是 `(-1,-1)`。
- host 传的是 `(scalar_t)(r*r)`，kernel 用 `scalar_lt`，因此是**严格 `<`**；题面是 `<=`，需要改。
- torch_cluster CUDA 的循环（`csrc/cuda/radius_cuda.cu` L19–L41）与它逐行同构，也是升序 + 提前 break。

**但 CPU 路径完全是另一套语义**。pyg-lib CPU（L30–L31、L45–L58）是：

```cpp
nanoflann::SearchParams params;
params.sorted = false;
...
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
```

`【源码实证】` 这不是“按索引取前 K”，而是“**按 kd-tree 遍历顺序取前 K**”。nanoflann 的 `RadiusResultSet::addPoint` 只是按访问顺序 `emplace_back`（`nanoflann.hpp` L528–L535），`sorted=false` 时最后不排序（L3051–L3052 明确“只有 sorted==true 才按距离排”）。PyG 官方 docstring 也警告：CPU 上带 `max_num_neighbors` 的 `radius` **“biased towards certain quadrants”**。这解释了同一 API 在 CPU/GPU 上行为不同。

torch_cluster 的 Python docstring 写的是 “returned neighbors are picked randomly”（`torch_cluster/radius.py` L34–L37），但 CUDA kernel 是确定性的升序扫描；CPU 路径同样是 kd-tree unsorted 截断。`【源码实证】` **文档不能当语义证据，必须读 kernel**。

| 路径 | 结构 | 返回顺序 | `max_num_neighbors` 语义 |
|---|---|---|---|
| pyg-lib CUDA | 无 | 全局索引升序 | 前 K 个命中 |
| torch_cluster CUDA | 无 | 全局索引升序 | 前 K 个命中 |
| pyg-lib CPU | nanoflann kd-tree | 树遍历序 | 遍历序前 K 个命中（有偏） |
| torch_cluster CPU | nanoflann kd-tree | 树遍历序 | 遍历序前 K 个命中（有偏） |

- 对 `radius_graph`：边列表按 query 顺序生成；`source_to_target=True` 只交换 `row/col`，**不改变每个 query 内邻居的索引升序**；空槽随后用 `col >= 0` 的 mask 去掉。所以“输入顺序”在**每个 query 的邻居序列**这一层是保持的。`【源码实证】`

**对我们的意义**：PyG 的 CUDA kernel 是“扫描序前 K”的**最干净源码证据**，但它每查询扫全批；没有解决“多核只扫自己块”的问题。它的 CPU 路径则是“空间索引破坏顺序”的**最干净反例**。

---

### 2.2 PyTorch3D：`ball_query` 是扫描序前 K，`knn` 是最近 K

**上游**：
- [`pytorch3d/csrc/ball_query/ball_query.cu`](https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/csrc/ball_query/ball_query.cu)
- [`pytorch3d/ops/ball_query.py`](https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/ops/ball_query.py)
- [`pytorch3d/csrc/knn/knn.cu`](https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/csrc/knn/knn.cu)

`ball_query` 的 CUDA 主循环（L55–L78）是：

```cpp
for (int64_t j = 0, count = 0; j < lengths2[n] && count < K; ++j) {
  if (skip_points_outside_cube) { /* 逐维 |p1-p2| <= radius，否则 continue */ }
  scalar_t dist2 = 0.0;
  for (int d = 0; d < D; ++d) {
    scalar_t diff = p1[n][i][d] - p2[n][j][d];
    dist2 += diff * diff;
  }
  if (dist2 < radius2) {
    idxs[n][i][count] = j;
    dists[n][i][count] = dist2;
    ++count;
  }
}
```

`【源码实证】` 语义：

- 一个线程一个 query `i`；`j` 从 0 到 `lengths2[n]` 升序；写满 `K` 就停。
- 输出 `idxs` 在 host 侧用 `at::full({N, P1, K}, -1, long_dtype)` 预填 `-1`（L117）；空槽自然是 `-1`。
- `skip_points_outside_cube` 是**逐点 AABB 预筛**：先做 `|p1[d]-p2[d]| <= radius` 的逐维测试，再做精确 `dist2 < radius2`。它保持 `j` 升序，因此不破坏“前 K”语义。
- 谓词是严格 `< radius2`；题面 `<=` 需要改。

官方 docstring 把语义写得比很多论文还清楚（`ball_query.py` L73–L75）：

```text
The neighbors returned are not necssarily the *nearest* to the
point in p1, just the first K values in p2 which are within the
specified radius.
```

`【源码实证】` 这是“扫描序前 K ≠ 最近 K”的**官方明文定义**。

对比 `knn.cu`：它用 `MinK` 保存距离最小的 K 个，循环扫完所有 `p2`，最后按距离输出。`【源码实证】`

```cpp
MinK mink(dists + offset, idxs + offset, K);
for (int p2 = 0; p2 < length2; ++p2) {
  scalar_t dist = 0;
  for (int d = 0; d < D; ++d) {
    scalar_t diff = p1[d] - p2s[p2 * D + d];
    dist += diff * diff;
  }
  mink.add(dist, p2);
}
```

| 算子 | 结构 | 输出 | 顺序 |
|---|---|---|---|
| `ball_query` | 无 | 半径内前 K 个 | **`p2` 索引升序** |
| `knn` | 无 | 距离最近 K 个 | 距离升序 |

**对我们的意义**：如果只想要“扫描序前 K”，PyTorch3D `ball_query` 是最接近题面的参考；它的逐点 AABB 预筛可以直接移植，但**块级 AABB 在本项目已被实测为 0 跳过率**（AGENTS 记录），所以只能用逐点/逐 cell 的细粒度预筛。

---

### 2.3 PointNet++ `ball_query`：block per batch，threads 覆盖 query，前 `nsample` 个

**上游**：
- [`pointnet2_ops_lib/pointnet2_ops/_ext-src/src/ball_query_gpu.cu`](https://github.com/erikwijmans/Pointnet2_PyTorch/blob/master/pointnet2_ops_lib/pointnet2_ops/_ext-src/src/ball_query_gpu.cu)
- [`.../src/ball_query.cpp`](https://github.com/erikwijmans/Pointnet2_PyTorch/blob/master/pointnet2_ops_lib/pointnet2_ops/_ext-src/src/ball_query.cpp)

CUDA kernel（L23–L42）：

```cpp
for (int j = index; j < m; j += stride) {
  ...
  for (int k = 0, cnt = 0; k < n && cnt < nsample; ++k) {
    float d2 = ...;
    if (d2 < radius2) {
      if (cnt == 0) {
        for (int l = 0; l < nsample; ++l)
          idx[j * nsample + l] = k;
      }
      idx[j * nsample + cnt] = k;
      ++cnt;
    }
  }
}
```

`【源码实证】` 语义：

- `blockIdx.x` 是 batch；`threadIdx.x` 以 `stride` 覆盖 query `j`；每个 query 内部串行扫 `k=0..n-1`。
- 命中就写 `k`；写满 `nsample` 就停。
- 如果命中数少于 `nsample`，**第一次命中会把整个 `nsample` 槽都填成同一个 `k`**，然后再逐个覆盖；所以不足 K 时是“重复首命中”，不是 `-1`。
- 如果**一个都没命中**，`idx` 在 host 侧是 `torch::zeros`（`ball_query.cpp`），整行保持 0——这是一个**假索引**，不是空标记。
- 谓词严格 `< radius2`；没有 shared memory、没有 grid/hash。

**对我们的意义**：结构最简单，适合直接映射成“每个 AIV 核处理若干 query，标量/向量扫自己的 reference 块”；但 padding 语义必须重写为 `(-1,-1)`，且“重复首命中”不能照搬。

---

### 2.4 PCL：三种结构，三种 K 语义

#### 2.4.1 `OrganizedNeighbor`：投影窗口 + 存储序扫描 + 默认不排序

**上游**：
- [`search/include/pcl/search/impl/organized.hpp`](https://github.com/PointCloudLibrary/pcl/blob/master/search/include/pcl/search/impl/organized.hpp)
- [`search/include/pcl/search/organized.h`](https://github.com/PointCloudLibrary/pcl/blob/master/search/include/pcl/search/organized.h)

`radiusSearch` 主循环（L81–L105）：

```cpp
for (; xEnd != yEnd; idx += skip, xEnd += input_->width) {
  for (; idx < xEnd; ++idx) {
    if (!mask_[idx]) continue;
    squared_distance = ...;
    if (squared_distance <= squared_radius) {
      k_indices.push_back(idx);
      k_sqr_distances.push_back(squared_distance);
      if (k_indices.size() == max_nn) {
        if (sorted_results_) this->sortResults(...);
        return max_nn;
      }
    }
  }
}
```

`【源码实证】` 语义：

- 先用相机投影把球投影成图像上的 AABB（`getProjectedRadiusSearchBox`，L269–L321）；然后只扫这个窗口。
- `idx` 按图像行主序递增，等价于 organized cloud 的**存储序**。
- 谓词是 `<= squared_radius`（闭区间），与题面 `<=` 一致。
- 写满 `max_nn` 立即返回；默认构造 `sorted_results=false`（`organized.h` L90），所以**默认就是“存储序前 max_nn”，不排序**。
- 如果 `max_nn==0` 或 `>= input_->size()`，则返回窗口内全部命中，不截断。
- 限制：只适用于 organized + 针孔可投影的点云；文档明确说旋转 LiDAR 通常不行（`organized.h` L57–L59）。

**这是本次调研找到的、最接近“空间预筛 + 保序前 K”的成熟实现**：它用图像窗口减少候选，但扫描仍按存储序，写满即停，且默认不排序。它不是“多核各扫自己的块”，而是“每个 query 扫自己的窗口”。

#### 2.4.2 `KdTreeFLANN`：`max_nn` 是“最近 max_nn”，不是“前 max_nn”

**上游**：
- [`kdtree/include/pcl/kdtree/impl/kdtree_flann.hpp`](https://github.com/PointCloudLibrary/pcl/blob/master/kdtree/include/pcl/kdtree/impl/kdtree_flann.hpp)
- [`kdtree/include/pcl/kdtree/kdtree.h`](https://github.com/PointCloudLibrary/pcl/blob/master/kdtree/include/pcl/kdtree/kdtree.h)
- [`flann/src/cpp/flann/util/result_set.h`](https://github.com/flann-lib/flann/blob/master/src/cpp/flann/util/result_set.h)

PCL 把 `max_nn` 直接传给 FLANN 的 `SearchParams.max_neighbors`（L381–L399）：

```cpp
if (max_nn == 0 || max_nn > total_nr_points_)
  max_nn = total_nr_points_;
::flann::SearchParams params(param_radius_);
if (max_nn == total_nr_points_)
  params.max_neighbors = -1;
else
  params.max_neighbors = max_nn;
int neighbors_in_radius = radius_search(...);
```

FLANN 在 `max_neighbors > 0` 时用 `KNNRadiusResultSet`（`flann_nn_index.h` L536–L539）；它的 `addPoint` 是**保留最近 capacity 个、替换最远者**（`result_set.h` L578–L602）：

```cpp
void addPoint(DistanceType dist, size_t index) {
  if (dist >= worst_dist_) return;
  if (dist_index_.size() == capacity_) {
    std::pop_heap(dist_index_.begin(), dist_index_.end());
    dist_index_.pop_back();
  }
  dist_index_.push_back(DistIndex(dist, index));
  if (is_heap_) std::push_heap(...);
  if (dist_index_.size() == capacity_) {
    ...
    worst_dist_ = dist_index_[0].dist_;
  }
}
```

`【源码实证】` 所以 PCL `KdTreeFLANN::radiusSearch(..., max_nn=K)` 返回的是**半径内距离最近的 K 个**，不是索引序前 K；`copy(sorted=true)` 再按距离排序。PCL `KdTree` 基类默认 `sorted=true`（`kdtree.h` L75–L76），`KdTreeFLANN` 构造函数也默认 `sorted=true`（`kdtree_flann.h` L160），因此默认输出还是距离序。

这与题面“按扫描序取前 K、不按距离”**直接冲突**。

#### 2.4.3 `OctreePointCloudSearch`：DFS/Morton 序的前 max_nn

**上游**：[`octree/include/pcl/octree/impl/octree_search.hpp`](https://github.com/PointCloudLibrary/pcl/blob/master/octree/include/pcl/octree/impl/octree_search.hpp)

递归体（L419–L454）是：

```cpp
if (squared_dist < (radiusSquared + epsilon_)) {
  if (child_node->getNodeType() == BRANCH_NODE) {
    recurse(...);
    if (max_nn != 0 && k_indices.size() == max_nn) return;
  } else {
    for (const auto& index : leaf_points) {
      if (pointSquaredDist(candidate_point, point) > radiusSquared) continue;
      k_indices.push_back(index);
      if (max_nn != 0 && k_indices.size() == max_nn) return;
    }
  }
}
```

`【源码实证】` 语义：

- `for (child_idx = 0; child_idx < 8; child_idx++)` 按固定 child 顺序递归；child key 由 `x/y/z` 位交错而成（L398–L400），所以整体是**八叉树 DFS / Morton 序**。
- 叶子内按 leaf 的存储顺序扫描；写满 `max_nn` 即返回；**不排序**。
- 谓词用 `squared_dist > radiusSquared` 才跳过，等价于 `<=`。
- 结果是“遍历序前 max_nn”，**不是全局索引序**。

| PCL 方法 | 结构 | `max_nn` 语义 | 输出顺序 |
|---|---|---|---|
| `OrganizedNeighbor` | 投影图像窗口 | 存储序前 `max_nn` | 图像行主序（默认不排序） |
| `KdTreeFLANN` | kd-tree | **最近** `max_nn` | 距离序（默认 `sorted=true`） |
| `OctreePointCloudSearch` | 八叉树 | DFS 序前 `max_nn` | Morton/DFS 序（不排序） |

**对我们的意义**：PCL 内部三者语义都不统一，`max_nn` 这个词不能跨实现复用。只有 `OrganizedNeighbor` 的“窗口 + 保序 + 截断”结构与题面同构；kd-tree/octree 都是“空间序”，不是“索引序”。

---

### 2.5 GPU Radius Search 的四类通用做法

#### 2.5.1 Uniform Grid / Cell List：HOOMD-blue

**上游**：
- [`hoomd/CellListGPU.cu`](https://github.com/glotzerlab/hoomd-blue/blob/trunk/hoomd/CellListGPU.cu)
- [`hoomd/md/NeighborListGPUBinned.cu`](https://github.com/glotzerlab/hoomd-blue/blob/trunk/hoomd/md/NeighborListGPUBinned.cu)

建表核心（`CellListGPU.cu` L146–L158）：

```cpp
unsigned int size = atomicInc(&d_cell_size[bin], 0xffffffff);
if (size < Nmax) {
  unsigned int write_pos = cli(size, bin);
  if (d_xyzf != NULL) d_xyzf[write_pos] = ...;
  if (d_cell_idx != NULL) d_cell_idx[write_pos] = idx;
}
```

`【源码实证】` 结构：

- 每个粒子算 cell id `bin`；`atomicInc` 得到该 cell 的槽号；直接写进 cell-major 数组。
- `d_cell_size` 是每 cell 计数；容量 `Nmax` 满时走 overflow 标记。
- 可选 `gpu_sort_cell_list` 用 `thrust::sort_by_key` 把 `(cell, particle)` 排成连续 cell 段（L312–L345）。
- 查询侧 `NeighborListGPUBinned.cu`：一个 block 负责一个粒子，`threads_per_particle` 个线程协作；`cur_adj` 遍历 27 个相邻 cell，`neigh_cell = d_cell_adj[cadji(cur_adj, my_cell)]`，每个 cell 内按 `cur_offset` 取粒子，算 `drsq <= r_list*r_list`，用 `WarpScan::ExclusiveSum` 压缩后写到 `d_nlist[my_head + nneigh + k]`（L150–L271）。
- 输出顺序是 **cell 遍历序**；同一个 cell 内保持 cell list 的槽位顺序。不是全局索引序。

`【源码实证】` 这套是“GPU 邻域搜索”的工业级实现，但它的 K 语义是“最多 `Nmax` 个邻居”，不是“前 K 个扫描序命中”；而且需要全局 cell 数组 + 可选排序。

#### 2.5.2 Spatial Hashing / Morton：Teschner 2003 + CompactNSearch

**上游**：
- [Teschner et al., 2003 PDF](https://cg.informatik.uni-freiburg.de/publications/2003_VMV_collisionDetectionHashing.pdf)
- [`CompactNSearch/src/CompactNSearch.cpp`](https://github.com/InteractiveComputerGraphics/CompactNSearch/blob/master/src/CompactNSearch.cpp)

Teschner 的哈希（论文 §3）：

```text
hash(x,y,z) = (x*p1 xor y*p2 xor z*p3) mod n
p1 = 73856093, p2 = 19349663, p3 = 83492791
```

`【论文实证】` 论文明确：表大小取质数；插入 O(1)；查询复杂度 O(n·p·q)（p = 每个 query 覆盖的 cell 数，q = 每 cell 点数）；用时间戳避免每帧清表。它解决的是“空间哈希怎么建”，不涉及 K 顺序。

CompactNSearch 是 CPU/OpenMP 实现：先用 Morton 码对点重排以提升局部性（`z_sort()`，L58–L73），再用 `unordered_map<HashKey, entry>` 存 cell → 点列表，查询时遍历 27 个邻格（L472–L493）：

```cpp
inline uint_fast64_t z_value(HashKey const& key) {
  return morton3D_64_encode(key.k[0] - ..., key.k[1] - ..., key.k[2] - ...);
}
...
for (int dj = -1; dj <= 1; dj++)
for (int dk = -1; dk <= 1; dk++)
for (int dl = -1; dl <= 1; dl++) {
  if (9*(dj+1)+3*(dk+1)+(dl+1) == 13) continue;
  auto it = m_map.find({key.k[0]+dj, key.k[1]+dk, key.k[2]+dl});
  ...
}
```

`【源码实证】` 它的输出顺序是 hash entry / cell 插入序，不是索引序；`z_sort` 只重排点数组，不改变语义顺序。它也没有 K 截断。

#### 2.5.3 Tiled Brute Force：cuVS / RAFT

**上游**：
- [`cpp/src/neighbors/detail/epsilon_neighborhood.cuh`](https://github.com/rapidsai/cuvs/blob/main/cpp/src/neighbors/detail/epsilon_neighborhood.cuh)
- [`cpp/src/neighbors/detail/knn_brute_force.cuh`](https://github.com/rapidsai/cuvs/blob/main/cpp/src/neighbors/detail/knn_brute_force.cuh)
- [`cpp/include/raft/matrix/select_k.cuh`](https://github.com/rapidsai/raft/blob/main/cpp/include/raft/matrix/select_k.cuh)

cuVS `epsilon_neighborhood` 的 tile 循环（L81–L110）：

```cpp
for (int kidx = P::Kblk; kidx < this->k; kidx += P::Kblk) {
  this->ldgXY(..., kidx);
  accumulate();
  this->stsXY();
  __syncthreads();
  ...
}
accumulate();
...
auto is_neigh = acc[i][j] <= eps;
if (xid < this->m && yid < this->n) {
  adj[xid * this->n + yid] = is_neigh;
  sums[i] += is_neigh;
}
```

`【源码实证】` 它用寄存器累加 tile 距离，最后写**完整 m×n 布尔邻接矩阵**（DBSCAN 时 m=n，即 n×n）+ 每行 degree。它是 cuML DBSCAN 的底层 primitive，不是 radius 查询 API；内存 O(mn)，不可能搬到 192 KB。

cuVS `tiled_brute_force_knn` 则是按 tile 算 `pairwise_distance`，每个 tile 调 `select_k` 取局部 top-k，再合并；`select_k` 的语义是“每行选 k 个最小/最大”（RAFT `select_k.cuh` L22–L32）。`【源码实证】` 这是**最近 K**，不是半径，也不是扫描序前 K。

```cpp
for (size_t i = 0; i < m; i += tile_rows) {
  for (size_t j = 0; j < n; j += tile_cols) {
    pairwise_distance(..., temp_distances.data(), ...);
    select_k(..., temp_distances, ..., distances + i*k, indices + i*k,
             select_min, true);
  }
}
```

**对我们的意义**：tiled 是“把距离计算做成 GEMM-like 复用”的标准手法，但它的输出是 all-pairs 或 nearest-K；若要做“扫描序前 K”，tile 结果必须按全局索引保序合并，这会引入额外排序/归并。

#### 2.5.4 Pack-and-Query / 两遍 count→scan→scatter：G-DBSCAN + CUB

**上游**：
- [G-DBSCAN 第三方 CUDA 实现](https://github.com/MaxFrax/G-DBSCAN/blob/master/gdbscan_paper.cu)（不是论文官方代码）
- [G-DBSCAN 论文 DOI](https://doi.org/10.1016/j.procs.2013.05.200)
- [`cub/cub/device/device_select.cuh`](https://github.com/NVIDIA/cccl/blob/main/cub/cub/device/device_select.cuh)

G-DBSCAN 的实现把“找邻居”拆成两遍（kernel L33–L52、L74–L95；前缀和在 host 侧 L239）：

```cpp
for (int item = 0; item < n; item++) {
  ...
  if (sum <= squaredThreshold) degree += 1;
}
degrees[tid] = degree;
thrust::exclusive_scan(thrust::device, degrees, degrees+n, adjIndex);
...
if (foundNeighbours >= degree) return;
...
if (sum <= squaredThreshold) {
  adjList[adjIndex + foundNeighbours] = item;
  foundNeighbours++;
}
```

`【源码实证】` 这是标准的 **count → exclusive_scan → scatter**：

- 第一遍按 `item=0..n-1` 升序数命中数；`degrees[tid]` 是每行计数。
- `thrust::exclusive_scan` 把计数变成每行在 `adjList` 中的起始偏移。
- 第二遍再按 `item` 升序扫，命中就写到 `adjIndex + foundNeighbours`，因此每行邻接表**天然是索引升序**；找到 `degree` 个就提前返回。
- 谓词是 `<= squaredThreshold`，与题面 `<=` 一致。
- 代价：距离算两遍（除非缓存），O(n²)，没有空间索引。

CUB 的 `DeviceSelect::If` 把这个模式产品化：用 flags 做稳定压缩，输出保持输入相对顺序（`device_select.cuh` L92–L93）：

```text
* Copies of the selected items are compacted into `d_out` and maintain
* their original relative ordering.
```

`【源码实证】` 因此，“按 `j` 升序生成命中 flags → 前缀和 → 稳定 scatter/compact → 取前 K”是**能精确保持扫描序**的通用写法；它不依赖树/哈希，也不产生随机写。问题是它至少扫两遍，且 prefix-sum 有额外开销。

**Sort-then-range 的缺口**：本次没有找到可读的、GPU 专用的 “按 (cell, index) 排序后直接做 radius range” 实现——HOOMD 的 `thrust::sort_by_key` 只把 cell list 排成连续段，之后的 range 仍是 27 格邻域循环；FAISS 当前 GPU `FlatIndex` 也没有 `rangeSearch` 入口。`【源码实证】` 所以本节的“pack-and-query”以 G-DBSCAN 的两遍模式为准，不把“排序后二分”当作已验证方案。

---

### 2.6 “扫描序前 K”不是“最近 K”：把语义摆在一起

**上游定义**：[`pytorch3d/ops/ball_query.py`](https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/ops/ball_query.py) L73–L75：

```text
The neighbors returned are not necssarily the *nearest* to the
point in p1, just the first K values in p2 which are within the
specified radius.
```

`【源码实证】` 这句官方 docstring 就是本节判据：**“前 K 个在半径内的 p2”**，不是“最近的 K 个”。

| 实现 | 结构 | 返回 | 顺序 | 是否“扫描序前 K” |
|---|---|---|---|---|
| PyG/pyg-lib CUDA | 无 | 前 `max_num_neighbors` 个命中 | 全局索引升序 | ✅ |
| torch_cluster CUDA | 无 | 前 `max_num_neighbors` 个命中 | 全局索引升序 | ✅ |
| PyTorch3D `ball_query` | 无 | 前 K 个命中 | `p2` 索引升序 | ✅ |
| PointNet++ `ball_query` | 无 | 前 `nsample` 个命中 | `xyz` 索引升序 | ✅（padding 不同） |
| PCL `OrganizedNeighbor` | 投影窗口 | 前 `max_nn` 个命中 | 图像存储序 | ✅（仅 organized cloud） |
| PCL `KdTreeFLANN` | kd-tree | **最近** `max_nn` | 距离序 | ❌ |
| PCL `OctreePointCloudSearch` | 八叉树 | DFS 前 `max_nn` | Morton/DFS 序 | ❌ |
| PyG CPU / torch_cluster CPU | nanoflann kd-tree | 遍历序前 K | 树遍历序 | ❌（有偏） |
| PyTorch3D `knn` | 无 | 最近 K | 距离序 | ❌ |
| cuVS `select_k` / RAFT | tile | 最近 K | 距离序 | ❌ |
| cuVS `epsilon_neighborhood` | tile | 全部对 | 矩阵序 | ❌（不是 K） |
| HOOMD `CellListGPU` | 固定网格 | 最多 `Nmax` | cell 序 | ❌ |
| CompactNSearch | Morton + hash | 全部邻格 | cell/hash 序 | ❌ |

**谓词差异（容易踩）**：`【源码实证】` PyG/pyg-lib CUDA（`scalar_lt`）、torch_cluster CUDA（`dist < r`）、PyTorch3D `ball_query`（`dist2 < radius2`）、PointNet++（`d2 < radius2`）都是**严格 `<`**；PCL `OrganizedNeighbor`（`<= squared_radius`）、PCL `OctreePointCloudSearch`（`> radiusSquared` 才跳过）、G-DBSCAN（`<= squaredThreshold`）、cuVS `epsilon_neighborhood`（`<= eps`）是**闭区间 `<=`**；PCL `KdTreeFLANN`/FLANN 又是严格 `<`。题面是 `d2 <= r*r`，所以从 PyG/PyTorch3D/PointNet++ 抄循环时，**谓词必须改**，否则边界点会少一个。

**对 lead 关键问题的直接回答**：

> “有没有成熟实现做到‘扫描序前 K’，同时每核只扫自己的块、不建全局表？”

**本次调研没有找到。** 调研到的成熟实现分三类：

1. **每 query 扫全 reference**（PyG CUDA、torch_cluster CUDA、PyTorch3D、PointNet++）——顺序对，但没有多核分块。
2. **每 query 扫一个空间窗口/树**（PCL Organized、KdTree、Octree、HOOMD、CompactNSearch）——有空间预筛，但输出是空间序或最近 K，不是全局索引序。
3. **全 pair + 后处理**（cuVS epsilon、G-DBSCAN）——能保序（G-DBSCAN），但 O(n²) 或 O(n²) 内存。

**但“每核只扫自己的连续块”是可以精确做到的**，而且是简单的分段归并性质：

设 reference 按全局索引切成连续块 `B_0, B_1, ..., B_{P-1}`；`H_c` 是块 `c` 内按索引升序的命中表。全局命中表就是

```text
H = H_0 ++ H_1 ++ ... ++ H_{P-1}
```

全局前 K 等于

```text
first_K(H) = first_K( first_K(H_0) ++ ... ++ first_K(H_{P-1}) )
```

因为 `H_c` 中第 K 个之后的命中，在它之前已经有 K 个同块命中，这 K 个在全局 `H` 中都排在它前面，所以它不可能进入全局前 K。`【推导】`

这个性质意味着：**每核只需要保留自己的局部前 K，不需要全局表，也不需要跨核 k-way merge 全部命中**；最后按核号拼接、截断到 K 即可。它是 §3.1 的全部理论基础。

---

## §3 三件可以直接搬到我们硬件上的事

> 以下“预期增益”都是 `[UNVERIFIED]`，依据是源码结构 + 项目现有读数（c1 22.340 / c2 15.937 / c7 22.053 / c8 14.697 µs，tbest 7.087 / 5.350 / 7.107 / 5.177 µs）；没有实测。

### 3.1 连续索引分块 + 每核局部前 K + 按核序拼接

**一句话**：把 `x` 的 `[0,n)`（多批时是每个 `[ptr_x[b], ptr_x[b+1])`）按核划成连续块，每核只扫自己的块、按 `d2 <= r*r` 且按 `ignore_same_index` 跳过 `j==i` 后只保留局部前 K 个命中，最后按核号拼接、截断到 K；不足 K 的槽填 `(-1,-1)`。

**为什么精确**：§2.6 的分段归并性质；局部前 K 之外的命中不可能进入全局前 K。无需全局表、无需排序、无需跨核比较距离。多批时先用 `ptr_y` 把 query 映射到批 `b`，再只在 `[ptr_x[b], ptr_x[b+1])` 内分块/拼接，不同批的结果不能混。

**为什么适合我们的硬件**：

- 每核只读自己的连续块，读是顺序的；没有跨核随机写。
- 每核的局部结果只有 `K` 个 `(row, col)`；每 query 的跨核拼接是 `P*K` 个条目，不是 `n`。
- 不建全局 2048 项表；如果现行实现是“每核建 2×2048 项表”（AGENTS 记录每核 4096 次 `SetValue`），这一项直接消失。
- 对 `m=20`、`P=40` 的小形状，query-partition 只用 20 个核；x-partition 用满 40 个核，这是最直接的并行度收益。

**预期增益**（`[UNVERIFIED]`）：

- `c2/c8`（`m=20`）：并行度 20→40，叠加每核表构建减少，**预计 2–4×**；若拼接/同步开销压得住，可能接近 leader 的 5 µs 量级。
- `c1/c7`（`m` 较大，>20）：40 核本来就都能用上，收益主要来自“不再每核建全量表 + 每核只扫 n/40”；**预计 1.2–1.6×**，单靠这一项不足以追平 leader。
- `c3–c6`（`m` 大、`n` 大）：拼接量 `P*K*m` 会到 MB 级（例如 `m=800, K=64, P=40` ≈ 16 MB 中间结果），**不要用这条路径**，保留现有 query-partition。

**风险**：

- 跨核拼接 + 同步的固定开销可能吃掉收益；按 `K=32` 估算，`m=20` 的全批中转约 200 KB，`m=75` 约 768 KB，量不大但同步次数/延迟未知。
- 块大小不均、batch 内点数少于 P 时会有空块；需要 per-core count 和边界处理。
- 如果现行实现其实已经是 x-partition，收益只剩“去表”，不要按 2–4× 预期。
- 反证条件：原型在 c2/c8 上“拼接+同步”> 5 µs，或总时间没有降到 15 µs 以下 ⇒ 放弃这条路径。

### 3.2 每 cell 按索引升序建表 + 27 路归并

**一句话**：每核扫自己的块时按 `j` 升序把 `j` append 到所在 cell 的列表，查询时对 27 个邻 cell 的**有序列表**做 27 路归并，按全局索引升序逐个算 `d2`，满 K 即停。

**为什么精确**：因为建表扫描是 `j` 升序，每个 cell 列表天然按全局索引升序；27 路归并按索取出最小值，等价于“在候选并集上按全局索引升序扫描”。候选并集覆盖所有可能命中，所以取前 K 与全数组扫描一致。`【推导】`

**为什么适合**：

- 比“扫全 n”少算距离：候选数 ≈ `27 × 每 cell 平均点数`；r 稀疏时可能只有几十个候选。
- 不需要全局表；每核的 cell 列表总大小是 `n/P` 个索引，`n=8192, P=40` 时约 205 个索引/核，远小于 192 KB。
- 输出直接是索引序，不需要最后排序。

**预期增益**（`[UNVERIFIED]`）：查询距离计算量可降 1–2 个数量级（候选 30–100 vs n=8192），但 27 路归并是标量开销；**整体预计 1.5–2×**，只有在 r 稀疏、候选率低时成立。

**风险**：

- 27 路归并的标量比较/分支可能比向量化全扫描更慢；需要先做候选率与归并成本的微基准。
- cell 列表需要 per-cell offset/count，构建仍是 O(n/P)；如果 r 很密，候选数接近 n，归并反而添开销。
- cell 大小、边界 cell、重复 cell 需要处理；多批时每个 batch 单独建表。
- 反证条件：候选率 > 30%，或归并开销 > 省下的距离计算 ⇒ 回到纯线性扫描。

### 3.3 两遍 count→CumSum→稳定 scatter

**一句话**：第一遍按 `j` 升序算命中布尔并计数（计数可截断到 K），前缀和得到每个 query 的写偏移，第二遍再按 `j` 升序把命中索引写到偏移处，写满 K 即停。

**为什么精确**：第二遍仍按 `j` 升序写，偏移由前缀和给出，所以输出顺序就是扫描序；CUB `DeviceSelect::If` 的文档也明确稳定压缩保持相对顺序。`【源码实证】`（G-DBSCAN 代码 + CUB 文档）

**预期增益**（`[UNVERIFIED]`）：去掉“命中即写”的随机写和分支，写端变成顺序 append；对 K 大/命中密的格子**预计 10–30%**，不是数量级收益。

**风险**：

- 距离要算两遍（除非第一遍缓存 `d2`，但缓存又占 UB）；prefix-sum 本身有开销。
- Ascend 的 CumSum/前缀和 API 尚未在真机验证；跨核前缀和更复杂。
- 如果第一遍不截断 K，会数出大量无用命中；建议第一遍 `count = min(count, K)`，第二遍找到 K 即停。
- 反证条件：两遍总时间 > 单遍 + 随机写，或 CumSum 开销 > 5% ⇒ 放弃。

---

## §4 三件明确不可移植的事

### 4.1 全局 kd-tree / 八叉树 / BVH / FLANN

**代表**：PCL `KdTreeFLANN`、PCL `OctreePointCloudSearch`、nanoflann、FLANN、量化 BVH（arXiv:1901.08088）。

**为什么不可移植**：

- 树节点是指针/索引结构，遍历是随机 GM 读；192 KB UB 装不下 `n=65536` 的树（仅节点就 MB 级）。
- 构建 O(n log n)，每个 batch 重建；对小 batch 尤其不划算。
- 返回顺序是树遍历序（kd-tree 的 unsorted 序、octree 的 Morton/DFS 序），**不是全局索引序**；要恢复索引序还得排序或归并，等于把省下的扫描又付回去。
- PCL `KdTreeFLANN` 的 `max_nn` 甚至是“最近 max_nn”，与题面语义直接冲突。

**结论**：不要试图在 UB 里放树；也不要把“树查询 + 最后按索引排序”当作捷径，排序成本会吃掉收益。

### 4.2 全局空间哈希 / cell list + 原子直方图 + 全局排序

**代表**：HOOMD `CellListGPU`、Teschner 哈希、CompactNSearch。

**为什么不可移植**：

- 需要全局 cell 计数/容量/邻接表，`n=65536` 时是数百 KB 到 MB 级；UB 放不下。
- `atomicInc` 在 GPU 上是高争用点；Ascend AIV 没有对应的全局原子直方图原语，靠标量模拟会更慢。
- 可选 `thrust::sort_by_key` / CUB radix sort 是 O(n log n)、多趟 GM 往返；每 batch 排序一次，成本高于小 n 的线性扫描。
- 输出是 cell 序，不是索引序；要保序还得再排一次。

**结论**：全局网格/哈希只适合“大 n、r 小、允许空间序”的场景；我们的题面要求索引序，不适合。

### 4.3 完整 m×n 邻接矩阵（DBSCAN 的 n×n）/ 全 pair 距离矩阵

**代表**：cuVS `epsilon_neighborhood`。

**为什么不可移植**：

- 它直接写 `adj[xid*n + yid]`；DBSCAN 的 `m=n=65536` 时布尔矩阵就是 **4 GB**（float 距离矩阵 16 GB）；远超 192 KB，也远超合理 GM 预算。
- O(n²) 写 + O(n²) 距离，和“每 query 只取 K 个”完全不是一个量级。
- 即使只算 `m×n` 距离矩阵，`m=800, n=65536` 也是 52M 个 float ≈ 208 MB；GM 带宽会被打满。

**结论**：这是 DBSCAN 的“全邻接”primitive，不是 radius K 查询；不要参考它的内存布局。

**附：三种 CUDA 习惯也不可照搬**（不属于上面三件“结构”，但实现时同样要避开）

- **warp shuffle / ballot / `WarpScan`**：HOOMD 的邻居压缩用 `WarpScan::ExclusiveSum`（`NeighborListGPUBinned.cu` L255–L263）；BVH 的网格遍历用 `n` 个线程协作一个搜索体积 + shuffle。Ascend AIV 没有 CUDA warp vote/shuffle 的直接等价物，跨 lane 交换要走 UB/向量归约，成本模型不同。
- **dynamic parallelism**：CUDA 可在 device 上再 launch；Ascend 核内没有等价机制，必须 host 侧固定 grid/block。
- **shared-memory broadcast**：CUDA block 内把 query 点广播到 shared memory 是零成本；Ascend 的 UB 是 per-core scratchpad，跨核广播要走 GM/DMA，不能照搬“一个 block 一个 query”的共享内存模式。
- **`atomicInc` 直方图**：见 §4.2。

以上是 Ascend AIV/UB 模型下的可移植性判断；具体 API 与编译器行为未在本次调研中验证。`【推测】`

---

## §5 参考链接总表

| # | 材料 | 类型 | 上游 URL | 本次用途 / 证据 |
|---|---|---|---|---|
| 1 | PyG `radius`/`radius_graph` 入口 | 源码 | https://github.com/pyg-team/pytorch_geometric/blob/master/torch_geometric/nn/pool/__init__.py | `radius_graph` 调用、`ignore_same_index`、pyg-lib 依赖【源码实证】 |
| 2 | pyg-lib CUDA radius | 源码 | https://github.com/pyg-team/pyg-lib/blob/main/pyg_lib/csrc/ops/cuda/radius_kernel.cu | 逐查询升序扫描 + 提前 break【源码实证】 |
| 3 | pyg-lib CPU radius | 源码 | https://github.com/pyg-team/pyg-lib/blob/main/pyg_lib/csrc/ops/cpu/radius_kernel.cpp | nanoflann kd-tree + `sorted=false` + 截断【源码实证】 |
| 4 | torch_cluster CUDA radius | 源码 | https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cuda/radius_cuda.cu | 同构的升序扫描【源码实证】 |
| 5 | torch_cluster Python wrapper | 源码 | https://github.com/rusty1s/pytorch_cluster/blob/master/torch_cluster/radius.py | “picked randomly” 文档与 CUDA 实现矛盾【源码实证】 |
| 6 | nanoflann | 源码 | https://github.com/jlblancoc/nanoflann/blob/master/include/nanoflann.hpp | `RadiusResultSet::addPoint` 追加序、`sorted` 语义【源码实证】 |
| 7 | PyTorch3D `ball_query` CUDA | 源码 | https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/csrc/ball_query/ball_query.cu | 升序扫 `p2`、前 K、`-1` 填充、逐点 AABB【源码实证】 |
| 8 | PyTorch3D `ball_query` Python | 源码/文档 | https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/ops/ball_query.py | “first K values in p2” 明文【源码实证】 |
| 9 | PyTorch3D `knn` CUDA | 源码 | https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/csrc/knn/knn.cu | `MinK` 最近 K 对照【源码实证】 |
| 10 | PointNet++ `ball_query` CUDA | 源码 | https://github.com/erikwijmans/Pointnet2_PyTorch/blob/master/pointnet2_ops_lib/pointnet2_ops/_ext-src/src/ball_query_gpu.cu | block per batch、threads 覆盖 query、前 `nsample`【源码实证】 |
| 11 | PointNet++ `ball_query` host | 源码 | https://github.com/erikwijmans/Pointnet2_PyTorch/blob/master/pointnet2_ops_lib/pointnet2_ops/_ext-src/src/ball_query.cpp | 输出 `torch::zeros`、无命中保持 0【源码实证】 |
| 12 | PCL `OrganizedNeighbor` 实现 | 源码 | https://github.com/PointCloudLibrary/pcl/blob/master/search/include/pcl/search/impl/organized.hpp | 投影窗口、存储序、`<=`、写满即停【源码实证】 |
| 13 | PCL `OrganizedNeighbor` 头 | 源码 | https://github.com/PointCloudLibrary/pcl/blob/master/search/include/pcl/search/organized.h | 默认 `sorted_results=false`、organized 限制【源码实证】 |
| 14 | PCL `KdTreeFLANN` 实现 | 源码 | https://github.com/PointCloudLibrary/pcl/blob/master/kdtree/include/pcl/kdtree/impl/kdtree_flann.hpp | `max_nn` 传给 FLANN【源码实证】 |
| 15 | PCL `KdTree` 基类 | 源码 | https://github.com/PointCloudLibrary/pcl/blob/master/kdtree/include/pcl/kdtree/kdtree.h | 默认 `sorted=true`【源码实证】 |
| 16 | FLANN result sets | 源码 | https://github.com/flann-lib/flann/blob/master/src/cpp/flann/util/result_set.h | `KNNRadiusResultSet` 保留最近 capacity【源码实证】 |
| 16b | FLANN NN index dispatch | 源码 | https://github.com/flann-lib/flann/blob/master/src/cpp/flann/algorithms/nn_index.h | `max_neighbors > 0` 时选 `KNNRadiusResultSet`【源码实证】 |
| 17 | PCL `OctreePointCloudSearch` | 源码 | https://github.com/PointCloudLibrary/pcl/blob/master/octree/include/pcl/octree/impl/octree_search.hpp | child 0..7 DFS、前 max_nn、不排序【源码实证】 |
| 18 | HOOMD `CellListGPU` | 源码 | https://github.com/glotzerlab/hoomd-blue/blob/trunk/hoomd/CellListGPU.cu | `atomicInc` 直方图 + 可选 `thrust::sort_by_key`【源码实证】 |
| 19 | HOOMD `NeighborListGPUBinned` | 源码 | https://github.com/glotzerlab/hoomd-blue/blob/trunk/hoomd/md/NeighborListGPUBinned.cu | 27 cell 遍历、`WarpScan` 压缩、cell 序输出【源码实证】 |
| 20 | CompactNSearch | 源码 | https://github.com/InteractiveComputerGraphics/CompactNSearch/blob/master/src/CompactNSearch.cpp | Morton Z-order 重排 + 27 格 hash 查询【源码实证】 |
| 21 | Teschner et al. 2003 | 论文 | https://cg.informatik.uni-freiburg.de/publications/2003_VMV_collisionDetectionHashing.pdf | 空间哈希公式、质数表、O(1) 插入、O(n·p·q)【论文实证】 |
| 22 | cuVS `epsilon_neighborhood` | 源码 | https://github.com/rapidsai/cuvs/blob/main/cpp/src/neighbors/detail/epsilon_neighborhood.cuh | tiled 距离 + 全 m×n 邻接【源码实证】 |
| 23 | cuVS `tiled_brute_force_knn` | 源码 | https://github.com/rapidsai/cuvs/blob/main/cpp/src/neighbors/detail/knn_brute_force.cuh | tile + `select_k` 最近 K【源码实证】 |
| 24 | RAFT `select_k` | 源码/文档 | https://github.com/rapidsai/raft/blob/main/cpp/include/raft/matrix/select_k.cuh | “k smallest/largest per row”【源码实证】 |
| 25 | CUB `DeviceSelect` | 源码/文档 | https://github.com/NVIDIA/cccl/blob/main/cub/cub/device/device_select.cuh | 稳定压缩、保持相对顺序【源码实证】 |
| 26 | G-DBSCAN 第三方 CUDA 实现 | 源码 | https://github.com/MaxFrax/G-DBSCAN/blob/master/gdbscan_paper.cu | count → `exclusive_scan` → scatter 两遍模式【源码实证】 |
| 27 | G-DBSCAN 论文 | 论文 | https://doi.org/10.1016/j.procs.2013.05.200 | 仅用于确认出处；代码非官方实现【二手转述】 |
| 28 | 量化 BVH / uniform grid 对比 | 论文 | https://arxiv.org/abs/1901.08088 | 网格 O(N·m)、cell 体积浪费、warp shuffle 遍历【论文实证】 |

**补充核查**：

- FAISS 当前 `faiss/gpu/impl/FlatIndex.cu` 没有 `rangeSearch` 入口；本次没有把 FAISS 当作 GPU radius 证据。
- 本次调研未找到成熟实现把“reference 按连续块分给多核、每核只留局部前 K、再按核序拼接”作为显式设计；§3.1 是由扫描序定义推出的方案，不是对现有代码的转述。`【推导】`
- 本次调研未找到开源实现把“每 cell 列表按索引升序建表 + 27 路归并”作为 radius K 查询的显式算法；§3.2 是由“升序建表 ⇒ 列表有序”推出的方案。`【推导】`

---

## 附：一句话给实现者

如果只先做一件事：**先试 §3.1 的连续块 + 局部前 K + 按核序拼接**。它不依赖任何新 API，语义可手算证明，失败了也能明确归因到“拼接/同步开销”或“并行度收益不足”；相比之下，先改 §3.2 的 27 路归并更容易被标量开销淹没。
