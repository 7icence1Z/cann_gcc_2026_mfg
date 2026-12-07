# INDEX：仓库 → 文件 → 一句话

> 路径相对 `build/gh-mine2/raw/<platform>__<owner>__<repo>/`。抓取日期 2026-11-25。

## gitcode__weixin_70386148__Ascend-c-test-rmsnorm（https://gitcode.com/weixin_70386148/Ascend-c-test-rmsnorm）
| 文件 | 一句话 |
|---|---|
| `API错误深度分析/七语言API错误深度复盘与根因分析.md` | **本批最重要单篇**：约 60 起问题的分语言清单（现象/难发现点/根因/归属）+ 五层根因模型（L1 硬件执行模型 … L5 方法学）。 |
| `Ascend-C-Basic/3-开发体验报告/AscendC-Basic开发体验报告.md` | 与我们同族（TPipe/TQue+Cast/ReduceSum/Muls）的 12 h 实录：6 个 bug（1 编译期 + 5 静默）、scalar_ratio 0.387、换向量归约后 101% 反超。 |
| `Ascend-C-Basic/3-开发体验报告/DEVLOG.md` | 逐问题定位过程（含 kernel printf 打物理地址实锤缓冲区同址）。 |
| `AscendC-TensorAPI/3-开发体验报告/AscendC-TensorAPI开发体验报告.md` | 头文件混链（`-iquote` 三行找 1.5 h）、cast+pack 配对表误导、MTE3 基址 4 mod 32 静默死亡。 |
| `AscendC-TensorAPI/1-源代码/DEVLOG.md` | TensorAPI 轮开发日志。 |
| `CATLASS-CPP/3-开发体验报告/CATLASS-CPP开发体验报告.md` | `repeatTime` 8 bit 截断（256→0，乘法变 no-op）+ 同 dtype cast 取整等 4 个新静默变体。 |
| `CATLASS-DSL/3-开发体验报告/CATLASS-DSL开发体验报告.md`、`CATLASS-DSL/1-源代码/DEVLOG.md` | flag 在 `scf.if` 内被无条件双执行的编译器 bug。 |
| `CANNBot-DSL/3-开发体验报告/CANNBot-DSL开发体验报告.md` | `math.ceil` 不被常量折叠导致报错与根因脱节。 |
| `PyPTO/3-开发体验报告/PyPTO开发体验报告.md`、`PyPTO/1-源代码/DEVLOG.md` | 私有 runtime 对 msprof 不可见（两工具读数差 1.55 倍）、同 dtype cast 取整。 |
| `Triton-Ascend/3-开发体验报告/Triton-Ascend开发体验报告.md` | "坑最少、坑都有提示"：num_warps 默认公式差 2.3 倍、跨进程时长双峰 ±30%、host 计时 97% 是开销。 |
| `横向对比综合报告/README.md`、`comparison_data.json`、`GE图模式验证结论.md` | 七语言六维评分与冻结口径数据。 |
| `各语言算子开发与调用指南.md` | 七种语言的构建/调用 runbook（41 KB）。 |

## gitcode__organic_compound__BatchNorm3D-CANN（https://gitcode.com/organic_compound/BatchNorm3D-CANN）
| 文件 | 一句话 |
|---|---|
| `CLAUDE.md` | 主控 agent 指令：先读题后改码、先正确性后性能、6 个 subagent 角色、"不要让多个 agent 同时修改同一个文件"。 |
| `docs/debug_log.md` | **13 条真机/编译缺陷**：`SetValue` 直写 GM 不落盘、Cast repeat 按 dst 64 元素、`InitBuffer` 溢出零报错、bisheng clang 与 tikicpulib 不兼容。 |
| `docs/optimization_log.md`、`docs/perf_baseline.md` | 优化记录与性能基线（含每轮改了什么/为什么）。 |
| `docs/correctness_baseline.md`、`docs/spec.md`、`docs/implementation_plan.md` | 正确性基线、题面规格、实现计划。 |
| `.claude/agents/{kernel-reviewer,profiler,project-reader,spec-reader,test-runner,tiling-reviewer}.md` | 6 个 subagent 的职责卡（单一职责、不并行改同一文件）。 |
| `op_host/`、`op_kernel/`、`tests/ut/` | BatchNorm3D 全套实现与 UT（含 nlohmann vendor、`add_dependencies(UT_EXE OP_HOST_SO)` 修复）。 |

