# 04 Radius：连续块包围盒剪枝

[v216-blockbounds](../../ops/radius/v216-blockbounds/) 的 Host、tiling 数据和 kernel 均从[公开题面](../../data/statements.md#L470)独立实现。平台模板提供构建文件与 dtype key。v210 仅用于外部逐元素对拍。

每个核仍按查询的真实批窗口和参考索引升序扫描。一个查询完整扫描后若尚未收满 K，且该参考批至少有 512 个点、本核还剩至少 4 个同批查询，就按索引把参考批分成至多 32 个连续块。各块记录每轴最小值和最大值。查询到盒子的 FP32 距离平方下界严格大于半径平方时，整块可跳过。保留块内仍逐点判断，命中时按原索引输出，收满马上退出。

包围盒的每轴距离不超过该块任一点的对应轴距离。平方及非负项求和保持这个下界关系，剪枝和逐点判断都采用同样的 FP32 分步顺序。等号保留。半径 0 直接填空，正半径平方下溢仍可匹配重合点。Host 按真实属性和形状生成 **32 字节独立 tiling 布局**，workspace 为 0。两行输出及基址都能按 64 字节对齐切分时启用多核，其他情形用单核标量写回。 [CANN TilingContext 接口](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/maintenref/basicdataapi/atlasopapi_07_00555.html)

## 本地验证（2026-11-17 23:06，北京时间）

```text
python tools/pre_submit.py ops/radius/v216-blockbounds --base ops/radius/template --entry-runner refs/radius-research/test_v210_statement.py
python refs/radius-research/test_v210_statement.py --kernel ops/radius/v216-blockbounds/op_kernel/radius.cpp --baseline ops/radius/v210-statement/op_kernel/radius.cpp
python refs/radius-research/test_v210_statement.py --kernel ops/radius/v216-blockbounds/op_kernel/radius.cpp --measure-bounds
```

S4 895/895，S6 唯一零差格为 `closed-attr-global-scan`。179 组输入 × 5 种选核 × 2 种输出地址，共 1,790 次 CPU 模拟。检查了 tiling 字段和偏移、缓存行单写者、输出越界、跨盒 first-K、半径临界、FP16 多批空批及正半径平方下溢。与 v210 分别编译并逐元素对拍，895 组配置零差。工作量计数只插在 CPU 临时测试源码里，上传源文件没有探针。

| 样例和选核方式 | 强制全扫的逐点判断 | 开启剪枝的逐点判断 | 额外建盒读点 |
|---|---:|---:|---:|
| 稀疏成簇，1024 参考点 / 320 查询，host 选核 | 295,200 | 44,320 | 40,960 |
| 同一场景，单核 | 295,200 | 4,384 | 1,024 |
| 稠密早停，host 选核 | 3,840 | 3,840 | 0 |
| FP16 多批散点，host 选核 | 41,320 | 41,320 | 0 |

包围盒按核和查询批建立。建盒读点及逐盒判断有成本，索引顺序高度交错时剪枝可能偏弱。包围盒数组最多占 768 字节局部存储（3D），实际栈布局、Ascend 编译和设备耗时待验证。该候选尚未提交，不在现有队列中。
