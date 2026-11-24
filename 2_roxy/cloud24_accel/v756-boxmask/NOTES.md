# v756-boxmask

父包 v754-densitycells，内核 MD5 `A618BA9EC4DF8715F10A12DD7184836F`，145374 B。本包 `96C1D3E7F7D9E5BA7FC389003DA4C7EC`，145926 B。正式判题未发。

将点到盒的距离粗筛替换为各轴区间及掩码交集。硬件使用 uint16 And，最终距离和扫描序保留。

差异位置为 op_kernel/radius.cpp L103–103, L1981–1985, L1988–1995, L1997–2005, L2050–2050。Host、两个头文件均与 v735 相同，workspace 为零。

常设主机对拍 29/29 PASS，原始记录 v756-boxmask-suite.log。

云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。

|作业|代理输入|候选 µs|对照 µs|
|---|---|---:|---:|
|v756-boxmask-gate-131907.txt|c3h r=0.126|85.55|90.51|
|v756-boxmask-gate-131907.txt|c3f r=0.126|83.93|89.66|
|v756-boxmask-gate-131907.txt|c6s r=0.126|385.06|386.27|
|v756-boxmask-gate-131907.txt|c6l r=0.126|450.59|458.41|
|v756-boxmask-main-131907.txt|c4 r=0.126|222.97|230.44|
|v756-boxmask-main-131907.txt|c5 r=0.126|257.52|267.43|
|v756-boxmask-visits-134917.txt|visit3 r=0.7|96.27|96.69|
|v756-boxmask-visits-134917.txt|visit4 r=0.65|2054.23|3937.78|
|v756-boxmask-visits-134917.txt|visit5 r=0.91|1006.26|650.89|
|v756-boxmask-visits-134917.txt|visit6 r=0.3|1821.42||
|v756-boxmask-visits-134917.txt|visit6 r=1.5|1797.89||

v756-boxmask-visits-134917.txt 的作业未通过，其中有 0 条 verify=FAIL。该作业中的失败调用不能用于提速判断。

继承或引入严格批窗。相同语义已在 v754 官方 c2 得到 0.18125；这不是本包的官方读数。

[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。
