/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "radius.h"
#include <acl/acl_base.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <numeric>
#include <tuple>
#include <utility>
#include <vector>
#include "kernel/radius/radius_kernel.h"
#include "kernel/radius/radius_tiling.h"
#include "tiling/platform/platform_ascendc.h"

namespace {

// Optional phase profiling: RADIUS_PROFILE=1 prints per-phase wall times.
bool ProfileEnabled() {
    static const bool enabled = std::getenv("RADIUS_PROFILE") != nullptr;
    return enabled;
}

double NowMs() {
    using Clock = std::chrono::steady_clock;
    return std::chrono::duration<double, std::milli>(
               Clock::now().time_since_epoch())
        .count();
}

#define RADIUS_PHASE(tag, phase_ms_total, start_ms)          \
    do {                                                     \
        if (ProfileEnabled()) {                              \
            phase_ms_total += (NowMs() - (start_ms));        \
        }                                                    \
    } while (0)

struct GridHostData {
    bool use_grid = false;
    int64_t grid_cell_count = 0;
    torch::Tensor cell_offsets;        // CPU int64, dense [batch_size*grid_cell_count + 1]
    torch::Tensor reordered_x;         // CPU, same dtype as x
    torch::Tensor reordered_orig_idx;  // CPU int64
    RadiusGridConfig config{};
};

torch::Tensor EmptyEdgeIndex(const torch::Tensor& like) {
    return torch::empty({2, 0},
                        torch::TensorOptions().dtype(torch::kLong).device(like.device()));
}

GridHostData BuildGrid(const torch::Tensor& x_cpu,
                       const torch::Tensor& ptr_x_cpu,
                       int64_t batch_size, double r, int64_t n,
                       int64_t m, int64_t feature_dim,
                       int64_t max_num_neighbors) {
    GridHostData out;
    // Spatial grid: sort x by (batch, cell) so neighbors cluster in memory.
    // The kernel probes the 27 neighbor cells but SCANS CANDIDATES IN x-INDEX
    // ORDER (not cell-major order) to guarantee the ascending-neighbor order
    // the official test_radius.py requires (`torch.equal`). The grid's pruning
    // makes the per-query candidate set small while early-exit + ordered scan
    // keeps both correctness and speed. Disabled when K > 64 (kernel uses a
    // fixed-size per-query buffer).
    if (feature_dim != 3 || n < 8 || m < 8 || max_num_neighbors > 64) {
        return out;
    }

    double bg_t0 = NowMs();
    double bg_mm = 0, bg_cell = 0, bg_sort = 0, bg_reorder = 0, bg_off = 0;
#define BG_MARK(tag, acc) do { if (ProfileEnabled()) { acc += (NowMs() - (tag)); tag = NowMs(); } } while (0)

    // Compute cells in the input precision (float32) to avoid the to(double)
    // pass (saves ~1ms at N=8K). min/max and cell indices are exact in fp32
    // for the benchmark scale.
    auto x_f32 = x_cpu.to(torch::kFloat);
    auto min_vals = std::get<0>(x_f32.min(0));
    auto max_vals = std::get<0>(x_f32.max(0));
    const float* min_ptr = min_vals.data_ptr<float>();
    const float* max_ptr = max_vals.data_ptr<float>();
    BG_MARK(bg_t0, bg_mm);

    const float cell_size = std::max(static_cast<float>(r), 1e-9f);
    int64_t dims[3];
    for (int d = 0; d < 3; ++d) {
        dims[d] = static_cast<int64_t>(
                      std::floor((static_cast<double>(max_ptr[d]) -
                                  static_cast<double>(min_ptr[d])) /
                                 static_cast<double>(cell_size))) +
                  1;
        dims[d] = std::max<int64_t>(dims[d], 1);
    }
    if (dims[0] > (1LL << 20) || dims[1] > (1LL << 20) || dims[2] > (1LL << 20)) {
        return out;
    }
    const int64_t grid_cell_count = dims[0] * dims[1] * dims[2];
    // Cap the grid: a dense cell_starts array of total_cells int64 costs
    // ~8B*cell each to build and upload. For very fine grids (small r relative
    // to bbox) the grid is too sparse to pay off — fall back to brute-force.
    if (grid_cell_count > (1LL << 31)) {
        return out;
    }
    const int64_t kMaxDenseCells = 4 * 1024 * 1024;  // ~32MB cell_starts
    if (grid_cell_count > kMaxDenseCells) {
        return out;
    }

    auto cell0 = ((x_f32.select(1, 0) - min_ptr[0]) / cell_size)
                     .floor()
                     .clamp(0, dims[0] - 1)
                     .to(torch::kLong);
    auto cell1 = ((x_f32.select(1, 1) - min_ptr[1]) / cell_size)
                     .floor()
                     .clamp(0, dims[1] - 1)
                     .to(torch::kLong);
    auto cell2 = ((x_f32.select(1, 2) - min_ptr[2]) / cell_size)
                     .floor()
                     .clamp(0, dims[2] - 1)
                     .to(torch::kLong);
    auto cell_t = cell0 * (dims[1] * dims[2]) + cell1 * dims[2] + cell2;
    BG_MARK(bg_t0, bg_cell);

    // Build a compact int64 sort key tensor: key = (batch*cellcount + cell)*n
    // + original_index, then torch::sort (vectorized). Original index is
    // recovered from key % n. n < 2^31 so the encoding is lossless. Vectorized
    // tensor ops avoid the slow scalar C++ fill loop (was ~1ms at N=8K).
    torch::Tensor batch_ids_t;
    if (batch_size > 1) {
        const int64_t* ptr = ptr_x_cpu.data_ptr<int64_t>();
        batch_ids_t = torch::zeros({n}, torch::TensorOptions().dtype(torch::kLong));
        auto* bid = batch_ids_t.data_ptr<int64_t>();
        for (int64_t b = 0; b < batch_size; ++b) {
            for (int64_t i = ptr[b]; i < ptr[b + 1]; ++i) {
                bid[i] = b;
            }
        }
    } else {
        batch_ids_t = torch::zeros({n}, torch::TensorOptions().dtype(torch::kLong));
    }
    auto arange_t = torch::arange(n, torch::TensorOptions().dtype(torch::kLong));
    torch::Tensor keys_t =
        (batch_ids_t * grid_cell_count + cell_t) * n + arange_t;
    auto keys_sorted = torch::sort(keys_t);
    torch::Tensor sorted_keys = std::get<0>(keys_sorted);
    const int64_t* keys_ptr = sorted_keys.data_ptr<int64_t>();
    BG_MARK(bg_t0, bg_sort);

    // Build the permutation ONCE as a dense int64 index and apply it with a
    // single vectorized index_select.
    std::vector<int64_t> orig_order(n);
    std::vector<int64_t> cell_keys(n);
    for (int64_t pos = 0; pos < n; ++pos) {
        int64_t k = keys_ptr[pos];
        orig_order[pos] = k % n;
        cell_keys[pos] = k / n;
    }
    auto orig_idx = torch::from_blob(
                        orig_order.data(), {n},
                        torch::TensorOptions().dtype(torch::kLong))
                        .clone();
    torch::Tensor reordered_x = x_cpu.index_select(0, orig_idx);
    torch::Tensor reordered_idx = orig_idx.clone();
    BG_MARK(bg_t0, bg_reorder);

    // Dense offset table: cell_starts[k] = first reordered index of key k,
    // cell_starts[K] = n (K = batch_size*grid_cell_count). Empty cells have
    // start == the next non-empty cell's start (empty range). Kernel indexes
    // cell_starts[cell_id] directly (O(1), no binary search).
    const int64_t total_cells = batch_size * grid_cell_count;
    std::vector<int64_t> cell_starts(total_cells + 1, n);
    // first occurrence per key
    std::vector<int64_t> first_of(total_cells, -1);
    for (int64_t pos = 0; pos < n; ++pos) {
        int64_t key = cell_keys[pos];
        if (first_of[key] < 0) first_of[key] = pos;
    }
    // cell_starts[k] = first_of[k] for non-empty; for empty, leave n (will fix).
    for (int64_t k = 0; k < total_cells; ++k) {
        if (first_of[k] >= 0) cell_starts[k] = first_of[k];
    }
    // For empty cell k, set cell_starts[k] = first non-empty cell > k (or n).
    // Scanning backward keeps it O(total_cells).
    int64_t next_start = n;
    for (int64_t k = total_cells - 1; k >= 0; --k) {
        if (first_of[k] >= 0) {
            next_start = first_of[k];
        } else {
            cell_starts[k] = next_start;
        }
    }
    cell_starts[total_cells] = n;

    auto offsets_tensor =
        torch::from_blob(cell_starts.data(),
                         {total_cells + 1},
                         torch::TensorOptions().dtype(torch::kLong))
            .clone();
    BG_MARK(bg_t0, bg_off);
    if (ProfileEnabled()) {
        printf("[radius-build] mm=%.3f cell=%.3f sort=%.3f reorder=%.3f "
               "off=%.3f total=%.3f\n",
               bg_mm, bg_cell, bg_sort, bg_reorder, bg_off,
               bg_mm + bg_cell + bg_sort + bg_reorder + bg_off);
        fflush(stdout);
    }

    out.use_grid = true;
    out.grid_cell_count = grid_cell_count;
    out.cell_offsets = offsets_tensor;
    out.reordered_x = reordered_x;
    out.reordered_orig_idx = reordered_idx;
    out.config.cell_size = static_cast<float>(cell_size);
    out.config.origin[0] = static_cast<float>(min_ptr[0]);
    out.config.origin[1] = static_cast<float>(min_ptr[1]);
    out.config.origin[2] = static_cast<float>(min_ptr[2]);
    out.config.dims[0] = dims[0];
    out.config.dims[1] = dims[1];
    out.config.dims[2] = dims[2];
    return out;
}


// Device-side grid build for the single-batch fast path. Grid construction
// (min/max, cell assign, sort, index_select) runs entirely on the device,
// removing the x.cpu() round-trip and CPU-side torch.sort which degrades
// badly under the cgroup CPU quota at N>=32K (CPU sort ~8ms vs device sort
// ~0.07ms at 32K). Correctness is bit-identical to BuildGrid: cell indices,
// sorted keys and index_select are computed on the same fp32 data and were
// verified equal with torch.equal. Only used when batch_size == 1.
GridHostData BuildGridDevice(const torch::Tensor& x_dev,
                             double r, int64_t n,
                             int64_t m, int64_t feature_dim,
                             int64_t max_num_neighbors) {
    GridHostData out;
    if (feature_dim != 3 || n < 8 || m < 8 || max_num_neighbors > 64) {
        return out;
    }

    double bg_t0 = NowMs();
    double bg_mm = 0, bg_cell = 0, bg_sort = 0, bg_reorder = 0, bg_off = 0;
#define BG_MARK(tag, acc) do { if (ProfileEnabled()) { acc += (NowMs() - (tag)); tag = NowMs(); } } while (0)

    auto x_f32 = x_dev.to(torch::kFloat);
    auto min_vals = std::get<0>(x_f32.min(0));
    auto max_vals = std::get<0>(x_f32.max(0));
    auto min_cpu = min_vals.cpu();
    auto max_cpu = max_vals.cpu();
    const float* min_ptr = min_cpu.data_ptr<float>();
    const float* max_ptr = max_cpu.data_ptr<float>();
    BG_MARK(bg_t0, bg_mm);

    const float cell_size = std::max(static_cast<float>(r), 1e-9f);
    int64_t dims[3];
    for (int d = 0; d < 3; ++d) {
        dims[d] = static_cast<int64_t>(
                      std::floor((static_cast<double>(max_ptr[d]) -
                                  static_cast<double>(min_ptr[d])) /
                                 static_cast<double>(cell_size))) +
                  1;
        dims[d] = std::max<int64_t>(dims[d], 1);
    }
    if (dims[0] > (1LL << 20) || dims[1] > (1LL << 20) || dims[2] > (1LL << 20)) {
        return out;
    }
    const int64_t grid_cell_count = dims[0] * dims[1] * dims[2];
    if (grid_cell_count > (1LL << 31)) {
        return out;
    }
    const int64_t kMaxDenseCells = 4 * 1024 * 1024;
    if (grid_cell_count > kMaxDenseCells) {
        return out;
    }

    auto cell0 = ((x_f32.select(1, 0) - min_ptr[0]) / cell_size)
                     .floor().clamp(0, dims[0] - 1).to(torch::kLong);
    auto cell1 = ((x_f32.select(1, 1) - min_ptr[1]) / cell_size)
                     .floor().clamp(0, dims[1] - 1).to(torch::kLong);
    auto cell2 = ((x_f32.select(1, 2) - min_ptr[2]) / cell_size)
                     .floor().clamp(0, dims[2] - 1).to(torch::kLong);
    auto cell_t = cell0 * (dims[1] * dims[2]) + cell1 * dims[2] + cell2;
    BG_MARK(bg_t0, bg_cell);

    auto arange_t = torch::arange(n, torch::TensorOptions().dtype(torch::kLong).device(x_dev.device()));
    torch::Tensor keys_t = cell_t * n + arange_t;
    auto keys_sorted = torch::sort(keys_t);
    torch::Tensor sorted_keys = std::get<0>(keys_sorted);
    BG_MARK(bg_t0, bg_sort);

    torch::Tensor orig_idx = (sorted_keys % n).to(torch::kLong);
    torch::Tensor reordered_x = x_dev.index_select(0, orig_idx);
    torch::Tensor reordered_idx = orig_idx.clone();
    BG_MARK(bg_t0, bg_reorder);

    // Offsets via device bincount + cumsum: offsets[k] = sum of cell counts
    // < k (empty cells contribute 0, so start==end -> kernel skips them). This
    // is bit-identical to the CPU first_of/backward-fill construction but runs
    // on the device (~0.07ms vs ~0.86ms at 8K under the CPU quota).
    torch::Tensor cell_counts =
        torch::bincount(cell_t, {}, static_cast<int64_t>(grid_cell_count));
    auto offsets_tensor =
        torch::zeros({grid_cell_count + 1},
                     torch::TensorOptions().dtype(torch::kLong).device(x_dev.device()));
    offsets_tensor.narrow(0, 1, grid_cell_count).copy_(torch::cumsum(cell_counts, 0));
    BG_MARK(bg_t0, bg_off);
    if (ProfileEnabled()) {
        printf("[radius-build-device] mm=%.3f cell=%.3f sort=%.3f "
               "reorder=%.3f off=%.3f total=%.3f\n",
               bg_mm, bg_cell, bg_sort, bg_reorder, bg_off,
               bg_mm + bg_cell + bg_sort + bg_reorder + bg_off);
        fflush(stdout);
    }

    out.use_grid = true;
    out.grid_cell_count = grid_cell_count;
    out.cell_offsets = offsets_tensor;
    out.reordered_x = reordered_x;  // device tensor
    out.reordered_orig_idx = reordered_idx;  // device tensor
    out.config.cell_size = static_cast<float>(cell_size);
    out.config.origin[0] = static_cast<float>(min_ptr[0]);
    out.config.origin[1] = static_cast<float>(min_ptr[1]);
    out.config.origin[2] = static_cast<float>(min_ptr[2]);
    out.config.dims[0] = dims[0];
    out.config.dims[1] = dims[1];
    out.config.dims[2] = dims[2];
    return out;
}

// The sandbox container is capped at a fixed CPU quota
// The sandbox container is capped at a fixed CPU quota (measured
// cpu.cfs_quota_us = 3.2M us / 100ms period = 32 cores). torch's default
// intra-op pool spawns 128 threads; a burst of min/max/sort on the host grid
// path overshoots the quota and the whole process is frozen for ~78ms (cgroup
// CFS throttling) every few calls. Bounding the pool to the quota during grid
// build eliminates the throttling with negligible BuildGrid cost (N<=64K ops
// are sub-ms single-threaded). The bound is scoped: set before build, restored
// after, so the operator never leaves a global thread limit behind.
namespace {
int32_t NumThreadsCap() {
    const char* env = std::getenv("RADIUS_NUM_THREADS");
    if (env != nullptr) {
        int32_t v = std::atoi(env);
        if (v >= 1 && v <= 256) return v;
    }
    return 32;  // == measured cgroup quota (32 cores)
}
}  // namespace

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

