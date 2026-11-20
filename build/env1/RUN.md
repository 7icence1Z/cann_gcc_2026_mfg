# `radius_env1` —— 上机第一棒：环境体检 + 真 ASC 编译门禁

**这一包只回答两个问题**，不跑数值、不碰判题机、**不需要 NPU**：

1. 这台机器上的 CANN 够不够编我们的包（`ASCConfig.cmake`、`ccec`、`tools/simulator`、`tikicpulib` 在不在、版本是多少）。
2. 我们的 8 个上传文件**在真工具链下能不能编过**，硬证据是产出 `custom_opp_*.run`。

## 0. 用哪台实例（别弄反）

| | 机器 | 烧什么 | 第一棒 |
|---|---|---|---|
| **CPU 实例** `DevEnvC_cpu90` | ARM 16vCPU / 32GiB，镜像 `py3.11-a5-arm-*` | 720 **核时**（注意：不是墙钟小时；16 vCPU 满载 ≈ 45 墙钟小时） | ✅ **用这台** |
| NPU 实例 `DevEnvC_MKwfh` | ASCEND 1×NPU 910B3 / 16vCPU / 32GiB，镜像 `cann_9_0_0-py3.11-a2-arm-*` | 卡时（你只剩 3 h） | ❌ 第一棒别碰 |

**为什么先 CPU**：第一棒全是 CPU 侧工作（cmake + 编 kernel）。若 CPU 镜像里没有 ASC cmake（`py3.11-a5-arm` 与 `cann_9_0_0-py3.11-a2-arm` 是两套镜像，**不保证都有**），
`logs/env.log` 会直接告诉我们，那时再决定要不要动用 3 h 卡时 —— **先便宜的问，再贵的问**。

## 1. 上传（WebIDE，不是 ssh）

实例起来后：卡片「连接」→ 弹窗第一项「Web IDE」→ 新窗口
`https://dev.gitcode.com/devdesktop/webide/instance/<id>?folder=/mnt/workspace`。
在左侧文件树里对 `/mnt/workspace` **右键上传**（或直接把 tar.gz 拖进去）。

> 连之前**先关代理**（官方手册 §4.2 Q1）。`10.205.x.x:9300` 是内网地址，外面连不上。

## 2. 跑（手粘一行，别自动化）

WebIDE 终端里粘贴这一行（**一整行**，可直接复制）：

```bash
cd /mnt/workspace && tar xzf radius_env1.tar.gz && source /home/developer/Ascend/ascend-toolkit/set_env.sh && bash radius_env1/remote_run.sh ascend910b > radius_env1/run.log 2>&1; echo "RC=$?"; cat radius_env1/logs/build.summary
```

- 大约 2–5 分钟。`build.summary` 最后会打印出来，**这就是结论**。
- ⚠️ **终端批量输入不可靠**（上届 CDP 注入只有头 3 次成功，之后 Enter 不提交）⇒ 这一段**必须你手动粘**。

## 3. 取回

文件树上对 `radius_env1/result.tar.gz` **右键 Download**（几十 KB）。
下载不下来就只下这三个也行：`radius_env1/logs/env.log`、`radius_env1/logs/build.summary`、`radius_env1/logs/<变体>.build.log`。

## 4. 关机

页面「关机」→ 弹窗再确认 → 核对 overview 的 `running_instance_count = 0`。
**开机即扣、关机不扣**；单卡空闲 30 分钟会自动关，但别依赖它（有 PROCESSING 卡死仍计费 +7 核时的先例）。

## 我会从里面读什么

| 文件 | 我读它判什么 |
|---|---|
| `logs/env.log` | 架构 / 镜像号 / `set_env` 找到没 / `ASCEND_HOME_PATH` / `cmake` / `npu-smi` |
| `logs/env_dump.log` | `ASCConfig.cmake` 在不在、`npu_op_*.cmake` 在不在、`tikicpulib.h`、`tools/simulator`、`msopprof`、python/gtest |
| `logs/build.summary` | 每个变体 `cmake_rc`、`build_rc`、**有没有 `custom_opp_*.run`**、前 40 条 error |
| `outputs/*.aclnn_*.h` | 自动生成的 aclnn 接口真实签名（第二棒写 driver 要用它，不猜） |

## 判读口径（提前写死，免得到时候改口）

- **有 `.run`** ⇒ 真工具链下编译通过，host tiling / tiling key / kernel 至少编译期自洽。
- **`cmake_rc != 0`** ⇒ 大概率 ASC cmake 宏找不到（镜像问题）或 CANN 版本接口变更，看 `*.cmake.log`。
- **`build_rc != 0` 但无 error 行** ⇒ 子进程被杀（内存/超时），看日志尾巴。
- **有 `.run` 但没 dump 到 aclnn 头** ⇒ 正常，换个目录找；第二棒从 `.run` 里翻。

## 已知适配点（先看这里，别当 bug）

1. **`-DASCEND_COMPUTE_UNIT` 是 no-op**：我们的根 `CMakeLists.txt` 里 `set(ASCEND_COMPUTE_UNIT ascend910b)` 会覆盖它。
   910B3 正好是 `ascend910b` ⇒ 无影响；**要用 910C（`ascend910_93`）就得先改包**，不是改命令行。
2. **不需要 `project.toml`/`msopgen`**：三层 `CMakeLists.txt` 是判题平台原样的构建骨架，宏全部来自 CANN 自带 ASC cmake。
3. **`workspace_bytes` 必须 0**：本包 host 里就是 0，别在这一层动它。

## 这一包**不**做的事

- 不跑数值：固定输入的整块回放是**第二棒**，它要先有 `.run` 与 aclnn 真实签名。
- 不碰判题机、不花提交额度、不需要 NPU 卡时。
- 不改语义：两个变体 8 个文件与仓库逐字节一致（`MANIFEST.txt` 记 md5），
  `v218-wrapscan` = 已知过 TP1 的实现，`v278-portfolio` = 明天要发的探针包。
