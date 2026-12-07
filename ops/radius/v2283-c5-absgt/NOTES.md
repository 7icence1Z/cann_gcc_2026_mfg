# v2283-c5-absgt —— `v2282` 的**备胎**：`CMPMODE::NE` → `Abs` + `CMPMODE::GT`

- **血统**：`v2282-c5-andmask`（唯一父包，本包 = 它的 kernel 上**一处** 3 行替换）。
- **sid**：**未发**（一次都没提交过平台）。
- **定位**：**只在平台报 `CMPMODE::NE` 不支持 / `CompareScalar` 第 4 参非法时**才用。
  若平台报的是 `And` 一族错误 —— **本包不适用**（`And` 是整条机制的地基，没有替代形态）。

---

## 1. 唯一变量（文件 + 行）

`op_kernel/radius.cpp`，`RadiusGlobalCSR` 的 `DD == 3` 分支（v2282 L5241 附近）：

```c
// v2282
CompareScalar(u.msk2, tB, 0.0f, CMPMODE::NE, (uint32_t)w);
// v2283
Abs(tB, tB, (uint32_t)w);
PipeBarrier<PIPE_V>();
CompareScalar(u.msk2, tB, 0.5f, CMPMODE::GT, (uint32_t)w);
```

**语义等价**：`t = ppj − qi` 两端都是 `|·| ≤ 65536` 的整数 ⇒ fp32 精确 ⇒ `|t| ∈ {0} ∪ [1, 2^24]`
⇒ `|t| > 0.5 ⟺ t ≠ 0 ⟺ ppj ≠ qi`。与 NE 版**逐位等价**（`tB` 之后不再需要原值，原地覆盖安全）。

**代价**：掩码域 lane 从 `1.06w`（`CompareScalar` 的 `w/16` 是个小头）变成 `1.13w`：
多一条全宽 `Abs`（`w` lane = 2 496 lane ≈ 389 cycle ≈ 0.22 µs/格 × 43 格 ≈ **−9.3 µs 的收益被吐回 1 µs**）
⇒ 相对 v2282 净慢 ≈ **1 µs**（可忽略，仍比旧 5-op 链省 ≈ 77 %）。

---

## 2. 为什么该用的两个都"有真机先例"

| API | 本地依据 | 真机依据 |
|---|---|---|
| `Abs(dst, src, calCount)` | 本地无此桩 ⇒ 由 `build/us4_sub5/suite_and.py` **只在内存 TU 尾部追加**（冻结 shim 一字未改） | [`refs/**/pinv_cube_residual.h:84`](../../refs/others/code/op_kernel/pinv_cube_residual.h) 里 `Abs(scratch[0], cache, count)` 是**已提交算子**的写法 |
| `CMPMODE::GT` | 桩枚举 `{LT,LE,GT,GE,EQ,NE}` 照官方 `CMPMODE` 抄 | 包内已有 `CMPMODE::LE` 的读数；`GT` 与 `LE` 是同一组比较谓词的镜像（`GT(a,b) == !LE(a,b)`，差别只在相等边界，本处 `0.5` 不可能是整数 ⇒ 边界无歧义） |

---

## 3. 门禁（全绿，**只证语义**，`[UNVERIFIED]` 性能）

```
python -B build/us4_sub5/suite_and.py v2283-c5-absgt
  用例 34/34 PASS
  v2282-c5-n60k-m5120-ign1-r2.0    PASS csr=40 nek=2323 ncore=40 andw=2323 old=0   ← golden 逐字节 OK
  v2282-c5-n60k-m5120-ign1-r0.126  PASS csr=40 nek=2323 ncore=40 andw=2323 old=0   ← golden 逐字节 OK
  v2282-c5-n60k-m5120-ign0-r2.0    PASS csr=40 nek=0    ncore=0  andw=0    old=0
  v2282-c5-n60k-m5120-ign0-r0.126  PASS csr=40 nek=0    ncore=0  andw=0    old=0
  v2282-d2-ign-old-chain (D=2)     PASS csr=40 nek=0    ncore=0  andw=0    old=123
  UB 自检: D=3 mskB=1024 oMK=115744 align=0/0 ubEnd=185888 m16=160 | D=2 ubEnd=188928 mskB=512
  RESULT: PASS
```

- **40/40 核 + `nek=2323` + `andw=2323`** ⇒ 换形态后新路径**仍然**在判题真形状上真跑（不是"全绿但零覆盖"）。
- `Abs` 版与 `NE` 版在**同一批 2323 次 × 40 核**上给出**逐字节相同**的 golden ⇒ "两种谓词写法语义等价"已被本地证实。
- D=2 的 `ubEnd=188928 / mskB=512` 与 v2282 **逐字相同**（本包不碰 D=2）。

---

## 4. 交付面

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 347 348 | `74f372e94736…`（v2282 是 346 885 / `aefc2e4b76b7…`；+463 B） |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec…`（与 v2282 同） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a1500402…`（同） |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf…`（同） |
| **合计** | **375 141 B** | margin 13 859 < 389 000 ✓ |

`CRLF=0`、`ctrl=0`、无 `PRINTF`/`getenv`、`currentWorkspace[0]=0`（host L265，未改）。

## 5. 预登记判据

1. 8/8 Pass；c5 的 golden 逐字节 OK（`ignSame=true` 的用例一旦语义错必 WA）。
2. 只在 v2282 报 `NE` 类编译错误时启用；启用后 c5 预期 **158.6 + ~1 = 159.6 µs**（比 v2282 慢 ≈1 µs，可忽略）。
3. 若 v2282 正常跑通 ⇒ **本包作废**（不进台账，不回滚 v2282）。