## gitcode__qq_41667743__AscendCKernelBench（https://gitcode.com/qq_41667743/AscendCKernelBench）
| 文件 | 一句话 |
|---|---|
| `README_anti_hack.md` | **反作弊 4 层**（解析/接口校验/AST 静态检查/TorchFunctionMode 运行时拦截）+ 设备 kernel 黑名单（未实现）+ prompt 加固。 |
| `README.md` | 判题流程全文：`try_kernel` 硬门槛、`failure_stage` 五分类、`--device-iterations` 默认 10、失败反馈回灌 wiki。 |
| `prompts/ascendc_new_model_*.py`（6 个算子） | AscendC kernel 生成的 few-shot prompt 模板（含项目 JSON/host tiling/kernel 六段结构）。 |
| `prompts/progress_template.md` | 每轮 `try #N` 复盘模板（做了什么/查了什么/反思），"不允许连续两轮以上都'本轮无 wiki 查询'"。 |
| `evaluation.py`、`eval_single_runner.py`、`utils/`（未全镜像） | 编译→正确性（atol/rtol 1e-4）→性能（5 correctness trial / 100 perf trial / 3 warmup）流水线。 |
| `dataset.py`、`reference/`（900+ 行/数十算子） | 任务定义与 PyTorch 参考实现。 |

## github__KuaaMU__ascend-operator-tackling（https://github.com/KuaaMU/ascend-operator-tackling）
| 文件 | 一句话 |
|---|---|
| `skills/ascend-operator-tackling/SKILL.md` | L0 五条第一性原理（证据优先、口径唯一、归因先于修改、泛化先于特例、失败要有价格）+ L1 决策框架 + L2 循环骨架。 |
| `references/profiles/ascend-cann.md` | **7 层优化顺序** + 算子专属失败家族（Floor 忽略 / Raw primitive 当完整路径 / **内容型 shortcut** / 状态污染 / 并行神话）。 |
| `references/failure-patterns.md` | 8 个通用失败家族（基线失效、摘要覆盖事实、参数扫描代替归因、特例堆积…）。 |
| `references/gates.md` | 三道二元门禁：正确性门 / 性能门（含"常见偷换"清单）/ 交付门。 |
| `references/loop.md`、`references/evidence.md`、`references/hard-set.md`、`references/multi-agent.md`、`references/efficiency.md`、`references/state-files.md`、`references/decision-priority.md`、`references/file-hygiene.md`、`references/examples.md`、`references/hard-set.md` | 自主循环、证据层级与 provenance、困难集、赛马纪律、效率复盘、状态文件、文件财政纪律。 |
| `assets/mission/*.md`、`scripts/*.py` | 任务模板（STATE/TRUTH/PLAN/CANDIDATES/HARD-SET…）与脚手架（`init_mission.py`/`mission_lint.py`/`new_candidate.py`）。 |

## github__ShwStone__Ascend-S7（https://github.com/ShwStone/Ascend-S7）
| 文件 | 一句话 |
|---|---|
| `README.md` | S7 赛季五题前 10 的复盘：手动 double buffer（`SetFlag/WaitFlag` 手算 buffer 地址）、Fmax 广播枚举顺序、**"为了一个数读 32B 仍比标量快"**。 |
| `PdistGrad/`、`Softplus/`、`Trace/`（`op_host` + `op_kernel`） | 三个算子的完整实现（含 `Gather` 把 32B 抓成连续、`ReduceSum` 收尾）。 |

## github__ShwStone__Ascend-Champion-2（https://github.com/ShwStone/Ascend-Champion-2）
| 文件 | 一句话 |
|---|---|
| `README.md` | 第二届年度冠军（isnan 第三、erfinv 第二、总榜第一）：`CompareScalar`+`Select` 无分支、`PipeBarrier<PIPE_V>` 纪律、40 核映射 20 核降总线竞争。 |
| `Erfinv_zip/`、`IsNan_zip/` | 两题完整 op_host/op_kernel。 |

## github__sunkafei__ascend-operator-challenge-final（https://github.com/sunkafei/ascend-operator-challenge-final）
| 文件 | 一句话 |
|---|---|
| `Gcd/op_host/gcd.cpp`、`Gcd/op_kernel/gcd.cpp`、`Gcd/op_host/gcd_tiling.h` | 2024 决赛 Gcd 算子的四文件结构（与 CANNJudge 上传面同构）。 |
| `Gcd/cmake/**`、`Gcd/build.sh`、`Gcd/scripts/install.sh` | 官方算子工程骨架与构建脚本。 |
| `Case/test_op.py`、`Case/run.sh`、`Case/get_time.py` | aclnn 调用与计时例程。 |

## github__linnlh__ascendc-2024-final（https://github.com/linnlh/ascendc-2024-final）
| 文件 | 一句话 |
|---|---|
| `README.md` | 373 B，仅项目说明。 |
| `submit.sh` | 448 B，提交脚本（4 文件打包形态可对照）。 |

## github__Leon210111__10th-CICIEC-Fantawild-Ascend（https://github.com/Leon210111/10th-CICIEC-Fantawild-Ascend）
| 文件 | 一句话 |
|---|---|
| `mmhuman3d/CLAUDE.md`、`rtmpose/CLAUDE.md`、`sherpa_onnx/claude.md` | 三份 CLAUDE.md，但都是 310B（Orange Pi AIpro）推理部署的工程指令，**不含**算子开发/AI 协作协议。 |
| `rtmpose/work_flow.md`、`rtmpose/histroy_message.md`、`rtmpose/ATC_CONVERSION_GUIDE.md` | 310B 上 ONNX→OM 转换与部署流程（与本项目判分无关）。 |
