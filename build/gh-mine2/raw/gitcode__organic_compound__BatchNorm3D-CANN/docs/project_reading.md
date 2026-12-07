# CANNJudge 工程结构阅读记录（project_reading.md）

> 阅读时间：2026-09-13。由 project-reader、tiling-reviewer、kernel-reviewer、spec-reader 并行只读分析汇总。

## 1. 实测环境

```text
用户：ma-user；架构：aarch64
CANN：8.5.2（/usr/local/Ascend/cann-8.5.2，注意：不存在 /usr/local/Ascend/ascend-toolkit 路径）
设备：Ascend 910B3 × 2（npu-smi 实测，双卡空闲）
工具：msopgen/msopst/mssanitizer/msdebug/msprof 全部可用；mskpp 可导入
平台参数（Ascend910B3.ini 实测）：AIV 核数 20，vector 核数 40，UB 192KB(196608B)，L2 192MB
UT faker 环境（tests/ut/common/tiling_context_faker.h）：coreNum=64，ubSize=256KB(262144)，tilingDataMaxSize=4096
→ 两套环境参数不一致，tiling 必须参数化（核数、UB 大小都从平台查询），UT 期望值按 faker 环境重算
```

## 2. 目录树

```text
/home/ma-user/work/sxm/BatchNorm3D/
├── code/                              # 工程本体（无 .git）
│   ├── CLAUDE.md                      # 项目指令（也是唯一题面规格来源）
│   ├── CMakeLists.txt / build.sh      # 构建（build.sh 固定 COMPUTE_UNIT=ascend910b）
│   ├── op_host/
│   │   ├── batch_norm3_d_def.cpp        # 算子注册【已实现，与题面一致】
│   │   ├── batch_norm3_d_infershape.cpp # shape 推导【模板 stub，靠巧合正确】
│   │   └── batch_norm3_d_tiling.cpp     # host tiling【纯占位】
│   ├── op_kernel/
│   │   ├── batch_norm3_d.cpp            # kernel 入口【已接通，按 schMode 分派 half/float】
│   │   ├── batch_norm3_d.h              # kernel 类【全部 TODO，核心工作量】
│   │   ├── batch_norm3_d_tiling_data.h  # TilingData【仅 3 个占位字段，需重设计】
│   │   └── batch_norm3_d_tiling_key.h   # TilingKey【schMode 0=fp16 / 1=fp32，可用】
│   ├── tests/ut/
│   │   ├── run.sh                       # UT 总入口（op_host UT → gen_data.py → kernel UT → compare_data.py）
│   │   ├── common/*（9 文件）           # faker/executor 框架【完整可用】
│   │   ├── op_host/test_batch_norm3_d_tiling.cpp  # 1 个用例，期望值绑定占位 tiling【须重写】
│   │   ├── op_host/test_op_host_main.cpp          # 框架
│   │   └── op_kernel/
│   │       ├── test_batch_norm3_d.cpp    # 1 个用例，硬编码全 1 数据【须参数化重写】
│   │       ├── batch_norm3_d_tiling.h   # kernel UT 的 tiling shim【框架，跟随结构体】
│   │       └── batch_norm3_d_data/
│   │           ├── gen_data.py          # numpy golden【数学正确，仅 1 组数据】【须参数化】
│   │           └── compare_data.py      # MERE/MARE 比对【可用，建议补绝对误差断言】
│   └── examples/test_aclnn_batch_norm3_d.cpp  # 上板 aclnn 示例（需先装包）
└── BatchNorm3D_problem_449_template.zip   # 已确认：仅空工程模板，无题面文件
```

无 `docs/`（本文件为首批产物）、无 `op_api/`（aclnn 由 autogen 生成）、无 infershape 测试文件。

> 补记（2026-09-13 实现阶段）：harness 依赖 nlohmann/json.hpp，本机 CANN 不含此头文件，已 vendor 到
> `tests/ut/common/nlohmann/json.hpp`；`op_host/CMakeLists.txt` 已补 `add_dependencies(UT_EXE, OP_HOST_SO)`。
> 详见 docs/debug_log.md。

## 3. 关键文件职责与现状

