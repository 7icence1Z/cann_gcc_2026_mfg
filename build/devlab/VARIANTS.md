# 真机工作区的变体隔离规矩（用户 2026-11-20 定）

> 原话：「**所有变体在真机 workspace 下建立单独文件夹，然后去做**」。
> 起因：多个 subagent 并发在 `/workspace/dsh/{builds,kernels,harness,logs}` 里写东西，
> 同一个 `install/vendors/customize/` 会被互相覆盖，`build_out/` 会串味，
> 而**症状恰恰是"结果和基线一模一样"——那是最危险的读数**（AGENTS §8 第 3 条）。
> ⇒ 从今往后**一个变体一个根目录，任何人不得写别人的目录**。

## 目录结构（强制）

```
/workspace/dsh/variants/<变体名>/
    src/        # 该变体自己的 4 个可上传文件（kernel / tiling.h / tiling_key / host）
    proj/       # msopgen 工程（gen 出来的，含 op_kernel、op_host、autogen）
    build_out/  # cmake 构建目录
    install/    # cmake --install 的产物（vendors/customize/...）
    logs/       # 本变体的所有日志
    README.md   # 这个变体是什么、唯一变量是哪一行、和谁比
```

`<变体名>` 用**本仓的包名**，例如 `v375-ixarith2`、`v376-writevec`。
**一个变体一个目录，不许复用、不许共用一个 `install/`。**

## 已有目录的处置

`/workspace/dsh/{bin,scripts,kernels,builds,harness,logs,notes}` 是**公共区**，保留但按下面规则用：

| 目录 | 谁能写 | 写什么 |
|---|---|---|
| `/workspace/dsh/bin` | 只读 | exec agent、`start_agent.sh` |
| `/workspace/dsh/scripts` | 任何人 | 运行脚本（会 gzip 回传，**脚本本身是无状态的一次性文件**） |
| `/workspace/dsh/kernels` | 任何人 | 单文件探针 kernel（编译验证用，不产生 install） |
| `/workspace/dsh/builds` | **已冻结** | 历史遗留的 `harness-*` 工程，不要再往里加新变体 |
| `/workspace/dsh/harness` | `devlab-harness` | 计时/跑测框架本体 |
| `/workspace/dsh/logs` | 任何人 | 公共日志；**变体自己的日志放 `variants/<名>/logs/`** |
| `/workspace/dsh/notes` | 任何人 | 结论草稿（最终结论仍要写回本仓 `build/devlab/notes/`） |

## 三条配套纪律

1. **标签唯一**：任何计时/对比输出的第一行必须打印 `VARIANT=<变体名> MD5=<kernel md5>`。
   没有这一行的读数**不认**。
2. **A/B 必须同一次运行**：基线也要拷成 `variants/<基线名>/` 的一份独立副本，
   在同一轮里跑，**不许拿几天前的台账当对手**（AGENTS §5 第 5 条）。
3. **装包必须装自己的**：`custom_opp_*.run` 装完会写 `~/Ascend/latest/vendors/customize`（或 `ASCEND_CUSTOM_OPP_PATH`）。
   多个变体先后装会互相覆盖 ⇒ **每跑完一个变体就重装一次它自己的包**，
   并在日志里记下 `md5sum` 库里 `libcust_opapi.so` 与 `libcust_opmaster_rt2.0.so` 的值。

## 免责：这不是"内存里跑一遍"

容器是**易失的**。`variants/` 里的东西会随容器消失。
⇒ **凡是结论、凡是能复用的脚本，一律回传本仓**（`build/devlab/`、`ops/radius/<包>/NOTES.md`）。
