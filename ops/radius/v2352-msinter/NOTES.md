# v2352-msinter —— ms 四格的「多查询交错发射 / 依赖级数压缩」探针（**未交付，见 BLOCKED.md**）

- 血统包：`ops/radius/v2335-us4-fma/`（现行基线，衍生分 38.83）
- 唯一变量：`RadiusUbDirect` 内 4 个「批量 512 档」的 **x/y 两条独立子链同级合并**
  （`{Adds(x),Adds(y)} →B→ {Mul(x),Mul(y)} →B→ Add →B→ Cmp`，6 级 6 屏障 → 4 级 4 屏障）。
  只改发射顺序与 `PipeBarrier` 位置，**op 集合、操作数、分量宽度逐字不变**。
- 预登记判据：**`bar` 计数必须下降**；不降 ⇒ 交错没生效 ⇒ 不许交付。**实测未下降 ⇒ 本包不交付。**
- `sid: 未发`

---

## 1. 四文件指纹（改后 / 血统）

| 文件 | 字节 | md5（改后） | md5（v2335） | difflib 新增/删除行 |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | 340889 | `234caee93e88774d22327ebc9c374a9a` | `6c4387b2b496c7750af718932ce9b9d9` | **+10 / −12** |
| `op_host/radius.cpp` | 22801 | `3a9117f4cbec71b55c9dc38203abcd38` | 同左（逐字节相同） | 0 / 0 |
| `op_kernel/radius_tiling.h` | 1562 | `1036a15004028cf2b3069319c56a7618` | 同左 | 0 / 0 |
| `op_kernel/tiling_key_radius.h` | 3430 | `afada4ae46bf3485043760dd0bd40bde` | 同左 | 0 / 0 |

编码体检（`build/msinter_count_check.py` 同族脚本 + Python 二进制读数）：
`\r\n` = **0**（四文件）、BOM = 无、U+FFFD = 0、`ord<0x20` 且非 `\n\t` 的控制字符 = 0。
源码 340889 B < 390 KB。`workspace_bytes` 未动（host 未改）。

## 2. 唯一变量（文件 + 真行号 + 改前/改后）

全部在 `op_kernel/radius.cpp` 的 `RadiusUbDirect`（c6 臂）内，四个「批量档」各一处：

| # | 档位 | 改后行号 | 改前屏障 | 改后屏障 |
|---|---|---|---|---|
| ① | T1 8×512（`for (; qb + 8 <= gn; qb += 8)`） | L3147–L3160 | 6 | 4 |
| ② | T1 4×512（`for (; qb + 4 <= gn; qb += 4)`） | L3182–L3191 | 6 | 4 |
| ③ | T2 4×1024（`for (int32_t b0 = 0; b0 < nbad; b0 += 4)`） | L3237–L3245 | 6 | 4 |
| ④ | T3 2×2048（`for (int32_t b0 = 0; b0 < nstill; b0 += 2)`） | L3289–L3297 | 6 | 4 |

改前（以 ① 为例，逐字）

```
for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
PipeBarrier<PIPE_V>();
Mul(d2b, d2b, d2b, 4096u);
PipeBarrier<PIPE_V>();
for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
PipeBarrier<PIPE_V>();
Mul(ttb, ttb, ttb, 4096u);
PipeBarrier<PIPE_V>();
Add(d2b, d2b, ttb, 4096u);
```

改后

```
for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
PipeBarrier<PIPE_V>();
Mul(d2b, d2b, d2b, 4096u);
Mul(ttb, ttb, ttb, 4096u);
PipeBarrier<PIPE_V>();
Add(d2b, d2b, ttb, 4096u);
```

**为什么安全**：同一 stage 内两条 op 分别只写 `d2b` / `ttb`（两个独立 UB 张量），
不存在「同张量相邻读写无屏障」⇒ 不违 AGENTS §4 纪律 0 / §9⑦。跨 stage 的 RAW
（`Adds→Mul`、`Mul→Add`、`Add→CompareScalar`）**屏障一道没删**。

**为什么不是已封方向**：AGENTS §0.7 第 3 条封的是「换原语 / 减屏障数量本身」
（`v836`：一道 ≈1.04 cycle）。本包不动原语，动的是**依赖级数**（6→4），
靠把两条独立链的同一级并到一条发射流里互相遮盖延迟，与「删屏障换指令」不同族。

## 3. S 档位表（本包实际做到 / 做不到）

| 格 | 臂 | `al`（每分量 lane） | 本包 S | 每槽 UB 字节 |
|---|---|---|---|---|
| c3 | `RadiusGridScan<2,false>` | 2048（NB=512 或 2048 视 `k`） | **1（未改）** | 未新增 |
| c4 | `RadiusGlobalCSR<2,false>`（CSR 臂） | 172 点/查询（CSR 自带） | **1（未改，本包不覆盖）** | 未新增 |
| c5 | `RadiusGlobalCSR<3,false>`（CSR 臂，DD=3） | 同上 | **1（未改，本包不覆盖）** | 未新增 |
| c6 | `RadiusUbDirect<2,false>` | `alN = ceil512(1746) = 1792`，实际算子宽度 512 | **2（子链级）** | `d2b` 4096 f = 16 KB + `ttb` 16 KB + 掩码 `mkb8` 2048 B（**均为原有槽，未新增**） |

