# v302-multibatch-dma

以 v301 为基线。新增普通多批路径，从每个核负责的连续查询区间生成两行索引，在同一块 4096 B UB 中分两行暂存，每行 256 槽。每次通过 `DataCopyPad` 精确复制实际字节数。S→MTE3 等待标量填完，MTE3→S 等两行拷贝完成再复用 UB。每个核搬出到两个互不重叠的区间，仍用 `M*K` 定义 row1 起点。单批保留原标量扫描和写回。

多批以半开区间定位真实批。无对应 x 批或已经落在查询批的合法跨度之外时填 `(-1,-1)`。防止负索引或超过 N 的 x 范围被访问。合法输入上沿用距离计算、全局剔除、批内升序和 first-K。每核工作中仅保留一个 tile，K 超过 tile 容量时持续搬出。

```text
python -B refs/radius-research/verify_v302_dma.py
python -B tools/pre_submit.py ops/radius/v302-multibatch-dma --base ops/radius/v301-pair-batch-gate --cell closed-attr-global-scan
```

本地 680 次入口输出完全等于 v301 和题面参考，其中 600 次多批 DMA，80 次单批标量。DMA 桩在 MTE3→S 等待之前延迟实际复制，检测复用过早、重复写、漏写、尾块与区外写入。S6 指定格零差，门禁 PASS。Kernel MD5 `71cc02b7e2d95ab438c66746b44f9b92`。其他三份上传源码与 v301 字节相同。桩没有模拟设备真实流水、缓存或耗时。

## 预登记

TP1 单批数学路径与 v301 相同。TP2 Pass 则记录后续用例。TP2 WA 表示这个多批入口和 DMA 写回的组合未通过，仍需结合下一轮证据定位。由于还更换了多批遍历实现，任何分差都不单独归因给 DMA。

## §5 判题留档

2026-11-19 17:39:41（北京时间），SID `6afec3dd85ad43bbe0129241`。TP1 Pass，50.424 µs。TP2 WA，precision `0.03749999999999998`，11.973 µs。TP3–TP8 显示 Skipped，四份判题归档均与本地源码一致。多批遍历同时开始校验 y 的真实跨度，缺失或越界的批会返回空，读数变化无法单独归因。
