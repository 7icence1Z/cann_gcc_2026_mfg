# v2640-p1-merged —— P1 Top-3 快速内核候选（四文件，提交面）

> **一句话**：把四个独立通过门禁的 P1 包（`v2605-us4-break5` 为基座 + `v2606-c5fast` +
> `v2609-c3fast` + `v2599-c4cellub`）合成**一份** kernel；提交面恰好 4 文件、324 648 B
> （限 386 000 B，余 61 352 B），本地 `bn=40` 语义门禁全绿，CANN 9.2.1 真机编译
> `BUILD_RC=0 / INSTALL_RC=0`。**未提交 cannjudge**（由 lead 统一发炮）。

---

## 1. 四文件与 md5（本目录 = 提交面，只有这 4 个文件）

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | **287 842** | `09f6a81bd590efe973f591d81ba84148` |
| `op_kernel/radius_tiling.h` | **3 447** | `28ddfd862c53c09e7c8a28b2a1169fdf` |
| `op_kernel/tiling_key_radius.h` | **3 430** | `afada4ae46bf3485043760dd0bd40bde` |
| `op_host/radius.cpp` | **29 929** | `14ba46a57f737fece20b9e1404c7cfad` |
| **合计** | **324 648** | `< 386 000`（余 **61 352 B**；按 390 KiB=399 360 口径余 74 712 B） |

- `CRLF = 0`、裸 `CR = 0`、无 BOM（四文件逐一核过）。
- `currentWorkspace[0] = 0` 保留（host 一处）；无 `PRINTF` / `getenv` / 环境变量读取；
  无 `ASCENDC_TPL_KERNEL_TYPE_SEL`（本候选不启用 AIV_ONLY，理由见 §5）。
- AICore 无 `unsigned → float` 直转（全部经 `(float)(int32_t)(...)` 中转）。

## 2. 合并拓扑（`devlab_tmp/v2640/merge.py`，锚点每处断言恰好命中一次）

基座 **`v2605-us4-break5`**（= `v2597-c3vec` + P1 入口表 + P2 `S_V`）已含 c3vec 与 568 B
`RadiusTilingData`，因此只叠加三块互不相交的改动：

| 来源 | 落点 | 内容 |
|---|---|---|
| `v2606-c5fast` | `op_kernel` DD==3 CSR 臂 | `cp=(ci==0)?1000:1728`；`spOK … real >= ((DD==3)?16:64)`；新增 `RadiusCsrCut<DD>` 并在主邻域与预取枚举两处逐轴裁剪 |
| `v2609-c3fast` | host + `op_kernel` DD==2 arm | host `m >= (kW_h?1024:512)` → **128**；kernel `a.m < (kW?1024:512)` → **128**；新增 `rSafe` 闸（`r <= 0.75·cs[d]` 全轴成立才进 CSR） |
| `v2599-c4cellub` | `op_kernel` | 插入 `RadiusCubUB` + `RadiusCellUB2D<DD,FP16>`（~400 行），`RadiusCub2DOn=true`；在 `RadiusGlobalCSR<2,false>` 前一行 `if (RadiusCub2DOn && RadiusCellUB2D<2,false>(args_)) return;` |

**注释剥离**：prestrip kernel 370 595 B → 最终 287 842 B（行数保持，只删注释），
`.prestrip/` 保留原注释版用于注释锚点探针。

## 3. 本地语义验证（只证语义，不是性能证据）

1. **34 用例门禁**（`build/v2202_suite/run_suite.py`，`bn=40` 驱动补丁）在 `.prestrip` 上
   **34/34 PASS，`RESULT: PASS`**，编译 10.13 s。剥离注释后代码逐行同义；
   注意该门禁的驱动锚点含注释，故对 `.prestrip` 跑，不对剥离版跑。
2. **c4 臂 A/B**（`devlab_tmp/v2640/verify_c4.py`，12 个 c4 形状，`bn=40`）：
   A 相（注入臂）**12/12 PASS**，`csr=0`（臂接管且逐字节等于 golden）；B 相（原生 CSR）
   同样 PASS。`csr 40→0 且两侧 PASS` 的用例数 = **8**。覆盖 `bn=8/64`、`k=12`、`d=3`、
   `n=16385`、`k=256`、`r=0.1/0.126/2.0/800`、`ignSame`。
3. **臂路由探针**（`devlab_tmp/v2640/probe_arms.py`，`bn=40`，判题密度档）：

| 用例 | gold | 臂计数（40 核） | csrok |
|---|---|---|---|
| c5 n=60000 m=5120 D3 f16 r=0.1 | PASS | csr=40 | **40** |
| c5 同上 r=0.126 | PASS | csr=40 | **40** |
| c5 同上 r=2.0 | PASS | csr=40 | **40** |
| c5 同上 r=6.0 | PASS | csr=40 | **40** |
| c4 n=20480 m=7585 D2 f32 r=0.1 | PASS | csr=40 | **40** |
| c4 同上 r=2.0 | PASS | csr=40 | **40** |
| c3 n=16384 m=1500 D2 f16 r=2.0 | PASS | csr=40 | **40** |
| c3 同上 r=20.0 | PASS | csr=40, grid=40 | 0（rSafe 主动回退） |

