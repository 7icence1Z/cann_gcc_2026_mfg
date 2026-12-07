---
name: ascend-c-910b
description: >-
  Use when writing, debugging, or optimizing Ascend C custom operators (Host
  Tiling, AIV Vector / AIC Cube / MIX Kernel, Docker build, CPU & 910B1
  simulation, and CANNJudge benchmark/submit) targeting Ascend 910B with CANN
  9.0.0.
---

# Ascend C 910B 算子开发与提速规范 (CANN 9.0.0)

Docker 镜像：`quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel`。
详细接口与禁区查 [references/cann9-api-cheatsheet.md](./references/cann9-api-cheatsheet.md)，底层提速套路、模拟器四象限归因与边界清单查 [references/high-score-patterns.md](./references/high-score-patterns.md)。

## 1. 910B (`dav-c220`, `__NPU_ARCH__ == 2201`) 关键硬件数字

- **核数与 UB**：通过 `PlatformAscendC` 动态查询 `GetCoreNumAiv/Aic()` 和 `UB`（192 KB，预留 24–32 KB）。**`SetBlockDim` 严禁超物理核数**（CANNJudge 910B 真机实测单波上限为 **20 AIV**，`22c` 即触发二波慢 `+0.5~0.8 ms`，`32c+` 慢 `+2.4~3.2 ms`）。
- **对齐尺度**：`DataCopy` **32B**；Vector 运算池起始 **256B**；避免多核共写同一条 **512B** L2 Cache Line；192 KB UB 为 48-Bank（Bank Group 周期 **512B**，全周期 **1536B**，六相位错开写法见 `high-score-patterns.md` 第 2 节）。

## 2. 真机 0 分红线

1. **防 API 幻觉**：接口先查 `cann9-api-cheatsheet.md` 或 `grep` 容器 `/usr/local/Ascend/cann-9.0.0/x86_64-linux/include/`；`3510/5102` 专属接口（`SinCos`/`Hypot`/`Sort`/`simt_api` 等）在 910B 不可用；模拟器 `--soc-version` 必须传 `Ascend910B1`。
2. **D-Cache 一致性**：`SyncAll` 后标量读共享 GM，或混用 `MTE3` 写与标量读同一 GM 时，必须调 `DataCacheCleanAndInvalid`（或 `dcci`）。
3. **原子复位**：`SetAtomicAdd/Min/Max<T>()` 前确保目标 GM 已初始化，搬出后立即 `SetAtomicNone()`。
4. **同步与尾块**：`SetFlag`/`WaitFlag` 全分支 1:1 成对；热循环禁用 `PipeBarrier<PIPE_ALL>()`；非 32B 对齐写出用 `DataCopyPad` 或 `copy_ubuf_to_gm_align_b32`。
5. **隐藏集泛化**：严禁针对公开 Shape 写死上界，所有 `TilingKey` 特化必须保留通用大 Shape + 非对齐保底路径。

## 3. 常用命令

首次使用需配置个人 `CANNJUDGE_AUTH`（将本 skill 目录的 [.env.example](./.env.example) 复制为 `.env` 并填入，详见 [README.md](./README.md)；无 `uv` 时可直接用 `python` 运行）。

```powershell
# 查看单题逐 Case 耗时与全站 tbest
uv run python .agents/skills/ascend-c-910b/scripts/cannjudge_cli.py board --problem <id_or_name>

# 提交并轮询真机逐 Case 耗时（自带文件/多余.cpp/路径校验）
uv run python .agents/skills/ascend-c-910b/scripts/cannjudge_cli.py submit <problem_dir>

# 按需：源码热路径 + ELF 审计 / 910B1 模拟器指令周期占比
uv run python .agents/skills/ascend-c-910b/scripts/kernel_audit.py <problem_dir>
uv run python .agents/skills/ascend-c-910b/scripts/kernel_audit.py <problem_dir> --sim-cmd "<aclnn_runner_cmd>"
```

## 4. 刷分闭环

- **跨会话接续（单文件极简状态）**：若题目根目录有 `bench_log.md`，开工先读其顶部状态头（`TilingKey` 路径地图 / 当前最佳耗时 / 已证伪的死路），只读目标路径 `.h` 直接改；有明确有效或证伪结论时增量更新几行即可，绝不另建多份状态/CSV 文件。
- **有提升就提交测**：不管配额、不设人为熔断。Docker 编译 `.run` 成功 + 本地 `tikicpulib` CPU 仿真过边界测试后，觉得有提速就**直接 `submit` 上真机测耗时**，快了留、慢了撤。
- **Small / Large 分化直接分档**：不要二选一妥协，用 `ASCENDC_TPL` / `TilingKey` 合并各档最优路径并留通用保底档。
- **拆 `.h` 规则**：单文件超 ~400 行按策略拆平铺 `.h`（只拆 `.h` 不增 `.cpp`、不建子目录、禁用 `.hpp`、不动原有 `*_tiling.h` / `tiling_key_*.h`、新建 `<= 20` 个，详见 `high-score-patterns.md` 第 3.2 节）。
- **按需排障**：线上 0 分、精度异常或瓶颈不明时，再跑 `kernel_audit.py` 或 910B1 模拟器定位原因。
