# templates/custom_op —— 判题提交面骨架

这 4 个文件是**组织方模板原件**，不是我们写的。来源：上一届（电力专场）前三名提交包里的
`code/` 目录，三个队的这 4 个文件**逐字节完全相同**，说明它们直接抄自组织方给的模板。

| 文件 | 大小 | 要不要改 |
|---|---|---|
| `CMakeLists.txt` | 390 B | **不要改**。`set(package_name custom)`、`ASCEND_COMPUTE_UNIT ascend910b`、`add_subdirectory(op_host/op_kernel)` |
| `README.md` | 391 B | **不要改**。组织方的编译说明（见下） |
| `op_host/CMakeLists.txt` | 599 B | **不要改**。`file(GLOB host_src ./*.cpp)` ⇒ op_host 只能有 1 个 .cpp |
| `op_kernel/CMakeLists.txt` | 293 B | **不要改**。`npu_op_kernel_sources(ascendc_kernels KERNEL_DIR ./)` ⇒ kernel 目录整体收 |

## 组织方编译命令（README.md 原文）

```bash
source /path/to/cann/set_env.sh
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
```

## 一个提交包必须长这样

```
code/
├── CMakeLists.txt              ← 本目录（勿改）
├── README.md                   ← 本目录（勿改）
├── op_host/
│   ├── CMakeLists.txt          ← 本目录（勿改）
│   └── <opname>.cpp            ← 自己写：OpDef 注册 + InferShape/InferDataType + TilingFunc（workspace=0）
└── op_kernel/
    ├── CMakeLists.txt          ← 本目录（勿改）
    ├── <opname>.cpp            ← 自己写：kernel 主体
    ├── <opname>_tiling.h       ← 自己写：tiling 数据结构（**全包只允许 1 个 *_tiling.h**）
    └── tiling_key_<opname>.h   ← 自己写：ASCENDC_TPL_ARGS_DECL / ASCENDC_TPL_SEL
```

## 三条从上一届换来的硬知识

1. **判题机只上传 4 个源文件**：`op_kernel/*_tiling.h`(1) + `op_kernel/tiling_key_*.h`(1) + `op_host/*.cpp`(1) + `op_kernel/*.cpp`(1)。
   **任何第三个头文件（`.h`/`.inc`）都不会被上传** ⇒ 编译期 `No such file or directory`。
   本地能编译不算数，必须按这 4 个文件的集合重放一次 include 检查。
2. **算子名是全局的**：`npu_op_code_gen` 会按 OpDef 里注册的名字生成 `aclnn` 接口，判题框架按那个名字调。
   上届模板给的名字是 `linalg_eigh`（文件名、tiling 结构体、`OP_ADD` 类名、tiling_key 宏参数全部一致）。
   **本届的算子名必须从平台取 `custom_template` 核对**，不要自己起名。
3. **`workspace_bytes` 必须是 0**：host tiling 里 `context->GetWorkspaceSizes(1)[0] = 0`。
   线上框架把 workspace 的 `aclrtMalloc` 计入算子耗时，上届实测 **+920~1020 µs 惩罚**——对小用例是灭顶之灾。

## 一个"规范算子"该长什么样（另一套骨架，供对照）

`refs/ascendc-example-celu/` 是算子阶梯赛里的一个完整实现，把 host 侧拆成三个文件：

- `op_host/<op>_def.cpp` —— 只放 `OpDef` 注册（输入/输出/属性/`AICore()` 配置）
- `op_host/<op>_infershape.cpp` —— 只放 `InferShape` / `InferDataType`
- `op_host/<op>_tiling.cpp` —— 只放 tiling 计算
- `op_kernel/<op>.cpp` + `<op>.h` + `<op>_tiling_data.h` + `<op>_tiling_key.h`
- `examples/test_aclnn_<op>.cpp` —— 一个 aclnn 调用例程
- `tests/ut/` —— 带 tiling / infershape 的 UT 和真机数据比对脚本

**判题只给 1 个 `op_host/*.cpp`**，所以那三个文件必须合成一个（上届前三名就是全塞进一个 .cpp 里）。
写出代码前先读 Celu 的这三个文件，比自己拼 API 快得多。
