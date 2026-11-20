# AB —— `v379-c3pack` vs `v373-ntab`（真机预检，零额度）

- 机器：DevLab 910B3 / CANN 9.2.1（`/usr/local/Ascend/cann-9.2.1/aarch64-linux`）
- 时间：2026-11-20 07:21–07:49 UTC
- 臂 A（基线）`v373-ntab`：`op_kernel/radius.cpp` 98056 B，md5 `7cb9b829557423c8f0d011d845853aca`
- 臂 B（被测）`v379-c3pack`：106243 B，md5 `bfb6090961b74ad286fbcf5fcd1d82a7`（+8187 B vs A）
- 变体目录：`/workspace/dsh/variants/{v373-ntab,v379-c3pack}`，**各自私有** `install/vendors/customize`
- 原始数据：`/workspace/dsh/reports/{c3pack_ab,probe2_tab,probe2_abg}.tsv` +
  `{c3pack_ab,probe2}.log`（本仓同名结论见 `ops/radius/v379-c3pack/NOTES.md` §10）

## VARIANT / BUILD

| 项 | 结果 |
|---|---|
| `source .../vendors/customize/bin/set_env.bash` + `bash build.sh` | **BUILD_RC=0** |
| `.run` 产物 | `proj/build_out/custom_opp_openEuler_aarch64.run` 存在 |
| 私有安装 `.run --install-path` | rc=0，`install/vendors/customize/` 树完整 |
| 内核 `.o` | 2 个 × 407776 B（`ascend910b/radius/Radius_*.o`） |
| 上传 md5 一致性 | 远端 `src/op_kernel/radius.cpp` md5 == 本地 md5，CR 计数 = 0 |

## 机械面（`rc=0` 不算数）

**146 次 `driver2` 运行：`507035` / `EZ9999` / `aivec error` 一次都没有；全部 `rc=0`、`verify=PASS`、
`mismatches=0/…`。** 每格 5 轮 × 2 臂，`OUTBIN` 落盘后 md5 比对：

| shape | r 档 | A 的 OUTBIN md5（5 文件同 hash） | B 的 OUTBIN md5 | 判定 |
|---|---|---|---|---|
| D=2 n=2048 | `cw≈100` | `c238f43c6fb3853a9111685dd17dde29` | 同 | **同** |
| D=2 n=2048 | `cw≫128` | `7014fa3fd74b8a8f3a57a9868c13eae1` | 同 | **同** |
| D=2 n=4097 | `cw≈100` | `e9f96f735a7a6e9dd81e0ff0620097c6` | 同 | **同** |
| D=2 n=4097 | `cw≫128` | `211c273be83f0ff2d4054f986c78d9ac` | 同 | **同** |
| D=2 n=16385 | `cw≈100` | `2e1b5663165e767798caceec5a1ab0f9` | 同 | **同** |
| D=2 n=16385 | `cw≫128` | `e12b785bcbcaa1b5a8b39c2d0024bbd5` | 同 | **同** |
| D=2 n=1025 | `cw≈100` | `0c4810b9275ca5cd61010d562fa9fb5b` | 同 | **同** |
| D=2 n=1025 | `cw≫128` | `f254d55ec7312735bfba416f1f828119` | 同 | **同** |
| D=2 n=1536 | `cw≈100` | `5ce4b3afda624db1814522f754c45ff2` | 同 | **同** |
| D=2 n=1536 | `cw≫128` | `53cc6b793901e0c59b87fe5246fea3c3` | 同 | **同** |
| D=3 n=4097（对照，`DD==2` 门关） | r=0.435 | `2f2889354eb3fcce1364129419e55b9e` | 同 | **同** |

⇒ 结论：`switch` 展开的 16 个**编译期常量槽基址**在真机上合法（本地 shim 没有 32 B 对齐规则，这一条
只能真机验）；`qlim = min(16, nvu>>7)` 的两个边界档（`n=1025`⇒8、`n=1536`⇒12）逐字节正确；
**`cw≫128` 的溢出回退路径**也逐字节相同。

## 速度面（同锁背靠背、5 轮 × 30 reps，median µs）

| shape | A | B | B/A |
|---|---|---|---|
| m=33 k=64 D=2 n=2048 `cw≈100` | 40.04 | 37.90 | 0.947 |
| m=33 k=64 D=2 n=4097 `cw≈100` | 39.87 | 38.92 | 0.976 |
| m=33 k=64 D=2 n=16385 `cw≈100` | 46.60 | 47.01 | 1.009 |
| m=33 k=64 D=2 n=1025 `cw≈100` | 28.11 | 27.56 | 0.980 |
| m=33 k=64 D=2 n=1536 `cw≈100` | 33.35 | 32.75 | 0.982 |
| m=33 k=64 D=3 n=4097 | 41.74 | 40.56 | 0.972 |
| m=800 k=64 D=2 n=2048 `cw≈100` | 76.92 | 81.13 | **1.055** |
| m=800 k=64 D=2 n=4097 `cw≈100` | 88.98 | 88.56 | 0.995 |
| m=800 k=64 D=2 n=16385 `cw≈100` | 132.34 | 129.98 | 0.982 |
| m=800 k=64 D=2 n=16385 `cw≫128` | 88.91 | 105.91 | **1.191** |

⇒ **无赢面**（0.95–1.06 噪声带；唯一越界的是回退档 +19% = 每对多付 4 个全宽预筛算子）。
`T(Q)` 模型漏了"预筛本身就是 4 个全宽算子"这一项 —— 它不是免费的，和基链一条 `d2` 同量级。

## 附录：固定开销探针（父 = `v373-ntab`，各自 `return true` 提前退出）

| n | `ret0`（进 `RadiusGridScan` 即返回） | `tabonly`（两表造完即返回） | 造表 | base |
|---|---|---|---|---|
| 320 | 14.77 | 16.90 | 2.13 | 21.09 |
| 900 | 14.42 | 24.49 | 10.07 | 28.91 |
| 1025 | 15.46 | 25.79 | 10.33 | 29.31 |
| 2048 | 18.21 | 34.95 | 16.74 | 37.93 |
| 4097 | 14.58 | 33.71 | 19.13 | 38.73 |

- 🔴 **`ret0` 那一列不是内核成本，是「仪器地板」。** 后续补测（`build/devlab/notes/ENTRY_DECOMP.md`）证明：
  `radius()` 第一行就 return（连 `GET_TILING_DATA` 都不执行）读数**一样**（16.10 vs 15.17 µs，差在噪声内），
  且同二进制 5 轮的重复性就有 ±3.5 µs、全表最小值 2.80 µs ⇒ 那一列的量级是**每发射一次的主机/排队代价**，
  与我们的代码无关。**只有「造表」那一列（`tabonly − ret0`）是真设备时间**：`2×min(NB,n)` 次 `SetValue`、单表项 **4.9 ns**（本处 9–10 ns 是两表合计，同量级）。
- 两探针臂符号字节差 960 B ⇒ `SetValue` 那两圈没被 DCE（读数有效）。
- ⚠️ 探针臂不写输出 ⇒ `verify=FAIL` 是设计如此，**它们的时间不是速度数据点**，只作差值用。
