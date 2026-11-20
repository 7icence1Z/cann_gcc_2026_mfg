> **`v380-tabmerge`（未发炮）**：血统 = 第 161 炮 `v373-ntab`（8/8 Pass 基线）。唯一变量 = `radius.cpp` 里
> 「两张索引表各跑一个 `for`」改成「一个 `for` 里两次 `SetValue`」，并删掉两圈之间那道 `PipeBarrier<PIPE_ALL>()`。
> 逐字 diff / 屏障无 hazard 的证明 / 门禁数字 见 [`NOTES.md`](NOTES.md)。
>
> **`v361-fp16grid`（第 155 炮）**：血统 = `v360-lown`。唯一变量 = `RadiusGridScan` 增加编译期 `FP16` 参数，fp16 单批也走稠密臂（块载入换「半精度 DataCopy + Cast」，其余逐字不动）。

# v360-lown

> 血统 = `v358-gmask`。唯一变量：稠密臂进臂门限 `n >= 2048` → `n >= 256`。

# v358-gmask

> 血统 = 第 152 炮 `v355-mkword-novec`（8/8 Pass）。唯一变量：压实改用 `GatherMask`（官方 265 行 L152–L157 形态）。

# 算子编译

安装 CANN Toolkit 9.0 或兼容版本及 CMake，然后执行：

```bash
source /path/to/cann/set_env.sh
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
```

编辑 op_host 和 op_kernel 下的源码。安装包生成在 build 目录中。
工程使用生成时指定的芯片型号；本工程提供编译流程。
