# v210-statement

## 优化

只修改 kernel 的 first-K 退出检查。每次命中递增计数，达到 K 就退出。未命中时继续按原顺序扫描。K 为 0 在 kernel 入口返回。Host、tiling 头、dtype key 三个文件与初版逐字节相同。

## 本地验证

```text
python tools/pre_submit.py ops/radius/v210-statement --base ops/radius/template --entry-runner refs/radius-research/test_v210_statement.py
```

2026-11-17 21:35（北京时间），S4 815/815，S6 唯一零差格为 `closed-attr-global-scan`。实际 host 选核与四种固定核数都在两种输出对齐下运行，验证每条输出缓存行只有一个写核。另检查 36 字节 tiling ABI 的九个字段偏移。与初版 kernel（MD5 `d414027bd01b65870718f66e995e76a3`）分别编译对拍，815 组配置零差。

| 上传源文件 | 字节 | MD5 | mtime（北京时间，2026-11-17） |
| --- | ---: | --- | --- |
| `op_host/radius.cpp` | 5469 | `4f3d3a758d9f0ac8236781231046c81f` | 20:36:53.4707752 |
| `op_kernel/radius.cpp` | 5325 | `4bfd659511b563c284224e9b51094955` | 21:35:27.3528016 |
| `op_kernel/radius_tiling.h` | 433 | `dbd8be6737fcb0ce2737061524d27c09` | 20:36:53.4696797 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` | 20:25:08.4198614 |

## §5 判题留档

| sid | TP1 判定 / µs | TP2 precision / µs |
| --- | --- | --- |
| `6afeb75485ad43bbe0f82aa8` | WA `0.9360416666666667` / 43.247 µs | Skipped / 无耗时 |

提交时间为 2026-11-19 16:46:12（北京时间）。判题存档的四份上传源码与上表逐字节一致。TP1 已返回数值判分，TP2–TP8 显示 Skipped。本地门禁当日重跑为 S4 1074/1074、S6 `closed-attr-global-scan`。这次提交未给出 TP2 正确性读数。
