> **v427-onetab（第 177 炮，未发）**：血统 = 第 161 炮 `v373-ntab`（8/8 Pass）。唯一变量 = 两张标量表合成一张（删 `ixs` 恒等表，`GatherMask` 改吃字节偏移表 `ix`，取出时除以编译期常量 `DD*4`）。

# v427-onetab

> 血统 `v373-ntab`（内核 md5 `7CB9B829557423C8F0D011D845853ACA`）。
> 本包内核 md5 `35CE387A59479F93426C1C0E9642A84E`。详见 [NOTES.md](NOTES.md)。

# 算子编译

安装 CANN Toolkit 9.0 或兼容版本及 CMake，然后执行：

```bash
source /path/to/cann/set_env.sh
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
```

编辑 op_host 和 op_kernel 下的源码。安装包生成在 build 目录中。
工程使用生成时指定的芯片型号；本工程提供编译流程。
