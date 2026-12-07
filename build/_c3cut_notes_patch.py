import io

P = r"ops\radius\v2366-c3cut\NOTES.md"
t = io.open(P, encoding="utf-8", newline="").read()

GATES = """### 7.1 `build/gate_kentry.py v2366-c3cut --base v2335-us4-fma`

```
   ms.get       172
   bn20.vec     664
   bn20.bar     480
   bn20.sf      120
   bn20.wait    120
   bn20.get     397648
RESULT: PASS
GATE0 => ok=True
```

### 7.2 `build/v2202_suite/run_suite.py v2366-c3cut`

```
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.36 s + 运行 0.14 s
RESULT: PASS
GATE => 34/34 ok=True
```

### 7.3 `build/v2325_us_tu.py v2366-c3cut`

```
[参考] µs键门禁: RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据） | [v2325_us_tu] rs.main 返回 1
```
末行若为「一次 Sort32 都没跑」属结构性预期（排序链不在 µs key 里），**不算红**。

### 7.4 `build/nqbug_probe.py v2366-c3cut --full`

```
    b11  9      PASS   34
    b10  10     PASS   37
    b9   11     PASS   45
    b8   12     PASS   34
RESULT: 全绿 ⇒ 本地复现不出（这张表对该 bug 零覆盖）
GATE1b => ok=True
```

### 7.5 `bn=40` 判题拓扑

**未单独跑。** 本包的值依赖「每核块数 8→4」，而 `bn=1` 的门禁对它是零覆盖（`AGENTS §9 ⑳`）。
判题结果（见 §8）表明这道门**根本没命中**，所以 `bn=40` 已经失去意义 —— 但这本身是流程缺陷，记在此处。
"""
t = t.replace(
    "见 §7.1–§7.4（由 `build/fire_pkg.py` 的 `[0/3]`–`[1b/3]` 步骤产生，发炮时逐字抄回）。",
    "由 `build/fire_pkg.py` 的 `[0/3]`–`[1b/3]` 步骤产生，逐字抄回如下。")
i = t.index("### 7.1")
j = t.index("## 8. 风险清单")
t = t[:i] + GATES + "\n" + t[j:]

