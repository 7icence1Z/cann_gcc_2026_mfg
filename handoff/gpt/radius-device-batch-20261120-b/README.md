# Radius · 23:30 真机批次（第二批，零判题预筛）

所有臂独立，不叠加。本批无 910B3 编译、无真机 OUTBIN、无判题 SID；不把 CPU 通过当硬件通过。不要从这里直接发判题。

1. **提速候选 B：final-group row0 sink。** 基线 v373，只换 GridScan 第一行写回后端，K≥64。第二行原标量流程不变；只 DMA 回写本核拥有的物理完整 64 B 行，边缘仍标量。先真机 fp32/fp16 完整 OUTBIN 与 canaries，相同固定输入、地址相位和 blockDim，确认正例 ≥90% row0 覆盖，再同锁交错 5 轮。两个大负载均稳定快 ≥10% 才继续（只说明机制到门槛，不等于值得平台提交）；<5% 或 <4 µs 则关这条方案。见 [上机顺序](row0/RUN_2330.zh.md)。CPU 常规 29/29、另 9/9 非对称两行归属、368 个布局所有权模型。
2. **独立原语诊断：单前缀位图的 int32 Sub。** 只检查同二进制内 GE+LE+And 与嵌套 LE 掩码 Sub 的 bits/升序压实是否一致；不计时、不发判题。单独用已分配设备，按 [专用说明](bitmap-sub/README.md) 核对，目标执行未验证。不与 B 同一变体。
3. **v392 预审用例：不是新变体。** #177/#178 按口述的 D=3,K≥64 门控不涵盖历史普查的 c4 (D=2)。首块截断仍 Pass 只说明后续块不影响输出，不意味着 n≤2048。scan-evidence/trace_examples.py 用精确 0/2 坐标构造反例，附 1565→400/200 µs 的乐观扫描占比下界；不据此反解用例。另有 scan-evidence/check_v392_directed.py，对自己的候选执行定向 CPU 对拍。

构造独立 A/B 副本（输出目录必须是仓库外、且尚不存在）：

    python -B prepare_row0.py /path/to/ops/radius/v373-ntab /tmp/radius-dot-row0

Windows 同样用 Python，第二个路径换成新的仓库外绝对路径。脚本先将基线内核 CRLF 归一化，仅在字节匹配 v373 MD5 后创建复制品；不会修改原仓库。B 的唯一变更为 op_kernel/radius.cpp。按现有 DevLab 规程各用独立安装目录，先跑门禁，再做目标编译、实际调度与计时。

v392 若要上机，先在仓库根（或等效路径）运行：

    python -B scan-evidence/check_v392_directed.py /path/to/v392/op_kernel/radius.cpp /path/to/04_sandbox

这套门禁以 v373 通过 48/48 自检，故意截断第二块的负对照已被检出。不表示已拿到或验证 v392 源码。第 64 个命中跨 j=127/128、首块末尾才满、n=2049 必须回退都要纳入后续真机对照。
