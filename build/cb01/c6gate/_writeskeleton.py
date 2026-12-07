import pathlib
p = pathlib.Path(r"ops/radius/v1430-c6gate/NOTES.md")
txt = """# v1430-c6gate — 摘掉 `rowOK` 里的 `!segGate` 一项

> 状态：**骨架（05:2x 落盘）**，读数待填。唯一变量 = `rowOK` 里删掉 `&& (!segGate)`。
> 本机无 NPU ⇒ 一切 µs/cycle/均分标 `[UNVERIFIED]`。覆盖率/计数是本机实测、逐项可复算。

## (1) 血统 + md5 + 唯一变量

- 血统：`v940-c2vec` -> `[v1231-a8]` -> `v1231-idrow` -> 父包 **`ops/radius/v1390-rowwide`**。
- 父包 `op_kernel/radius.cpp` = 149 065 B，md5 `5AAAE844C243510A5431938FCABA1ADF`。
  父包的父 `v1231-idrow` = 147 118 B，md5 `27E0436B54FE2DC23A5F71503B2C3E7A`。
- 本包 = 待填，md5 = 待填，CRLF = 待填。
- 唯一变量：`op_kernel/radius.cpp` L____ 的
  `const bool rowOK = ... && (!segGate) && ...`，删掉 `&& (!segGate)` 这一项。其它一字不动。

## (2) 为什么 `v1390-rowwide` 单独做不到（逐字引用它的第 8 节）

- 待填：逐字引用 `ops/radius/v1390-rowwide/NOTES.md` 第 8 节恒等式。

## (3) "只影响 c6"复核表

- 待填：8 格 x (每核查询数, k, 积, segGate, 是否进 RadiusGridScan)，用 bn=40 实测 `qs1-qs0`。

## (4) 预登记判据（5 条）

1. c6 的 `rowOK` 覆盖查询数 >= 90% x m（父包 = 0），bn=40。
2. c1 / c3 / c7 的 `rowOK` 覆盖数与父包逐项相同。
3. `_golden_cmp v940-c2vec v1430-c6gate` 8/8 逐字节相同（含扫描序）。
4. 负对照：`&& (!segGate)` 加回去 => c6 覆盖率回落到 0，其它不变。
5. c6 机身 cycle/查询预期下降区间，两端各算一遍分相减后的均分区间 `[UNVERIFIED]`。

## (5) 八门读数

| 门 | 结果 |
|---|---|
| 1 `_suite_vec` | 待填 |
| 2 `_suite_cells` | 待填 |
| 3 `_suite_seg` | 待填 |
| 4 `_golden_cmp` | 待填 |
| 5 `_prefire_check` | 待填 |
| 6 `host_syntax_check` | 待填 |
| 7 `v1032_pc.py ... 40` | 待填 |
| 8 `_codesize` | 待填 |

## (6) 三件事 + 逐格表

- (a) `segGate` 为真时旧路走哪条分支、是否改变命中写槽顺序：待填
- (b) c6 逐命中链 448 cycle/查询的拆分（消除 / 未消除，插桩实计）：待填
- (c) 每核 chunk 数 X -> Y，新增 chunk 固定开销 vs 消除的逐命中链净账：待填
- 逐格表：待填

## (7) `[UNVERIFIED]` 清单

- 待填

## (8) 失败记录

- 待填

## (9) 结句

- 待填：建 / 不建，以及什么读数会让我改判。
"""
p.write_text(txt, encoding="utf-8", newline="\n")
s = p.read_bytes()
print("bytes", len(s), "CRLF", s.count(b"\r\n"))
ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
print("ctrl", len(ctrl))
