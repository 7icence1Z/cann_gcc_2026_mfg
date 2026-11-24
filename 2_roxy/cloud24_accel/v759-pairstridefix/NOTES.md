# v759-pairstridefix

父包 v758-aos3，内核 MD5 `D1091A8961E278873B6FD2BB5092E549`，150787 B。本包 `D73F0B1979CF7C5AEEDCFEED871EEB65`，150787 B。正式判题未发。

修正 PairReduceSum 的 dstRepStride，连续输出的两次 repeat 首地址相距一个半 repeat。D2/D3 的全部调用由 4 改 1。

差异位置为 op_kernel/radius.cpp L2201–2203, L2208–2208。Host、两个头文件均与 v735 相同，workspace 为零。

常设主机对拍 29/29 PASS，原始记录 v759-pairstridefix-suite.log。

云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。

|作业|代理输入|候选 µs|对照 µs|
|---|---|---:|---:|
|v759-pairstridefix-batch-132909.txt|c2batch r=0.126|17.78|18.78|
|v759-pairstridefix-batch-132909.txt|c8batch r=0.126|18.65|26.32|
|v759-pairstridefix-small-132909.txt|c1 r=0.126|87.01|15.67|
|v759-pairstridefix-small-132909.txt|c7 r=0.126|157.19|18.23|
|v759-pairstridefix-small-132909.txt|c8single r=0.126|34.52|26.51|
|v759-pairstridefix-small-132909.txt|c2single r=0.126|18.26|18.1|

继承或引入严格批窗。相同语义已在 v754 官方 c2 得到 0.18125；这不是本包的官方读数。

[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。
