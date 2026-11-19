# Radius 第 112 次提交及后续验证

2026-11-19 16:46:12（北京时间），`v210-statement` 提交 `6afeb75485ad43bbe0f82aa8`。TP1 为 WA，precision `0.9360416666666667`，43.247 µs。TP2–TP8 显示 Skipped。官方归档的四个上传源文件全部与本地逐字节相同。此前同一份源码通过完整入口门禁 1074/1074，语义矩阵唯一零差格为 `closed-attr-global-scan`。 [包内留档](../../ops/radius/v210-statement/NOTES.md) · [逐次记录](../../build/overnight/FIRE_1119.md)

## 这次结果改变了什么

1. v210 的新编译路径实际返回了 TP1 数值判分。此前“TP1 构造性安全”的判断把同一单批邻居规则当成了真机逐元素等价。v210 和已过 TP1 的 v273 还存在 Host 形状回调、FP16 转换、距离计算、分区与 DCache 指令等差异。当前返回没有首错或中间值，无法把 6.3958% 的失配定位到其中一项。
2. TP2 的 Skipped 行没有有效精度和耗时。本次不改变历史 TP2 判定，也不支持把闭窗、缓存或输出描述中的任何一项单独判死。
3. 下一次先保住能打开 TP2 的设备路径。从 v273 出发，只变更找不到 K 时的 Host 处理。v273 的 `Bx=1,By>1` 分歧另有本地反例，继续留作独立问题。 [原 Host 回放](tp2-host-search-1119.md)

## 下一候选 v299

固定合成点云 `N=12,M=4,D=2`，调用方独立提供 `[2,12]`。只隐藏 K 属性，旧 v273 仍返回成功，但实际交给 kernel 的 K 是 32，第二行起始从应有的 12 变为 128。为防止在不匹配的缓冲区上执行，旧错误 tiling 只读出字段。v299 从两行的紧凑 ND 描述恢复 K=3，按 1、3、40 块和 Host 选核各跑一次，完整双行输出与独立参考相同。另验证零宽度 K=0，以及不可整除与超上限时的 Host 处理。 [自检脚本](verify_v299_output_k.py)

正常属性下 488 次完整入口执行与 v273 逐元素相同。设备译码、距离、写回、搜索、tiling ABI 和核数策略沿用 v273。CANN 的 tiling API 可取得输出描述，比赛端是否在缺 K 时独立提供具体宽度尚未验证。此构造只覆盖紧凑 ND，不能恢复 stride、识别错误的 M 或修复 ptr。 [候选与预登记](../../ops/radius/v299-output-k-fallback/NOTES.md) · [CANN GetOutputShape](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/maintenref/basicdataapi/atlasopapi_07_00232.html)

提交前把恢复分支限于多批输入。单批缺失 K 的 8 次 FP32/FP16 完整入口对拍与 v273 及独立参考一致。两个单批异常描述控制也得到与 v273 相同的 tiling 字段，因此单批输入继续使用已知的设备路径。 [历史 TP1 批数记录](../../ops/radius/v215-bxby/NOTES.md)

## v299 平台结果

2026-11-19 16:56:36（北京时间），TP1 Pass，65.111 µs。TP2 WA，precision `0.18125000000000002`，11.000 µs。四份判题归档源码均核对一致。到台账显示精度，v299 与 v273 的 TP2 都是 `0.18125`。相同标量可以来自同一条 Host 路径，也可以来自产生相同匹配数的不同输出。结论限于这次修复未让 TP2 通过，隐藏输入是否缺 K 仍未观测。 [提交记录](../../ops/radius/v299-output-k-fallback/NOTES.md)