VERDICT = """## 9. 台账

| 项 | 值 |
|---|---|
| sid | **`6b11abf785ad43bbe0d5cdfa`** |
| 判题机时间 | 2026-12-04T01:50:48（平台 UTC `2026-12-03T17:50:47.690Z`），gap 30.33 分 |
| status | 8/8 **Pass**，`precision_ratio = 1`（全部 8 格） |
| 文件面 | `kernel_cpp 313693` / `host_cpp 17376` / `tiling_h 1024` / `tiling_key_h 2569`（平台统计口径） |
| **均分** | **37.24**（`v2335` 基线 38.83 ⇒ **−1.59**） |

### 9.1 逐格读数（判题机）

| 格 | 本包 µs | `tbest` | `t/tbest` | 分 | 同夜 01:20 `v2202` µs | Δ vs 01:20 |
|---|---|---|---|---|---|---|
| c1 | 7.420 | 5.130 | 1.45× | 52.35 | 6.980 | **+0.440** |
| c2 | 7.010 | 4.460 | 1.57× | 47.28 | 7.004 | +0.006 |
| **c3** | **65.113** | 31.128 | 2.09× | 35.46 | 65.039 | **+0.074** |
| c4 | 415.713 | 80.106 | 5.19× | 19.76 | 420.093 | −4.380 |
| c5 | 197.023 | 60.555 | 3.25× | 25.58 | 197.928 | −0.905 |
| c6 | 195.507 | 31.061 | 6.29× | 18.06 | 188.214 | **+7.293** |
| c7 | 7.410 | 5.197 | 1.43× | 53.33 | 7.187 | +0.223 |
| c8 | 7.490 | 4.660 | 1.61× | 46.07 | 7.114 | +0.376 |

### 9.2 判决：**C 档反证 —— `wideCut` 门为假，改动对 c3 是 no-op**

按 §5 的预登记：C 档 = 「`c3 > 60.0` **或不动（±1 µs 内）**」⇒ **`c3 +0.074 µs`，不动，判 C。**

**区分「门没命中」vs「机制错」**（§6 要求）：**判「门没命中」**，依据是路由已被独立确认正确 ——
`RadiusTile4Scan` L1304 逐字 `if (kk > 32) { return false; }` ⇒ c3（`k≥64`）确实被拒 ⇒ 落 L3535 `RadiusGridScan<2,true>`，
本包改的就是那个函数。**所以不是走错臂，是门里的阈值不成立。**

两道子门至少一道为假，且都不在噪声内可判：
1. **`a.n >= 8192`** —— 这个数**从未在本仓被测过**。`v2342-shape-ruler-n` 自己的 NOTES L108 逐字：「c3 `n` **未知**（host L89 先验 `n≈16 384`）」。本包把它当门阈值，等于**把推断当事实**。
2. **`nqAll * a.k <= 1024`** —— 若 c3 的 `blockDim = 20`（`wide_axis=false` 的分支），则每核 `⌈346/20⌉ = 18` 条查询 ⇒ `18 × 64 = 1 152 > 1024` ⇒ **这道"保险"自己把门关死了**。而 `wide_axis=false` 又恰好与子门 1 的 `a.n<8192` 自洽。

⇒ **两道子门指向同一个根：c3 的 `n` 与 `blockDim` 未测。** 在它们被测出来之前，本包这一类「按每核块数/每核查询数开门」的做法**一律不许再建**（`AGENTS §0.3` 早就把 c3 的 `n` 标为未测，§9 ⑳ 也要求依赖每核工作量的分支必须另跑 `bn=40` ——本包没跑，且即便跑了也测不出「门是否为真」，因为门是形状量的函数而不是 `bn` 的函数）。

### 9.3 顺带观测（不归因，只记录）

- c1 `+0.440` / c7 `+0.223` / c8 `+0.376` / c6 `+7.293` 全部变慢，而它们在结构上**不该被本包碰到**（`RadiusSmallDirect` 与 `RadiusTile4Scan`）。
  两个候选解释都未分离：① `wideCut` 为假时 `WSLOT`/`WCHUNK` 从 `enum` 降为 `const int32_t`（运行期值，不再编译期折叠）；② 代码体积 +963 B 的税。
  **`AGENTS §5 第 5 条`「加代码会惩罚没碰的 shape」再次出现**，但本次**没有同夜同窗口的配对对照**来分离它 ⇒ 记 `[未分离]`。
- c4 `−4.380`、c5 `−0.905` 与 c1/c6/c7/c8 反号 ⇒ ms 四格仍在窗口漂移带内（今晚 ms 四格的跨发漂移已达 ±7 µs 量级）。

---

## 10. 结论

**本包是一个负结果，但它买到的信息是确定的**：`v2366` 用一次判题炮证明了「c3 的 `n` 未测」这个空缺**现在在阻塞整条 c3 线**。
下一步不是再猜一个门，而是先用仪器把 `n(c3)` 与 `blockDim(c3)` 钉死（见 `build/c3shape_REPORT.md`）。
"""

old9 = t.index("## 9. 台账")
t = t[:old9] + VERDICT
io.open(P, "w", encoding="utf-8", newline="\n").write(t)

b = io.open(P, "rb").read()
t2 = b.decode("utf-8")
print("BYTES", len(b), "LINES", t2.count("\n"))
print("CRLF", t2.count("\r\n"), "BOM", t2.startswith("\ufeff"),
      "FFFD", t2.count("\ufffd"),
      "CTRL", len([c for c in t2 if ord(c) < 32 and c not in "\n\t"]))
print("段落数", t2.count("\n## "))
