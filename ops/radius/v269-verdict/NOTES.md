# v269-verdict

用途：提交一份遵守公开题面的完整实现，再用同输入逐元素对拍来判别故障。不按用例号或猜测的 TP2 形状切换算法。作为对照，v268-gated 在线 TP1 Pass 38.281 µs、TP2 WA 0.61875；该分数无法观测实际执行核数。v267-onecorerep 的整包单核路线曾在 TP5 TLE。

## 实现和边界

沿用 v216 的独立 host 和批内搜索：FP16 先转 FP32，距离平方按 FP32 分步计算，含等号；以 `ptr_y` 落批，只扫对应的 `[ptr_x[b], ptr_x[b+1])`，按全局索引剔除自身，保留扫描序前 K，空槽填 `(-1,-1)`。正半径的平方即使下溢到 0，也继续比较；只在属性本身为 0 时直接填空。连续块包围盒仅在 FP32 距离下界大于半径平方时跳过整块，不改变扫描顺序。

输出仍为 int64 `[2, M*K]`、workspace 0。每行与基址都对齐时，按整查询组分核；其余情况按物理 64 B 缓存行划分两行，接缝行归核 0。被切开的查询允许重算，但每个槽只写一次、每条物理输出缓存行只属于一个核。每个实际写入的核最后刷新标量缓存。小任务保留单写者路径；单查询只能由少量核执行，后续大点的耗时仍要真机确认。

## 本地门禁与固定输入回放

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -B tools/pre_submit.py ops/radius/v269-verdict --base ops/radius/v216-blockbounds --entry-runner refs/radius-research/test_v210_statement.py
python -B refs/radius-research/test_v269_verdict.py
python -B refs/radius-research/test_v269_verdict.py --export build/v269-replay
python -B refs/radius-research/test_v269_verdict.py --compare seam path/to/device.out.txt
```

- S4 1074/1074；S6 唯一全等语义格 `closed-attr-global-scan`。与 v216 分别编译后 1074 组配置逐元素一致。每组覆盖 8 种 int64 输出基址对齐，分别运行真正的 host 回调与 kernel 入口（设备 API 用 CPU stub），验证完整输出、缓存行归属和边界哨兵。
- 另有 396 组闭式答案配置，覆盖两批、FP16/FP32、包含半径边界、行接缝、多核真实写入。固定输入可重导出；比较工具报告逐行错误数及首个错误的行、查询、邻居位置。
- `aligned`（M=40，K=4，FP32）用于同一输入比较旧包与新包的多核写回。旧包每查询 4 槽；基址 64 B 对齐时，1/20 块没有跨核共享行、40 块有共享行。若设备支持，可固定这三个块数；这个点云的搜索输出在旧包环绕和题面闭窗下应相同。
- `seam`（M=41，K=5，FP16）专测非整行边界，核数固定或用 host 实际选核。两个点云都用完整双行 int64 输出对拍。
- `semantics`（两批、M=2，K=3）单独用来核对公开语义。全局下标、禁止跨批时的 row1 为 `[0,1,-1,2,3,-1]`。请参考器返回同一份输入下的两行输出和实际输出 shape。

## 判决规则

1. 同输入下，旧包随核数变化而错、v269 与闭式答案一致：在该构造上复现了多核相关错误。这个结果还不能证明历史 TP2 只有这一种错误。
2. 同输入下，v269 单核和多核都同样错：优先比较设备的实际入参、输出 shape 和首个错槽；若设备结果符合公开参考，而官方参考明确不同，再记录可复现的契约差异。
3. 只拿到线上总精度：`1.0` 证明这次 TP2 通过；新的一次 WA 只证明该次输出不等于 golden。不能用单个小数给固定死区、随机种子或核数定案。`GetOutputShape(0)` 的校验只保证本包形状和步长自洽，不能代替框架对输出来源的说明。

## 上传文件快照

| 文件 | 字节 | MD5 |
|---|---:|---|
| `op_host/radius.cpp` | 5245 | `bf68a063e8c9a4ead2e20fe31d615ad9` |
| `op_kernel/radius.cpp` | 10989 | `778b04080007f992bf1d8ce8773fe476` |
| `op_kernel/radius_tiling.h` | 394 | `39a3a64e14d401f751cc7395b79cc5ca` |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` |

## §5 判题留档

提交 ID：`6afd71c585ad43bbe0e506b6`。2026-11-18 17:37:09（北京时间）。

- TP1 **WA**，precision **0.901875**，37.117 µs；TP2–TP8 均显示 **Skipped**。
- 平台存档的四份源码与上表快照逐字节一致。设备编译和执行已发生，但 TP1 正确性回归失败；本次对 TP2 没有读数。
- v202-faithful 的 TP1 曾 Pass。两包的单批搜索在题面合法输入上应等价，但它们的 FP16 读取、距离计算、host 形状回调、tiling 和缓存写回各有不同。现有结果无法归因到其中一项。本地驱动用 stub 模拟设备 API，不覆盖这些真机差异；不要原样复投。