⇒ v2609 的 `rSafe` 在判题密度档**不会**误伤 c5/c4/c3 的 CSR 收益；只在 `r > 0.75·h`
（本 cell 约 >37.5）时回退，c3 `r=20` 的主动回退语义仍 PASS。

## 4. CANN 9.2.1 真机编译（HiDevLab `/workspace/run_9502/build.sh`）

- 纯四文件包：`gen rc=0`、**`BUILD_RC=0`**、`INSTALL_RC=0`，产出
  `custom_opp_openEuler_aarch64.run`（1 187 642 B），39 s。
- `build.log` 中 12 条 `error` 字样全部是 CANN 头文件路径/`ge_error_codes.h` 弃用注记，
  无编译错误。
- 变量对照：`v2442-tplkt-aiv` 的 `tiling_key_radius.h`（三处 `ARGS_SEL` 末尾加
  `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)`）**同样 `BUILD_RC=0`**（1 187 038 B），
  但按全仓 A/B 记录该开关实测 ≈0，且本地门禁对该宏零校验力 ⇒ **不纳入本候选**。

## 5. 真机执行（910B2，HiDevLab）

- 设备现状：仅 NPU 2 `910B2`，`Health : Alarm`（温度 42 °C、功耗 95 W、HBM 3460/65536 MB、
  无进程），**48 AIV**；判题机是 **40 AIV**。
- 48-AIV 档（`USE_CSR=0` 的 TU）：merged 在
  `n=20480 k=64 m=5120 D=2 fp32 r=0.1` 上 **`verify=PASS mismatches=0/655360`**，
  `median 164.6 µs`（baseline `v2597` 同 cell 165.1 µs；差异在窗口噪声内）。
  这一跑证明**非 CSR 路径**在真机逐字节正确，但**没有**执行任何 P1 新臂。
- 判题拓扑（40 AIV）**本机不可测**：
  - host 的 `num_cores_aiv == 40` 是 CSR TU 的硬门，48 AIV 下永远选 `USE_CSR=0`；
  - 把 host 的 `blockDim` 钳到 40 的模拟**无效**——baseline 直接
    **`Runtime Error 507035`**（vector core exception），说明 48 物理核上跑 40 块不是合法配置，
    该组读数全部作废（merged 在该模拟下的 FAIL 同样作废）。
  ⇒ c4 臂 / v2606 c5 裁剪 / v2609 c3 闸的真机性能与拓扑正确性，只能由 lead 在判题机 40 AIV 上验证。

## 6. 残余风险与预登记判据（发炮前必读）

1. **c4 臂**：本地 `bn=40` 12/12 逐字节 PASS，但**从未在 910B2 40 AIV 上跑过**。
   若判题 c4 变慢或 WA，回滚到 `v2605-us4-break5`（只去掉 §2 的 c4 两行）。
2. **v2606 c5 裁剪**：依赖 `r <= h` 的 3×3 邻域前提；判题密度 `r∈{0.1,0.126,2.0}` 均远小于
   `h≈50`，探针 `csrok=40`。若 c5 出现 WA，优先查 `RadiusCsrCut` 的逐轴裁剪边界。
3. **v2609 `rSafe`**：`r > 0.75·cs[d]` 时主动回退到 grid/cells（慢但正确）。
   判题三密度不触发；若判题 c3 出现 `r` 大于 `0.75h`，该格收益归零但不会 WA。
4. **体积**：324 648 B，距 386 000 B 余 61 352 B；即使再并一个小改动也不会顶到 390 KB。

## 7. 复现

```bash
python -X utf8 -B devlab_tmp/v2640/merge.py                     # 重新生成（可选）
python -X utf8 -B devlab_tmp/v2640/runsuite.py devlab_tmp/v2640-p1-merged.prestrip v2640-prestrip
python -X utf8 -B devlab_tmp/v2640/verify_c4.py devlab_tmp/v2640-p1-merged.prestrip v2640-prestrip
python -X utf8 -B devlab_tmp/v2640/probe_arms.py devlab_tmp/v2640-p1-merged.prestrip v2640-prestrip
python -X utf8 -B build/devlab9502.py sync devlab_tmp/v2640-p1-merged /workspace/p1_v2640
python -X utf8 -B build/devlab9502.py run "bash /workspace/run_9502/build.sh /workspace/p1_v2640 p1v2640" 3600
```

**未提交 cannjudge**（lead 统一控制，≥15 min 间距）。