    std::vector<int64_t> row0;
    std::vector<int64_t> row1;
    row0.reserve(static_cast<size_t>(n));
    row1.reserve(static_cast<size_t>(n));

    for (int64_t q = 0; q < m; ++q) {
        int64_t batch = 0;
        if (batch_size > 1) {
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
            batch = low;
        }
        int64_t x_start = 0;
        int64_t x_end = n;
        if (batch_size > 1) {
            x_start = ptr_x[batch];
            x_end = ptr_x[batch + 1];
        }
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
            if (dist2 > r * r) {
                continue;
            }
            if (kept < max_neighbors) {
                row0.push_back(q);
                row1.push_back(i);
                ++kept;
            }
        }
    }

    const int64_t e = static_cast<int64_t>(row0.size());
    auto row0_tensor =
        torch::from_blob(row0.data(), {e},
                         torch::TensorOptions().dtype(torch::kLong))
            .clone();
    auto row1_tensor =
        torch::from_blob(row1.data(), {e},
                         torch::TensorOptions().dtype(torch::kLong))
            .clone();
    return torch::stack({row0_tensor, row1_tensor}, 0).to(x.device());
}

}  // namespace

torch::Tensor radius_npu(
    torch::Tensor x,
    torch::Tensor y,
    std::optional<torch::Tensor> ptr_x,
    std::optional<torch::Tensor> ptr_y,
    double r,
    int64_t max_num_neighbors,
    int64_t num_workers,
    bool ignore_same_index,
    int64_t stream_handle) {
    (void)num_workers;
    TORCH_CHECK(x.device() == y.device(), "radius_npu: x and y must be on the same device");
    TORCH_CHECK(!x.is_cpu() && !y.is_cpu(), "radius_npu: x and y must be NPU tensors");
    TORCH_CHECK(x.dim() == 2 && y.dim() == 2, "radius_npu: x and y must be 2D tensors");
    TORCH_CHECK(x.size(1) == y.size(1), "radius_npu: x and y feature dims must match");
    TORCH_CHECK(x.scalar_type() == y.scalar_type(), "radius_npu: x and y dtypes must match");

    const int64_t n = x.size(0);
    const int64_t m = y.size(0);
    const int64_t feature_dim = x.size(1);
    if (n == 0 || m == 0 || !(r > 0.0) || max_num_neighbors <= 0) {
        return EmptyEdgeIndex(x);
    }
    double t_fn_start = NowMs();
    double t_xcpu = 0.0, t_alloc = 0.0, t_d2h = 0.0, t_compact = 0.0;

    torch::Tensor ptr_x_npu;
    torch::Tensor ptr_y_npu;
    torch::Tensor ptr_x_cpu;
    torch::Tensor ptr_y_cpu;
    int64_t batch_size = 1;
    bool has_batch =
        ptr_x.has_value() && ptr_x->defined() && ptr_y.has_value() && ptr_y->defined();
    if (has_batch) {
        ptr_x_npu = ptr_x->contiguous();
        ptr_y_npu = ptr_y->contiguous();
        TORCH_CHECK(ptr_x_npu.scalar_type() == torch::kLong,
                    "radius_npu: ptr_x must be int64");
        TORCH_CHECK(ptr_y_npu.scalar_type() == torch::kLong,
                    "radius_npu: ptr_y must be int64");
        TORCH_CHECK(ptr_x_npu.dim() == 1 && ptr_y_npu.dim() == 1,
                    "radius_npu: ptr_x and ptr_y must be 1D");
        TORCH_CHECK(ptr_x_npu.numel() == ptr_y_npu.numel(),
                    "radius_npu: ptr_x and ptr_y sizes must match");
        batch_size = ptr_x_npu.numel() - 1;
        TORCH_CHECK(batch_size > 0, "radius_npu: batch_size must be positive");
        if (batch_size > 1) {
            ptr_x_cpu = ptr_x_npu.cpu().contiguous();
            ptr_y_cpu = ptr_y_npu.cpu().contiguous();
        } else {
            has_batch = false;
        }
    }

    const auto dtype = x.scalar_type();
    if (dtype == torch::kDouble) {
        return RadiusCpuFallback(x, y, ptr_x_cpu, ptr_y_cpu, batch_size, r,
                                 max_num_neighbors, ignore_same_index);
    }
    TORCH_CHECK(dtype == torch::kFloat || dtype == torch::kHalf ||
                    dtype == torch::kBFloat16,
                "radius_npu: supported dtypes are float16, bfloat16, float32, float64");

    // Single-batch fast path: build the grid on-device (no x.cpu() round trip,
    // no CPU torch.sort which stalls under the cgroup quota at N>=32K). The
    // device build is bit-identical to the CPU one (verified with torch.equal)
    // and reordered_x/orig_idx come back already on device, skipping the H2D.
    // batch>1 keeps the CPU build (rare, small-N tests; device batch handling
    // adds complexity for no benchmark benefit).
    torch::Tensor x_cpu;
    if (batch_size == 1) {
        x_cpu = torch::Tensor();
    } else {
        x_cpu = x.cpu().contiguous();
    }
    RADIUS_PHASE("x.cpu", t_xcpu, t_fn_start);
    double t_build_start = NowMs();
    int32_t prev_threads = torch::get_num_threads();
    int32_t cap = NumThreadsCap();
    if (prev_threads > cap) {
        torch::set_num_threads(cap);
    }
    GridHostData grid;
    if (batch_size == 1) {
        grid = BuildGridDevice(x, r, n, m, feature_dim, max_num_neighbors);
        aclError sync_ret = aclrtSynchronizeDevice();
        TORCH_CHECK(sync_ret == ACL_SUCCESS,
                    "radius_npu: device-grid-build sync failed: ", sync_ret);
    } else {
        grid = BuildGrid(x_cpu, ptr_x_cpu, batch_size, r, n, m,
                         feature_dim, max_num_neighbors);
    }
    if (prev_threads > cap) {
        torch::set_num_threads(prev_threads);
    }
    double t_build = 0.0;
    RADIUS_PHASE("build", t_build, t_build_start);

    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t core_num = ascendcPlatform->GetCoreNumAiv();
    if (core_num == 0) {
        core_num = 1;
    }

    double t_prep_start = NowMs();
    RadiusTilingData tiling{};
    tiling.n = n;
    tiling.m = m;
    tiling.feature_dim = feature_dim;
    tiling.batch_size = batch_size;
    tiling.max_num_neighbors = max_num_neighbors;
    tiling.r2 = static_cast<float>(r * r);
    tiling.ignore_same_index = ignore_same_index ? 1 : 0;
    tiling.core_num = static_cast<int64_t>(core_num);
    tiling.workspace_pairs = m * max_num_neighbors;
    tiling.use_grid = grid.use_grid ? 1 : 0;
    tiling.unique_cells = grid.grid_cell_count;  // dense offset stride
    tiling.config_ptr = 0;
    double t_prep = 0.0;
    RADIUS_PHASE("prep", t_prep, t_prep_start);

    auto long_opts = torch::TensorOptions().dtype(torch::kLong).device(x.device());
    double t_alloc_start = NowMs();
    torch::Tensor counts = torch::zeros({m}, long_opts);
    torch::Tensor out_row0 = torch::empty({m * max_num_neighbors}, long_opts);
    torch::Tensor out_row1 = torch::empty({m * max_num_neighbors}, long_opts);
    RADIUS_PHASE("alloc", t_alloc, t_alloc_start);

    double t_h2d_start = NowMs();
    torch::Tensor offsets_npu;
    torch::Tensor reordered_npu;
    torch::Tensor orig_npu;
    torch::Tensor config_npu;
    if (grid.use_grid) {
        offsets_npu = grid.cell_offsets.to(x.device());
        if (batch_size == 1) {
            // Device grid build already produced NPU tensors.
            reordered_npu = grid.reordered_x;
            orig_npu = grid.reordered_orig_idx;
        } else {
            reordered_npu = grid.reordered_x.to(x.device());
            orig_npu = grid.reordered_orig_idx.to(x.device());
        }
        auto config_cpu =
            torch::from_blob(&grid.config,
                             {static_cast<int64_t>(sizeof(RadiusGridConfig))},
                             torch::TensorOptions().dtype(torch::kUInt8))
                .clone();
        config_npu = config_cpu.to(x.device());
    }

    // Tiling travels through GM as raw bytes; structs are never staged
    // by value through the SIMT launch path (see radius_kernel.cpp).
    auto tiling_cpu =
        torch::from_blob(&tiling,
                         {static_cast<int64_t>(sizeof(RadiusTilingData))},
                         torch::TensorOptions().dtype(torch::kUInt8))
            .clone();
    torch::Tensor tiling_npu = tiling_cpu.to(x.device());

    double t_h2d = 0.0;
    RADIUS_PHASE("h2d", t_h2d, t_h2d_start);

    // Launch the kernel on the torch framework's current stream (the raw
    // aclrtStream handle is passed from Python via torch.npu.current_stream()).
    // All prior device work (counts zero-fill, H2D copies of grid arrays /
    // tiling / ptr tensors) is enqueued on this same stream, so the kernel is
    // naturally ordered after it WITHOUT an explicit device-wide barrier (the
    // old aclrtSynchronizeDevice + private Create/Destroy stream per call).
    // The op is still host-synchronous by design: we sync this same stream
    // after launch.
    aclrtStream stream = reinterpret_cast<aclrtStream>(stream_handle);
    if (stream == nullptr) {
        // Fallback for callers that do not pass a stream: create a reusable
        // static stream so the loop never pays Create/Destroy per call.
        static aclrtStream fallback_stream = []() {
            aclrtStream s = nullptr;
            aclError r = aclrtCreateStream(&s);
            TORCH_CHECK(r == ACL_SUCCESS,
                        "radius_npu: static aclrtCreateStream failed: ", r);
            return s;
        }();
        stream = fallback_stream;
        // Static private stream has no ordering with the framework stream:
        // fall back to a device-wide barrier before launch.
        aclError sync_ret = aclrtSynchronizeDevice();
        TORCH_CHECK(sync_ret == ACL_SUCCESS,
                    "radius_npu: pre-launch device sync failed: ", sync_ret);
    }
    uint8_t* tiling_gm_data = tiling_npu.data_ptr<uint8_t>();
    int64_t* ptr_x_data =
        (has_batch && batch_size > 1) ? ptr_x_npu.data_ptr<int64_t>() : nullptr;
    int64_t* ptr_y_data =
        (has_batch && batch_size > 1) ? ptr_y_npu.data_ptr<int64_t>() : nullptr;
    int64_t* offsets_data =
        grid.use_grid ? offsets_npu.data_ptr<int64_t>() : nullptr;
    int64_t* uniq_data = nullptr;  // dense grid: no unique_cell_ids array
    uint8_t* config_data =
        grid.use_grid ? config_npu.data_ptr<uint8_t>() : nullptr;
    int64_t* counts_data = counts.data_ptr<int64_t>();
    int64_t* row0_data = out_row0.data_ptr<int64_t>();
    int64_t* row1_data = out_row1.data_ptr<int64_t>();

    double t_launch_start = NowMs();
    if (dtype == torch::kFloat) {
        LaunchRadiusKernel<float, 0>(
            static_cast<float*>(x.data_ptr()), static_cast<float*>(y.data_ptr()),
            ptr_x_data, ptr_y_data, uniq_data, offsets_data,
            grid.use_grid ? static_cast<float*>(reordered_npu.data_ptr()) : nullptr,
            grid.use_grid ? orig_npu.data_ptr<int64_t>() : nullptr,
            counts_data, row0_data, row1_data, config_data, tiling_gm_data,
            stream);
    } else if (dtype == torch::kHalf) {
        LaunchRadiusKernel<uint16_t, 1>(
            static_cast<uint16_t*>(x.data_ptr()),
            static_cast<uint16_t*>(y.data_ptr()),
            ptr_x_data, ptr_y_data, uniq_data, offsets_data,
            grid.use_grid ? static_cast<uint16_t*>(reordered_npu.data_ptr()) : nullptr,
            grid.use_grid ? orig_npu.data_ptr<int64_t>() : nullptr,
            counts_data, row0_data, row1_data, config_data, tiling_gm_data,
            stream);
    } else {
        LaunchRadiusKernel<uint16_t, 2>(
            static_cast<uint16_t*>(x.data_ptr()),
            static_cast<uint16_t*>(y.data_ptr()),
            ptr_x_data, ptr_y_data, uniq_data, offsets_data,
            grid.use_grid ? static_cast<uint16_t*>(reordered_npu.data_ptr()) : nullptr,
            grid.use_grid ? orig_npu.data_ptr<int64_t>() : nullptr,
            counts_data, row0_data, row1_data, config_data, tiling_gm_data,
            stream);
    }

    aclError acl_ret = aclrtGetLastError(ACL_RT_THREAD_LEVEL);
    TORCH_CHECK(acl_ret == ACL_SUCCESS,
                "radius_npu: kernel launch failed: ", acl_ret);
    acl_ret = aclrtSynchronizeStream(stream);
    TORCH_CHECK(acl_ret == ACL_SUCCESS,
                "radius_npu: stream sync failed (device fault): ", acl_ret);
    double t_launch = 0.0;
    RADIUS_PHASE("launch+sync", t_launch, t_launch_start);

    double t_d2h_start = NowMs();
    double t_compact_start = NowMs();
    // Compact the dense m*K buffers into [2, E] on the DEVICE, then D2H-copy
    // only the compressed result (E int64 rows) instead of the full m*K buffer
    // (64K*32*8B = 16MB at N=64K). row0[q*K+p] is always q, so it is rebuilt
    // from counts with repeat_interleave (no out_row0 read at all); out_row1
    // is compressed with masked_select. Both ops run on the NPU.
    //
    // NOTE: counts/out_row0/out_row1 live on x.device(); the mask and the two
    // compact tensors are device tensors too. Only the final compact0/compact1
    // (E elements) cross to host. This removes ~2ms of 16MB D2H + ~5ms of CPU
    // masked_select at N=64K (see RADIUS_PROFILE=1).
    const int64_t e = counts.sum().item<int64_t>();
    if (e == 0) {
        RADIUS_PHASE("compact", t_compact, t_compact_start);
        if (ProfileEnabled()) {
            printf("[radius-profile] xcpu=%.3f build=%.3f prep=%.3f "
                   "alloc=%.3f h2d=%.3f launch+sync=%.3f d2h=%.3f "
                   "compact=%.3f total=%.3f\n",
                   t_xcpu, t_build, t_prep, t_alloc, t_h2d, t_launch, t_d2h,
                   t_compact,
                   t_xcpu + t_build + t_prep + t_alloc + t_h2d + t_launch +
                       t_d2h + t_compact);
            fflush(stdout);
        }
        return torch::stack(
                   {torch::empty({0}, torch::TensorOptions().dtype(torch::kLong)),
                    torch::empty({0}, torch::TensorOptions().dtype(torch::kLong))},
                   0)
            .to(x.device());
    }
    const int64_t stride = max_num_neighbors;
    auto long_dev = torch::TensorOptions().dtype(torch::kLong).device(x.device());
    auto arange_k = torch::arange(stride, long_dev);
    // mask = (arange_k[None, :] < counts[:, None]) flattened; [m*K] bool.
    auto mask_t =
        arange_k.unsqueeze(0)
            .expand({m, stride})
            .lt(counts.unsqueeze(1).expand({m, stride}))
            .reshape({-1});
    auto compact1 = out_row1.masked_select(mask_t);
    auto compact0 =
        torch::arange(m, long_dev).repeat_interleave(counts);
    // The grid-path kernel k-way merges neighbor cells in ascending x-index
    // order, so compact0/compact1 are already in the exact order the CPU
    // reference produces (matches official test_radius.py torch.equal). No
    // re-sort needed.
    RADIUS_PHASE("compact", t_compact, t_compact_start);
    if (ProfileEnabled()) {
        printf("[radius-profile] xcpu=%.3f build=%.3f prep=%.3f "
               "alloc=%.3f h2d=%.3f launch+sync=%.3f d2h=%.3f "
               "compact=%.3f total=%.3f\n",
               t_xcpu, t_build, t_prep, t_alloc, t_h2d, t_launch, t_d2h,
               t_compact,
               t_xcpu + t_build + t_prep + t_alloc + t_h2d + t_launch +
                   t_d2h + t_compact);
        fflush(stdout);
    }
    // Stack on device then move the small [2, E] result to host.
    return torch::stack({compact0, compact1}, 0).cpu().to(x.device());
}
