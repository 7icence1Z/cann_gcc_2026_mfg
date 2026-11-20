> **v377b-x0cut2（未发炮；按 L1–L4 定律判决「不要发」）**：血统 = `v377-x0cut`。
> 唯一变量 = 把它已经过门禁的 `if (DD == 3)` 快路（一维 x0 预筛 + 压实）**逐句同构**扩到 `if (DD == 2)`。
> 机制、三道门禁、变异非空证明、体积税、以及**为什么不该发**（`R=1 ≪ L=30` ⇒ latency-bound，0.47–0.65×）
> 全部在 [`NOTES.md`](NOTES.md)。设计层的取代方案见 [`build/research/speed2/pack.md`](../../../build/research/speed2/pack.md)。
> md5 `433A42FE…F465BC67` / 108110 B / `crlf=0`。

> **v377-x0cut（未发炮）**：血统 = 第 161 炮 `v373-ntab`。唯一变量 = `RadiusGridScan` 的逐查询段
> 增加 `if (DD == 3)` 快路（一维 x0 预筛 + 压实，见 `NOTES.md` §1）。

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
