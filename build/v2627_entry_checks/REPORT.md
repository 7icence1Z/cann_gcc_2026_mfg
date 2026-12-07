# v2627 实际完整入口 CPU 门禁

执行：`python -B build/v2627_entry_gate.py`。

## 保留的实际代码

从各自算子源文件开头读取，只移除三个include行，并截去末尾`__global__ radius`包装。`RadiusCoreArgs`、距离函数、扫描函数、`KernelRadius::Init`、`SetTiling`、`Process`整段均保留。脚本断言自`template <class DT_X> class KernelRadius`起到包装前的源码逐字一致，未硬编码SetTiling或替代分区逻辑。tiling结构体也读取包内原头文件。

最小shim仅将`__gm__/__aicore__`设为空、定义`GM_ADDR=uint8_t*`，并提供带计数的`GetBlockIdx/GetBlockNum`。g++使用`-ffp-contract=off`。float16输入以独立表编码的半整数坐标提供，oracle直接用生成时的float32坐标，不调用kernel的Half2Float或距离函数。

## 测试域

- fp32/fp16 × D2/D3 × K=1/3/8/17/32/64。
- N/M=(1,1)/(2,3)/(5,7)/(13,9)/(41,43)。
- 单批、3批、空x批、By>Bx缺批；空y批由小M的重复ptr自然覆盖。
- r=0、r=1（含恰等半径的半整数格点）、r=.75，ignore=false/true。
- bn取集合{1,40,min(M,40)}，不重复计相同值。
- 输出基址实际低6位依次为0/8/16/24/32/40/48/56。

每个bid在独立哨兵缓冲上执行其实际Init→SetTiling→Process；合并各核实际写出的槽，检查槽不漏写、不重复归属、同一绝对64B输出缓存行不被不同核写。输出前后保护区逐字节验证0xA5未变。此方法不模拟设备cache，但直接检查本次入口生成的核级写域。

## 结果

| 包 | 几何/属性案例 | 带核数/地址运行 | 逐元素通过 | 失败 | 保护区失败 | 漏写/重叠事件 | 跨核缓存行冲突 |
|---|---:|---:|---:|---:|---:|---:|---:|
| v2627-single-full | 1920 | 39936 | 39936 | 0 | 0 | 0 | 0 |
| v2622-p0-dynd | 1920 | 39936 | 35472 | 4464 | 0 | 0 | 0 |

每包真实调用Init、SetTiling、Process均688128次；GetBlockIdx/GetBlockNum计数也各688128，证明不是仅CORE或bn1绕路。v2622的4464失败全部属于multi拓扑；单批和missing在本测试集上无失败。

每包仅保留1个生成TU、1个exe、1份前20个独立反例JSONL；没有逐用例创建输入/输出文件。总汇总为results.json。

## 最小反例（v2622，非v2627缺陷）

第一个保存案例为N=2/M=3/D2/K1、fp32、r1、ignore=false，`px=[0,0,1,2]`、`py=[0,1,2,3]`；query0属于空x批。严格oracle在两个输出面该槽都为-1，v2622却两面都为0。

落点：v2622的RadiusRunRange在small2d空批中仍令xe=N；`probe`因xbe==xb关闭后，RadiusScanQuery回退全量环扫。这个行为与输出分区无关：bn1及偏移0也复现，且保护区、槽归属、缓存行冲突全部正常。完整输入坐标和首16个错误元素见v2622-p0-dynd_examples.jsonl。

## 源码绑定

- v2627 kernel SHA256：`15a567699c02dc6b3c0ad5e065f3fda27a8bffd0fb326c8ac1356bc1c85b182a`。
- v2622 kernel SHA256：`c08687f110cd69c4f384f5cdb23c1daff40669aee64faf050c990a5677dbfb40`。

本门禁只执行CPU上的原入口代码；没有提交平台、没有执行设备程序。
