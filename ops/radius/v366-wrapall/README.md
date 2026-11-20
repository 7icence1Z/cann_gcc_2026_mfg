> **第 157 炮候选 `v364-wrapvec-half`**（血统 `v363-wrapvec`）：把 v363 的多批向量臂扩到 **fp16**
> （半精度 `DataCopy` + `Cast`，第 155 炮真机 8/8 证过的形态），路由去掉 `!FP16` ⇒ 目标 c8。详见 `NOTES.md`。

> **第 156 炮候选 `v363-wrapvec`**（血统 `v361-fp16grid`）：唯一变量 = 给**多批**（`a.seg`）fp32 格
> 加一条逐查询向量臂（`RadiusWrapScanVec`，1024 点/块、掩码字 LSB-first、`g ∈ [lo,hi)` 过滤），
> 目标是把 c2/c8（`t/tbest` 3.58 / 3.39）的纯标量逐点扫描换成 0.156 cycle/元素。详见 `NOTES.md`。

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
