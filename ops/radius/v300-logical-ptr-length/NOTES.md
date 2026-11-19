# v300-logical-ptr-length

沿用已过 TP1 的 v273。唯一上传源码差异在 `op_host/radius.cpp`。对一维 `ptr`，如果有效逻辑长度至少为 2 且短于存储长度，使用逻辑长度计算批数。kernel 仍读取原始 int64 向量的连续前缀。存储长度为 2 的单批路径直接得到 1，不读取逻辑描述。x/y 点数、K、输出跨度和 kernel 保留 v273 的代码。

```text
python -B refs/radius-research/search_tp2_ptr_storage.py
python -B tools/pre_submit.py ops/radius/v300-logical-ptr-length --base ops/radius/v273-v202-lineowner --cell closed-attr-global-scan
```

488 次常规入口执行与 v273 相同。1,200 次物理填充执行与逻辑参考逐元素一致，v273 在其中 240 次失败。只填充 x 没有改变这批样本的输出，只填充 y 有 96 次失败，两侧都填充有 144 次失败。门禁 PASS，S6 指定格逐元素全等。测试使用 CPU SDK stub 和独立描述，未确认平台存在物理填充。

Host MD5 为 `b5d6e462f56cdeebce954b5a15c7e054`，kernel、tiling 头与 dtype key 与 v273 逐字节一致。

## 预登记

已知 TP1 的两个向量存储长度为 2 时，Host 保持原批数和全部其余参数，kernel 原样执行。TP2 Pass 才推进到后续用例。TP2 若 WA，仅记录这次结果，且单个分数不能确定平台是否传入了不同的物理长度和逻辑长度。

## §5 判题留档

2026-11-19 17:10:13（北京时间），SID `6afebcf585ad43bbe0046899`。

TP1 Pass，precision `1`，63.952 µs。TP2 WA，precision `0.18125000000000002`，10.217 µs。TP3–TP8 显示 Skipped。平台存档的四份源码与本地完全一致。
