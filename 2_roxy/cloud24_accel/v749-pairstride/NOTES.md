# v749-pairstride

父包 v747-tailbounded，内核 MD5 `AB7C4FB00933AD0BC221F7A597744827`，161567 B。本包 `FF9BA96C26447A585F881579C626774C`，162312 B。正式判题未发。

保留 16 项种子，用 int16 向量加法倍增小格 Gather 的偏移表，未改距离阈值。

差异位置为 op_kernel/radius.cpp L1124–1142。Host、两个头文件均与 v735 相同，workspace 为零。

常设主机对拍 29/29 PASS，原始记录 evidence\suite749.log。

云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。

|作业|代理输入|候选 µs|对照 µs|
|---|---|---:|---:|
|v749-pairstride-batch-125444.txt|c2batch r=0.126|38.7|38.63|
|v749-pairstride-batch-125444.txt|c8batch r=0.126|18.5|18.74|
|v749-pairstride-small-125005.txt|c1 r=0.126|21.13|18.29|
|v749-pairstride-small-125005.txt|c7 r=0.126|21.33|20.58|
|v749-pairstride-small-125005.txt|c8single r=0.126|19.88|20.39|
|v749-pairstride-small-125005.txt|c2single r=0.126|19.38|18.72|

继承 v735 的多批扫描。相互重叠的合法批次可能产生跨批邻居，具体反例见 ../views.log。该系不作为符合公开题面的提交候选。

[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。
