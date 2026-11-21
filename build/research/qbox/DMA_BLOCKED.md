# AIC 侧 workspace 不可用 —— cube 线在平台上被这条路堵死（2026-11-21，零额度）

机器：devlab 真机（e9faa419b9be，910B3），工具链 CANN 9.2.1，判题同款 bisheng。
全部结论都有 `build rc=0 / install rc=0` 且只有**一个变量**（AIC 半侧那一条 DMA）。

## 1. 立起来的事实（AIC 半侧本身是好的）

| 探针 | AIC 半侧内容 | 结果 |
|---|---|---|
| `v451-aicnoop` | 空操作（只留 MIX 前导） | **PASS** `med=730.340 µs`（n=2048 m=20000 K=64） |
| `v453_s0a` | `DataCopy(L1 ← GM(x), 4 KB)` | **PASS** `med=727.340 µs` |
| `v456_s0f` | `DataCopy(L1 ← GM(out), 4 KB)` | **PASS** `med=730.200 µs` |

⇒ **MIX AIC 半侧可调度、可读 `x`/`out` 这两个 GM 参数。** 框架、`KERNEL_TASK_TYPE_DEFAULT`、
`GET_TILING_DATA_WITH_STRUCT`、MIX 分支写法全部脱罪。

## 2. 堵死的路：`workspace` 参数从 AIC 不可达

| 探针 | AIC 半侧访问方式 | ws 请求 | 结果 |
|---|---|---|---|
| `v453_s0b` | `GetUserWorkspace(workspace)` + 3 参 `DataCopy`，+16 KB | 1 MiB | RE `0x800000` / `fixp_error0 0x3000027` |
| `v454_s0c` | **裸 `workspace`** + 3 参 `DataCopy`，+16 KB | 1 MiB | RE 同上 |
| `v455_s0e` | 入口 `SetSysWorkspaceForce(workspace)` 再 `GetUserWorkspace` | 1 MiB | RE 同上（`0x300002b`） |
| `v459_off0` | 裸 `workspace` + 3 参 `DataCopy`，**偏移 0** | 1 MiB | RE 同上 |
| `v457_dump` | AIC 把 `(int64)workspace` 与 `GetUserWorkspace(workspace)` 标量写进 `out[0..3]` | 1 MiB / 2 MiB | 读回 **20616952414208**（≈`0x12BFFFFCC000`），两次**完全相同**；`GetUserWorkspace` 与之**相等** |

三条推论：

1. **不是偏移、不是对齐、不是 `GetUserWorkspace` 的 RESERVED 偏移、不是没调 `SetSysWorkspaceForce`** —— 五种写法同一个故障。
2. **这个指针不是我们申请的 buffer**：`wsSize` 从 1 MiB 改到 2 MiB（host 已 rebuild + reinstall），
   kernel 收到的值**一个 bit 都没变**。若它是 `user_ws` 或其末端，改大小必然移位。
3. 它是一个"看着像 GM 地址"的值，但 **MTE 从它读 4 KB 就 `0x800000`（invalid GM）**。
   同一个核读 `x`、读 `out` 都正常 ⇒ 不是 AIC 的 GM 窗、不是 MIX 调度、不是对齐。

⇒ **本 op 的 aclnn 流程里，`workspace` 形参不是一个可用的 GM 暂存区。**

## 3. 对 cube 线的判决

int8 三态 cube 的必经环节是 **AIV 算码 → GM → AIC 吃码**（跨核只能走 GM）。
`workspace` 不可用 ⇒ 唯一还能当暂存区的 GM 是 **`out`**（已验证可读写，`m*K*16 = 20.5 MB`），
但 `out` 同时是最终结果区 ⇒ 需要「AIV 码 → 跨核屏障 → AIC GEMM → 跨核屏障 → AIV 写结果」的严格相位，
每个 tile 两次跨核同步。c4/c5 需要几百个 tile ⇒ 屏障成本会把 3.4× 吃掉大半。

**结论：cube(3.4×) 这条路在本平台上，收益/风险比已经从"值"变成"赌"。
在拿到"存在可用 GM 暂存区"的证据之前，不再往 cube 上投时间。**

## 4. 复现清单（谁接手都能重跑）

- 探针源：`build/research/qbox/mk45{3,4,5,6,7,9}.py` → `build/devlab/v45X_*.cpp`
- 上传：`python -B build/devlab/push.py <local> <remote>`（7 000 B 分片）
- 机器侧：`r6_11_build.sh` → `r6_12_install.sh` → `r6_17_run.sh <reps> <K> <n> <m> <hits>`
  （`r6_17` 是本次新加的**带参**运行脚本；`r6_13` 的 shape 是写死的）
- 关键读数：`R0 i0:` 行（`m <= 2000` 时 harness 才会做对拍并打印逐槽值）+ `errstr` 的 `fixp_error0`。
