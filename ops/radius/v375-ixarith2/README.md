> **v374-vecidx（第 163 炮）**：血统 = `v373-ntab`（第 161 炮，8/8 Pass）。唯一变量 = 恒等表 `ixs` 由 `ntab` 次标量 `SetValue` 改为一条 `CreateVecIndex(ixs,(int32_t)0,ntab)`（**S 管道**原语）。目标格 = c1 / c7 / c2 的每核造表固定开销（预期 −4.3 / −5.5 / −7.8 µs）。详见 [NOTES.md](NOTES.md)。

> **v361-fp16grid（第 155 炮）**：血统 = `v360-lown`。唯一变量 = `RadiusGridScan` 增加编译期 `FP16` 参数，fp16 单批也走稠密臂（块载入换「半精度 DataCopy + Cast」，其余逐字不动）。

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
