> **`v544-cvidx`（未发）**：血统 = `v511-f2cast`（判题机真跑过、现任纪录那一版，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`）。
> 唯一变量 = 两个向量门控臂里那两张块内字节偏移表的**构造方式**：`VEC_CH`(=1024) 次标量 `idx.SetValue(e, e*(DD*4))`
> → `ReinterpretCast<int32_t>()` + `CreateVecIndex` + int32 `Muls`（= `v326-vecgate` 真机 8/8 过的逐字形态）。
> 本包内核 md5 `2A691F21F115DBCCB699B8DCCA873DED`，`_suite_vec` 29/29 PASS，**无任何真机读数**。
> ⚠️ 可达性存疑：这两张表所在的门控臂在判题格上很可能不执行（见 NOTES §6）⇒ 预期判题增益 ≈ 0。详见 [NOTES.md](NOTES.md)。

# v544-cvidx

# 算子编译

安装 CANN Toolkit 9.0 或兼容版本及 CMake，然后执行：

```bash
source /path/to/cann/set_env.sh
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
```

编辑 op_host 和 op_kernel 下的源码。安装包生成在 build 目录中。
工程使用生成时指定的芯片型号；本工程提供编译流程。
