# v359-vsflag

> 血统 = `v358-gmask`。唯一变量：内层每查询一次的 `PipeBarrier<PIPE_ALL>()` → `SetFlag/WaitFlag<HardEvent::V_S>(0)`（逐字抄 v332 L647–648，真机 8/8）。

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
