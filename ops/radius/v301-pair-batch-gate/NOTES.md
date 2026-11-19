# v301-pair-batch-gate

以 v273 为基线。唯一上传源码差异为 kernel 的批开关从 `Bx>1` 改为 `Bx>1 || By>1`。仅当阈值不同才进入原有闭窗逻辑。按相同批号配对时，y 每个没有对应 x 批的槽填 `(-1,-1)`。题面禁止跨批，但未单独定义两侧批数不同的行为，这里采用仓库的按批号配对参考。两边都是单批时执行同一个分支。

最小反例 `px=[0,1],py=[0,1,2],K=1,r=1`，一个参考点与两个查询点都重合。旧输出两行分别为 `[0,1]`、`[0,0]`，新输出为 `[0,-1]`、`[0,-1]`。

```text
python -B refs/radius-research/search_tp2_host_chain.py --batch-gate
python -B tools/pre_submit.py ops/radius/v301-pair-batch-gate --base ops/radius/v273-v202-lineowner --cell closed-attr-global-scan
```

实际包的 Host 和 kernel 入口在 CPU SDK stub 下执行。固定组和确定性随机组共 378 个输入，分别运行四种选核，共 1,512 次对拍一致。其中 176 次是对 v273 失配的修复，其他结果逐元素相同。全部修复均发生在 `Bx=1,By>1`。门禁 PASS，S6 指定格等于参考，独立契约回归为 37/37。Kernel MD5 为 `aef68e56245188d0dba7e2a58007f87c`，另外三份上传源码与 v273 逐字节相同。

## 预登记

此候选检验按批配对的实用修复。已知 TP1 两侧单批时 Host、批开关、搜索和写回参数与 v273 一致。TP2 如果 WA，平台读数不足以确定其是否属于 `Bx=1,By>1`，也不认定题面对不等批数有唯一解释。

## §5 判题留档

2026-11-19 17:20:43（北京时间），SID `6afebf6b85ad43bbe009b6e8`。TP1 Pass，59.651 µs。TP2 WA，precision `0.18125000000000002`，9.787 µs。TP3–TP8 显示 Skipped。平台归档四份源码与本地逐字节一致。线上尚未观测到其批数分支。
