# v2331-csr-dcci —— CSR 标量 GM 写 `pCN` 后补 `DataCacheCleanAndInvalid`

## 血统

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2325-us4-slim`（冻结基准，一字未改） |
| 血统 `op_kernel/radius.cpp` | 258 254 B，md5 `df7db4aa221cce2b6fb341d1ba30f3dd` |
| 本包 `op_kernel/radius.cpp` | 258 350 B（+96 B），md5 `1793d5790f35049bb61fc4ea95a45936` |
| `op_host/radius.cpp` / `*_tiling.h` / `tiling_key_radius.h` | 与血统包逐字节相同 |
| CRLF 计数 | 0（LF） |
| sid | **未发** |

## 唯一变量（文件 + 行）

`op_kernel/radius.cpp` 第 **4881** 行（本包行号；血统包同一位置为 `    syncAll();`）：

```cpp
    DataCacheCleanAndInvalid<float, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>(gCN);
    syncAll();
    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);
```

只加这一行，无其它改动。`gCN` 是 L3917 `gCN.SetGlobalBuffer(pCN)` 建立的 `GlobalTensor<float>`，
覆盖 `RadiusGlobalCSR` 里全部 5 处标量 GM 写（L4644 / L4722 / L4787 / L4835 / L4871）。

## API 依据（本仓真机先例，非猜测）

`refs/others/code/op_kernel/pinv_cube_residual.h` L19 / L67 / L78 / L169（一个**实际提交过**的算子）：

```cpp
DataCacheCleanAndInvalid<int32_t,CacheLine::SINGLE_CACHE_LINE,DcciDst::CACHELINE_OUT>(control);
```

`control` 同为 `GlobalTensor<int32_t>` ⇒ 模板三参 + GlobalTensor 形态与本包一致。

## 为什么改这里

静态审计（`refs/ascend-c-910b/kernel_audit.py`）报 `SYNCALL_WITHOUT_DCCI`：
`RadiusGlobalCSR` 用**标量** GM 存写 `__gm__ float *pCN`，随后 `syncAll()`，再由**别的核**
`DataCopyPad` 读回（L4882）。全文件 `DataCacheCleanAndInvalid` 出现 **0** 次。
标量 GM 存可能停在 core 的写缓存里，跨核可见性无保证 ⇒ 读回值可能是旧值。

## 预期 + 预登记判据

- 预期：`c6`（`m=1024 K=24 n=4096 D=2 r=0.12 fp32`，`bn=40` ⇒ 走 CSR）的
  `mismatches` 由 **43188 / 49152** 掉到 **0**。
- 反证条件（任一成立即「缓存假说被否」）：`c6` `mismatches` 仍 > 0 且与 43188 同量级；
  或 `c6` 变 `rc=507035`；或其它 7 格读数变差（说明这行有代价/有副作用）。
- 若为真：c6 的"算法错"其实是**跨核可见性 bug**，与 `507035` 的 UB 越界是两件独立的事。

## 判题影响

不改语义（DCCI 只影响可见性，不改变任何数值）。若 c6 由 FAIL 变 PASS，则 `v2325-us4-slim`
这一系的 c6 读数全部作废重测。

## 实测结果（2026-12-03，真机 `pkgtest.sh`，同会话 A/B）—— **假说被否**

```
# 基线 v2325_b4（.o md5 f3c813e684c157991bd044a9ef2b7ec8）
CELL c6 :: RUN rc=0 verify=FAIL mismatches=43188/49152 :: kernel_us median=72.380
# 本包 v2331d（.o md5 0829dd76c1056e577bb9a707868924ac，确认 DCCI 已编入）
CELL c6 :: RUN rc=0 verify=FAIL mismatches=43188/49152 :: kernel_us median=72.540
```

8 格逐格相同（`c2` 同为 `5325/10240`，其余 `0`）⇒ `pCN` 跨核可见性**不是** c6 错的原因。
本包**不发**（负结果留档）；`sid` 仍为「未发」。

