# v764-compactsmall

父包 v756-boxmask，内核 MD5 `96C1D3E7F7D9E5BA7FC389003DA4C7EC`，145926 B。本包 `B78C8B6F63904B74042F9AFF229D32D8`，150532 B。正式判题未发。

小格使用连续点 DMA、向量产生偏移表、按维 Gather、保序压实和 float→int64 双行写回；掩码先去掉首批窗左侧及自索引。

差异位置为 op_kernel/radius.cpp L2137–2223, L2243–2243。Host、两个头文件均与 v735 相同，workspace 为零。

常设主机对拍 29/29 PASS，原始记录 v764-compactsmall-suite.log。

云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。

|作业|代理输入|候选 µs|对照 µs|
|---|---|---:|---:|
|v764-compactsmall-batch-135414.txt|c2batch r=0.126|18.49|19.1|
|v764-compactsmall-batch-135414.txt|c8batch r=0.126|16.91|27.25|
|v764-compactsmall-small-135414.txt|c1 r=0.126|14.27|17.97|
|v764-compactsmall-small-135414.txt|c7 r=0.126|18.05|15.98|
|v764-compactsmall-small-135414.txt|c8single r=0.126|17.85|18.71|
|v764-compactsmall-small-135414.txt|c2single r=0.126|17.34|18.71|

继承或引入严格批窗。相同语义已在 v754 官方 c2 得到 0.18125；这不是本包的官方读数。

[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。
