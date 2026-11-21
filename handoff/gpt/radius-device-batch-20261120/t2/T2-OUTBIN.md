# T2 真机对拍：不用打开本机 Codex

这些是可直接给**已有真机测试器**的原始二进制输入，不是 ACL、PyTorch、Judge 提交包，也不提供设备启动器。Python 只负责生成数据、算参考输出和做对拍，不连 NPU、判题器或仓库。

## 准备

- 使用预生成的 `fixtures/`，或用 Python 3.8+ 重建：`python t2_fixtures.py generate fixtures`。不需要 pip。各目录的 `fixture.json` 有 dtype、shape、属性、byte count、SHA-256，根目录 `MANIFEST.json` 汇总。
- x/y 是小端 FP16 裸数据，按行连续；ptr_x/ptr_y 是小端 int64，每个向量只有两个元素。输出为小端 int64，按行连续的 `[2, M*K]`，不是交错的 `[E,2]`。属性全部 `D=2, M=2, r=0.5, ignore_same_index=false, Bx=By=1`，逐格 N/K 见表。
- 用既有的按 tiling 直接启动测试器，**有效 blockDim 必须是 1**，并且确实跑 GridScan。普通 op_host 对 M=2 通常会给 2 核，不能用普通框架调用的结果冒充此构造。若不能指定 1 核或不能验证地址相位，就先别把这一次当成裁决。
- 两行共用一块设备输出内存；让真正传给 kernel 的 `out` 指针满足要求的 `addr % 64`，不是 Host 地址，也不是只在导出文件前面加 32 字节。若测试器支持，在同一块足够大的 device allocation 中，以已有可控的指针对齐方式取目标相位；保留足够的前后 guard，读取完整 payload 并单独核查 guard。观察到的设备地址低位和实际 blockDim 一起记到日志。
- 各臂对拍前，测试器用同一种非输出哨兵填充 payload，并在等待设备完成后抓 OUTBIN。若设备无法稳定按指定相位运行，各臂记录为未判读，不能据此推断。
- 臂：v373 基线、v384 原版、64B-ISO（`patches/02-t2-64b-insurance.diff`）、32B 控制（在 ISO 上叠 `patches/03-t2-32b-local-only.diff`）。同一输入、相同地址相位、相同编译参数。32B/64B 之间只改变行宽常量；v384 与两者还差空槽 DMA，因此只用 v384 vs ISO 不能单独认定缓存混写。

对 N=4100，X 设备缓冲须另留至少 16 B 零填充，文件只含 16400 B 逻辑数据；最后一块的 FP16 搬运向上对齐到 32 B。不要改 N 或 ptr_x。

## 用例和读法

| 用例 | N / K | 实际输出地址 %64 | 结构与关注区 |
|---|---|---:|---|
| `phase32_adjacent` | 256 / 64 | 32 | q0 命中 61 个，先标量写槽 60；q1 命中 8 个，旧版/32B 控制随后 DMA 写槽 64 起，前四个槽落在同一条物理 64 B 行。q1 的 j=0..3，两行分别是相对物理 line 8、24。ISO 在这组保守回退标量。 |
| `phase0_three_tiles` | 4100 / 64 | 0 | q0 三个 N 块分别命中 3/1/4。旧版/32B 控制先标量写槽 0..3，再 DMA 写 4..7。优先查看 q0 的 j=4..7、row0 line 0、row1 line 16。另有 q1 一次 8 个命中，让 ISO 也实走 DMA。 |
| `phase0_dense` | 256 / 64 | 0 | 每个查询首 8 槽都命中，覆盖对齐的完整 DMA 行，应该与参考值一致。对照失败说明不能归因于半行混写一项。 |
| `phase0_large_k_empty` | 256 / 2052 | 0 | 合法空行，期望全 -1。旧 v384 canE 在一个仅 NB=2048 槽的 UB tensor 中准备 2052 槽。旧版可能 RE、WA 或表面通过后偶发；它不是 c3 的 K=64 解释。不要在共享真机跑旧版这一格；用基线/保险版核对全 -1 即可。 |

```bash
python t2_fixtures.py selftest
python t2_fixtures.py compare phase32_adjacent captured-out.raw --actual-phase 32
python t2_fixtures.py compare phase0_three_tiles captured-out.raw --actual-phase 0
```

`compare` 返回 0=逐元素/逐字节全等，1=内容不一致，2=尺寸/相位/oracle 校验失败。相对物理行计数以包含输出起点的行作为 line 0。不要求把整条 GPU/设备地址写进报告，只需低 6 bit。传给比较器的文件只放输出 tensor，不含 guard、长度头或文本。

**最低裁决：**如果 32B 在预告物理半行出现错，而 64B 的同形状、同相位和纯 DMA 对照稳定全等，支持写回混写机制在本机发生。若两个臂都错，回查输出格式、分核、路径、事件或 DMA 参数；若两臂都对，只能说明这些条件下没有复现，不能判定 c3 或其他芯片也安全。即使复现，也不能单凭合成数据把真 c3 的 2.15% 全归因于这一机制。此包不测性能，也不建议拿诊断臂去占用 Judge 提交。