| 文件 | 现状 | 结论 |
|---|---|---|
| `op_host/batch_norm3_d_def.cpp` | x/y=fp16/fp32、scale/offset/save_mean/save_variance=fp32、FORMAT_ND、eps OPTIONAL 1e-5、AICore "ascend910b" | **与题面一致，不用改** |
| `op_host/batch_norm3_d_infershape.cpp` | `output[i]=input[i]`（模板生成），y←x、save_mean←scale、save_variance←offset 形状碰巧正确 | 语义错误+无校验，**必须改**：y=x.shape；save_mean/save_variance={C}；校验 rank=5、各维>0、scale/offset 长度=C |
| `op_host/batch_norm3_d_tiling.cpp` | totalNum=0, blockFactor=1, ubFactor=0, SetBlockDim(1)；未读 shape/eps；workspace=0 | **必须重写** |
| `op_kernel/batch_norm3_d_tiling_data.h` | 仅 totalNum/blockFactor/ubFactor 3 个 int64 | **必须重设计**（公共契约，牵动 host+2 份 UT） |
| `op_kernel/batch_norm3_d_tiling_key.h` + `.cpp` | schMode 0=fp16→half 实例，1=fp32→float 实例；bf16 分支是死代码 | 保持 1bit key，删 bf16 分支 |
| `op_kernel/batch_norm3_d.h` | Init 收了 6 个 GM_ADDR 但一个都没保存；5 个方法全 TODO | **核心实现处** |
| `tests/ut/op_host/test_batch_norm3_d_tiling.cpp` | 期望 key=1、data="0 1 0 "、workspace={0}、coreNum 64/UB 256KB | **随新 tiling 重算重写** |
| `tests/ut/op_kernel/test_batch_norm3_d.cpp` | 32 元素全 1 输入、key=1、只保证跑完，数值靠 compare_data.py | **参数化重写**（多 shape/dtype、从 bin 读输入） |
| `gen_data.py` | np.mean/np.var(axis=(0,2,3,4)) 有偏方差、fp32 统计、y cast 回 x dtype —— 与题面一致 | 逻辑正确，**扩成多用例生成器** |
| `compare_data.py` | fp32 2^-13、fp16 2^-10 相对误差双判据，分母 max(\|golden\|,1e-6) | 复用；补"方差 0 通道绝对误差"兜底断言 |

## 4. 测试现状与缺口

现有链路：`bash build.sh -u` → op_host tiling UT（1 例）→ gen_data.py（1 组全 1 数据）→ kernel UT（1 例，fp32）→ compare_data.py。

未覆盖（对照必测清单）：fp16 全链路（kernel UT 无 mode 0 路径）、中等/真实规模、C 不整除核数、非对齐尾块、scale/offset 非 1、极小 epsilon、多 shape 参数化；**无 infershape 测试**。现有唯一用例输入全 1（var 恒 0），只等价于验证 "y==offset"，验证力极弱。

环境注意：`tests/ut/run.sh` 默认 `ASCEND_HOME_PATH=/home/developer/Ascend/cann`（本机不存在），跑 UT 前必须先 source `/usr/local/Ascend/cann-8.5.2/set_env.sh`；`gen_data.py`/`compare_data.py` 顶层 import `ml_dtypes`（外部依赖，需确认已安装）。

## 5. 缺口清单（按严重度）

**S1 阻塞正确性：**
1. `op_kernel/batch_norm3_d.h` 无任何计算逻辑，GM 句柄只绑了 x/y。
2. TilingData + host tiling 必须整体重做（shape/S/eps/按 C 切核/UB 分块/尾块）。
3. 当前 SetBlockDim(1) + totalNum=0，即使 kernel 写好也处理 0 元素。

**S2 阻断有效验证：**
4. tiling UT 期望值随新 tiling 重算；需扩充多 shape/dtype 用例。
5. kernel UT + gen_data.py 需参数化重写（多 shape、fp16、非对齐、C 不整除核数）。
6. 缺 `tests/ut/op_host/test_batch_norm3_d_infershape.cpp`（faker 框架已就绪）。

**S3 工程/流程：**
7. `build.sh` 不支持 `--soc=`；def.cpp 只注册 910b（与顶层 CMake 默认三 SoC 不自洽）——baseline 阶段可不动。
8. docs/ 产物缺失（本文件为补课第一份）。
9. 无 op_api/ 目录（autogen 兜底），example 验证需先出包装。
10. 精度判据两套（题面 atol/rtol vs harness MERE/MARE），实现取更严口径。

## 6. 结论

工程是**完整的 CANNJudge 空模板**：注册层正确、框架（构建/UT harness）完整可用，但算子核心（infershape/tiling/kernel/测试）全部是占位，需要从零实现。第一步（correctness baseline）的工作范围 = S1+S2 全部条目。
