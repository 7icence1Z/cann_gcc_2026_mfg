# env1 —— 上机环境的用法（910B3/910C 3 h + A5 仿真 720 h）

> 用户 2026-11-18 22:5x：卡时 **910B3 / 910C 只有 3 h**，**CPU 仿真环境 720 h**。
> 结论先说：**3 h 不用于开发，720 h 才是主战场**；两者分工见 §1，第一棒已装好（§3）。

## §1 分工（按"哪种失败本地查不出来"排）

| 能力 | 720 h CPU（A5 仿真 / 鲲鹏） | 910B3 3 h | 本地（现状） |
|---|---|---|---|
| 真 ASC cmake 编译（`find_package(ASC)` + `npu_op_*` 宏） | ✅ | ✅ | ❌ |
| **整块 `out` 回读**（不是判题机那一个标量） | ✅（若 `tikicpulib`/仿真器在） | ✅ | ❌ **从来没拿到过** |
| host tiling 真运行（`q0=m*bid/bn`、`seg=bx>1`、tiling key） | ✅（faked context 或实跑） | ✅ | ❌ 一次都没跑过 |
| 多核输出归属（`v273` 的 64 B 缓存行） | ✅ 仿真多核 | ✅ | 只在自建模型里 |
| 32 B 写粒度 / `507035` 类崩溃 | ❌ 仿真不建模运行时崩溃 | ✅ **只有它有** | ❌ |
| 真实 µs（可外推到判题机） | ❌ | ⚠️ 机型不同，仅参考 | ❌ |

⇒ **3 h 只做上表里"只有它有"的那一行，以及最后一次"同二进制上真机"的确认。**
⇒ 一次上传 + 一次 build（约 10 min）+ 一次 aclnn 跑（约 2 min）+ 下载结果（约 1 min）≈ **15 min**，
   剩下 2 h 45 min 全是缓冲——**不要在卡时里改代码**，这是纪律。

## §2 为什么"每件事都要另找工具"这一步可以跳过：我们库里已经有上届的全自动上机闭环

| 文件 | 它已经做了什么 |
|---|---|
| [`tools/legacy-eigh/pack_upload.py`](../../tools/legacy-eigh/pack_upload.py) | 装配 → 静态门禁 → `upload/<tag>/upload.tar.gz` + `MANIFEST.txt`（含 md5 与要敲的命令） |
| [`tools/legacy-eigh/templates/remote_run.sh`](../../tools/legacy-eigh/templates/remote_run.sh) | 远端 6 件事：抓环境 → 逐变体 `cmake -S` → `cmake --build` → **查 `custom_opp_*.run`（编译成功的硬证据）** → 摘前 40 条 error → 跑 `harness/*.sh` → `tar czf result.tar.gz` |
| [`tools/legacy-eigh/analyze_result.py`](../../tools/legacy-eigh/analyze_result.py) | 五段解析：环境 / 逐变体裁决 / 失败详情 / harness / 下一步；专治"`build_rc=0` 但没有 `.run`"的伪成功 |

**关键事实（今晚核实）**：我们的 radius 包**本来就是 ASC cmake 工程**——
[`ops/radius/v218-wrapscan/CMakeLists.txt`](../../ops/radius/v218-wrapscan/CMakeLists.txt) 用 `find_package(ASC REQUIRED)` +
`npu_op_package/npu_op_code_gen/npu_op_library/npu_op_kernel_library`，全是 CANN 自带的 ASC cmake 宏
⇒ **只要 `set_env.sh` 生效，`cmake -S <包> -B build` 就能直接编**，不需要 msopgen 重新生成骨架。

## §3 第一棒（已就绪，纯 CPU 环境即可跑，零卡时）

产物：[`radius_env1.tar.gz`](radius_env1.tar.gz)，**24,888 B**，sha256 `f0e27cae6c39c76454f0af778877e675b1bd914dead369dca0d6f0035e521232`，
20 个条目，两个变体 8 个上传文件与仓库**逐字节一致**（`MANIFEST.txt` 记 md5）。

```bash
tar xzf radius_env1.tar.gz && cd radius_env1
bash remote_run.sh ascend910b        # 910C 试 ascend910_93
```

判读只看一行：**每个变体有没有产出 `custom_opp_*.run`**。附带自动 dump 生成的 `aclnn_*.h`
（第二棒写 driver 要它的真实签名，不猜）。

`logs/env.log` 的第 6 节会告诉我们这台机器有没有 `tools/simulator/` 与 `msopprof` ——
官方文档原话「**仿真模式：基于CPU模拟NPU行为，无需硬件**」⇒ 若在，**整块输出回读 + 多核归属**都能在 720 h 里做掉。

## §4 第二棒（等 env.log 回来才写，不提前猜）

1. `test_aclnn_radius.cpp`（仿 [`refs/ascendc-example-celu/.../test_aclnn_celu.cpp`](../../refs/ascendc-example-celu/submissions/sohnkee/examples/test_aclnn_celu.cpp)）：
   造我们指定的固定输入（8×2 / 3×2 + `ptr_x=[0,5,7,8]` / `ptr_y=[0,1,2,3]`，`r=7`、`K=4`），
   调生成的 aclnn 接口，**把整块 `out` 打印成 24 个 `int64`**。
2. 同一份输入跑 `v218`（已知过 TP1 的实现）与 `v278`（探针包）⇒ 与 `radius_ref.py` 的期望逐元素对；
   探针包的读数应当落在 `0.081 / 0.041 / 0.020 / 0`（本地已验证的四档）。
3. 若仿真器在：把这 178 条 `bx ≠ by` 用例（本地 43 条与题面参考不符）放进仿真批量跑，**多核归属第一次可测**。

## §5 两处**必须先说清**的限制

1. **仿真/真机跑的都是"我们自己的代码"，不是 golden** ⇒ **不能替代 ③**（向人问 golden 的固定输入输出）。
   这条别记混：拿到 24 个 `int64` 之后，只能回答"我们的 kernel 与我们的 oracle 一致吗"，不能回答"golden 会写什么"。
2. **910C 的编译单元**：`op_host/radius.cpp` 里写死 `.AddConfig("ascend910b")`；
   910C 的显式规格通常是 `ascend910_93` ⇒ 若 `-DASCEND_COMPUTE_UNIT=ascend910_93` 报不支持，
   需要一版双 config 的派生包（待第一棒的 `cmake.log` 确认，再改，不提前猜）。

## §6 复现

```
python -B build/env1/mk_env1.py      # 装配 tar（断言：逐字节、.sh 纯 LF、tar 内无绝对路径/反斜杠、md5 对仓库）
```