c6 的 `S=4/8`（查询级、各带 `dist/work/term`）**没做**：`RadiusUbDirect` 的
`uEndT = 185856 / 192512` ⇒ 只剩 6656 B，`S=2` 的查询级额外槽需
`2×(1792×2×4) = 14336 B`（超），`S=4` 更不可能。故本包只能在**不新增 UB** 的前提下压缩级数。

## 4. 屏障数 改前/改后（实测，`build/msinter_count_check.py`）

| 场景（bn=40，判题拓扑） | 改前 `bar` | 改后 `bar` | 改前 `vec` | 改后 `vec` | 结论 |
|---|---|---|---|---|---|
| c6like（n=1746,m=15232,d=2,k=20,fp32） | **195809** | **195809** | 266489 | 266489 | **未降 = 机制未兑现** |
| c3like（n=17900,m=346,d=2,k=64,fp16） | 10285 | 10285 | 21375 | 21375 | 符合预期（c3 走 Tile4/GridScan，本包不覆盖） |
| c4like（n=20180,m=7585,d=2,k=64,fp32，CSR 臂） | 未跑（仪器崩） | 未跑 | — | — | 见 §7 |

⇒ **四个改点在本机这 6 个场景里一次都没执行**（否则 `bar` 必降）。
按预登记判据：**「屏障数没降 ⇒ 交错没生效 ⇒ 不许交付」**。

## 5. `Σnq == m` 校验

**未跑通**（仪器缺陷，如实记）：`build/msinter_count_check.py` 的逐臂注入
（`g_arm[]` / `g_nq[]`）落点正确（TU 内 L1595/L2040/L3079/L3725 各一处）但读数不可信 ——
同一 block 内 `g_arm[0]/[1]/[2]` 三者同时 +1（说明这几处入口**不是互斥臂**，或注入处在被
多次调用的公共路径上），而 `g_nq` 恒 0。⇒ **本轮无法给出「每核 ok=0/1 + Σnq == m」的实测证据。**
解析侧自洽（未实测）：`RadiusUbDirect` 的 `q0 = m*bid/bn`、`q1 = ceil((bid+1)*m/bn)`，
`Σ(q1−q0) = m` 恒成立；`g_nq[1]` 注入在 `const int64_t nq = q1 - q0;` 之后（`uof` 链之前），
每核各一次，故 Σ = m。**这是论证，不是读数。**

## 6. 五道门

| 门 | 命令 | 结果 |
|---|---|---|
| ① 语义 34 用例 | `python -X utf8 -B build\v2202_suite\run_suite.py v2352-msinter` | **34/34 PASS**（编译 13.65 s + 运行 2.10 s） |
| ② µs TU | `python -X utf8 -B build\v2325_us_tu.py v2352-msinter` | 37 条用例 `PASS`、末行 `RESULT: FAIL（一次 Sort32 都没跑…）`；**血统包 v2335 逐字同款结论**（µs key 里没有排序链，属脚本预期提示） |
| ③ 计数门 | `python -X utf8 -B build\msinter_count_check.py v2352-msinter` | **FAIL**（`bar` 未降；逐臂 `nq` 不可信；c4like 崩） |
| ④ `build\v1032_pc.py` | — | **跳过**：该脚本对本血统已知不可编译（shim2dt.h 缺 Sort32/MrgSort），基线 v2335 同款失败 |
| ⑤ 编码 | 见 §1 | **PASS**（CRLF=0 / 无 BOM / 无 U+FFFD / 无控制字符 / 无 `(float)(<无符号表达式>)`） |

## 7. 仪器缺陷（本轮踩到，留给下轮）

`build/msinter_count_check.py`（新建，非门禁）已能跑通 c3like/c6like/c6bn1/c3bn1 并给出
`vec/bar/cmp/gmsk/get/outsum`；三处缺陷：
1. **逐臂归属不可信**（见 §5 第 1 段）——因为 v2335/v2352 里 `RadiusTile4Scan`、
   `RadiusUbDirect`、`RadiusGridScan` 三个 `bool f(...)` 定义前后还各有**同名转发/包装**，
   `re.S` 非贪婪匹配撞到了包装体。下轮改用「按 `{`–`}` 配平取函数体」或直接在每处
   `return` 前计数。
2. **c4like 崩**（`0xC0000005`，`RadiusGlobalCSR` 首次 launch 即崩）：我给的
   `r`（0.055）与点集分布使 CSR 的桶/游标越界，或 shim 未覆盖 CSR 用到的某个原语。
   未定位（时间盒到）。
3. `Σnq` 需改为「在 `RadiusRunRange` 的 `if constexpr` 分支里按臂名计数」，而不是函数入口。

## 8. 结论

- **本包不发射**：唯一变量带来的屏障压缩在本机 6 个判题拓扑场景里 **执行 0 次**
  （`bar` 195809 → 195809），预登记判据不满足。
- 但**确认可行的一条事实**：`RadiusUbDirect` 的 4 个批量档各自只有 6 级依赖，
  且 x/y 两条链天然独立 ⇒ 级数可压到 4；改法已落在包里、语义门 34/34 通过。
  下轮要先解决「c6 到底走哪条路 / 这批档位在判题密度下跑不跑」，
  否则改点落在死码上（与 `v1290-qtile8` 同类：七门全绿、机制触发 0 次、价值 0）。
- `sid: 未发`。
