# v763-vectorrows

父包 v756-boxmask，内核 MD5 `96C1D3E7F7D9E5BA7FC389003DA4C7EC`，145926 B。本包 `7E9DF26086DF2B4BEA8B292544094087`，148158 B。正式判题未发。

整行能在本包结束时，用有效下标掩码和自剔除掩码筛去填充项，以 Ascend C 的 float→int64 Cast 形成两行并整行 DMA。多个包之间继续按扫描序累计。

差异位置为 op_kernel/radius.cpp L1924–1924, L1926–1929, L1931–1932, L1947–1961, L1967–1983, L2058–2058。Host、两个头文件均与 v735 相同，workspace 为零。

常设主机对拍 29/29 PASS，原始记录 v763-vectorrows-suite.log。

云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。

|作业|代理输入|候选 µs|对照 µs|
|---|---|---:|---:|
|v763-vectorrows-main-135035.txt|c4 r=0.126|190.01|234.08|
|v763-vectorrows-main-135035.txt|c5 r=0.126|286.37|256.71|
|v763-vectorrows-visits-135035.txt|visit3 r=0.7|96.33|96.18|
|v763-vectorrows-visits-135035.txt|visit4 r=0.65|2124.31|2058.28|
|v763-vectorrows-visits-135035.txt|visit5 r=0.91|997.08|1004.76|
|v763-vectorrows-visits-135035.txt|visit6 r=0.3|1088.42|1822.84|
|v763-vectorrows-visits-135035.txt|visit6 r=1.5|1858.57|1794.25|

继承或引入严格批窗。相同语义已在 v754 官方 c2 得到 0.18125；这不是本包的官方读数。

[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。
