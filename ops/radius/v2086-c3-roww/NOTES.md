# v2086-c3-roww —— T15-B 反证包（**内核零变更**，`sid: 未发`）

> 一句话：`build/t15_c6c3/BLUEPRINT.md` §6–§8 指定的目标臂 `RadiusTile4Scan<2,true>`
> **在判题机 c3 上根本不可达**（c3 走 `RadiusGlobalCSR<2,true>`），而"前缀窗凑满 K 直接写"这个机制
> 在 c3 的真实密度下**触发概率 0/1500**。故本包交付的是**证据 + 一条新的 40 线程真同步门禁**，
> 内核与父包逐字节相同，**不发炮**（预期收益 0，预登记判据见 §6）。

## 0. 血统与体积

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2072-t11-combo`（T11 combo，4 门 PASS，`sid` 未发） |
| 本包 | `ops/radius/v2086-c3-roww`（整目录复制，**无一处改动**） |
| `op_host/radius.cpp` | `44e286f74326` · 19 091 B |
| `op_kernel/radius.cpp` | `1337561687c5` · 251 421 B |
| `op_kernel/radius_tiling.h` | `1036a1500402` · 1 562 B |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf` · 3 430 B |
| 合计 / CRLF | 275 504 B / **0** |
| 唯一变量 | **无**（证据包；唯一变量纪律见 §6） |

`python -X utf8 -B build/_prefire_check.py ops/radius/v2086-c3-roww --parent=ops/radius/v2072-t11-combo`
⇒ `[OK] 0 err / 0 warn`，**差分：新增/改动 0 行**。

## 1. 反证一：c3 的真臂不是 `RadiusTile4Scan`，是 `RadiusGlobalCSR<2,true>`

蓝图 §6.1 的前提（`c3 ⇒ USE_CSR=0 ⇒ L3136 RadiusTile4Scan<DD,true>`）与代码三处矛盾：

1. **host 判定直接否掉**（`op_host/radius.cpp` L64–L105，本包内逐行核对）：
   `n=16384 ≥ 8192 ⇒ wide_axis=1 ⇒ SMALL_US=0`；`m=1500 ≥ 1024`、`d=2`、`k=64` 且 `k&7==0 ∧ k≥32`、
   `num_cores_aiv=40`、`bx=by=1`、`r>0` ⇒ **`csr_shaped=1 ⇒ USE_CSR=1`**。
   ⇒ `if constexpr (!USE_CSR)` 的 `RadiusTile4Scan` 分支（L3136）**编译期就不存在**。
2. **内核 `Process()` 早退**（`op_kernel/radius.cpp` L4650–L4654）：
   `if (off == 0 && (kk & 7) == 0) { if constexpr (!SMALL_US && USE_CSR) { if (d==2 && isFp16) { if (RadiusGlobalCSR<2,true>(args_, DevSyncAll{})) return; } } }`
   ⇒ c3 的 `k=64`（8 的倍数）+ fp16 直接命中 L4654，**成功即 `return`**，`RadiusRunRange` 整个不进。
3. **`RadiusTile4Scan` 自己也会拒**：L1282 `if (kk < 8 || kk > 512 || ((kk & 7) != 0)) return false;`
   ＋ L1282 之后的 `if (kk > 32) { return false; }` ⇒ 只接受 `kk ∈ {8,16,24,32}`，`k=64` 必拒。
4. **实测复核**（本包新门禁，40 线程真同步）：判题 c3 形状 `n=16384 m=1500 d=2 k=64 f16 r=0.054`
   ⇒ **`ok=40/40`、`nqsum=1500/1500`、`unwritten=0`**，且与标量链逐字节相同。
   （同一形状 `ok=40/40` 在 `k=96 / k=128 / fp32 / same=1 / ignSame=1 / D=3 / n=4096..16385` 上也成立。）

**补一条以前没人写的边界**：`RadiusGlobalCSR` 拿 **`a.o0` 自己当 GM scratch**（L3696），
容量闸是 L3671 `oTot + 32 > m*kk*8 ⇒ return false`。c3 口径（DD=2、`C=1024`、`n=16384`、`m=1500`、`k=64`）：
`oTot = 1 280 + 2·163 840 + 4·6 016 + 3·65 536 = 549 632 B`，上限 `m·k·8 = 768 000 B` ⇒ 余量 **28.4 %**。
⇒ **c3 的 CSR 资格等价于 `m·k ≥ 68 208`**（`k=64` 时 `m ≥ 1066`）。这不是"永远成立"：
本门禁里 `k=32`（`m·k·8=384 000`）、`m=1000`、`r=0`、`n=20480&m=1024` 四例**全部 `ok=0/40` 回退**，
而 A 列（标量链）与 B 列仍逐字节相同 ⇒ 回退是**正确**的 fail-open，不是漏写。

> 旁证（仓内既有读数，非本机实测）：`ops/radius/v2037-c3-fast/NOTES.md` §1.2 的 40 线程探针
> `ARM=0 RadiusGlobalCSR ok=40/40` / `ARM=1 RadiusTile4Scan ok=0/40`；
> `ops/radius/v1710-idrow2/NOTES.md` L120 判题拓扑 `NQSUM=1500=m`（⇒ c3 确由 40 核均分 1500 条查询）。

## 2. 反证二：前缀窗快路在 c3 密度下触发概率 = 0

机制（蓝图 §7.2）的**充要条件**是"前缀 `[0,NBT)` 内命中数 ≥ k"，即窗内局部密度 ≥ `k/NBT`。
判题 c3 的命中均值有实测：`NHS=56 130 / m=1 500 = 37.42` ⇒ 平均密度 **0.2284 %**，
`[0,512)` 期望命中 **1.17 条**。实测（`build/v2086_gate/probe_trigger.py`，1500 查询 × 16384 点，
两种云：均匀 `[-1,1]²` 与 0.5 格点云，`r` 由 `h=37.42` 反解）：

| 前缀窗 | 凑满 `k=8` | `k=16` | `k=32` | `k=64` |
|---|---|---|---|---|
| `[0,512)` | 0–2 / 1500 | 0 | **0** | **0** |
| `[0,1024)` | 0–8 | 0 | **0** | **0** |
| `[0,2048)` | 143–145 | 0 | **0** | **0** |
| `[0,4096)` | 1022–1039 | 44–50 | **0** | **0** |
| 全段 | 1499–1500 | 1494 | 1158 | **0（max 命中 60）** |

⇒ ① 判题 c3 里**没有任何一条查询凑满 `k=64`**（最大值 60），更谈不上"前缀窗凑满"；
② 要 `k=64` 在 512 点内凑满，需窗内密度 12.5 % = 平均密度的 **75×**；
③ 机制本身没写错，只是**用错了格子**：稠密对照（`h≈1709`）下 `[0,512)` 凑满 `k=64` 有 **394/1500**，
`[0,2048)` 有 **1498/1500** ⇒ 该机制属于 `h ≫ k` 的形态（c4/c5 那类），c3 是 `h < k`。

## 3. 门禁读数（本包唯一新增资产）

`python -X utf8 -B build/v2086_gate/gate_v2086_c3.py` ⇒ **16/16 PASS，耗时 1 s**
（A 列 = `RADIUS_HAVE_VEC` 关闭的**逐点标量链**金标；B 列 = 向量面 + `RadiusGlobalCSR` 优先；逐字节对拍）：

| 用例 | 形状 | A==B | `ok` | `nqsum` | 预期 |
|---|---|---|---|---|---|
| `c3-judge-body` | 16384 / 1500 / d2 / k64 / f16 | ✔ | **40/40** | 1500 | CSR |
| `c3-judge-f32` | 同上 fp32 | ✔ | 40/40 | 1500 | CSR |
| `c3-judge-same` / `c3-judge-ign` | 同点集 / `ignSame` | ✔ | 40/40 | 1500 | CSR |
| `c3-k96` / `c3-k128` | `k=96` / `k=128` | ✔ | 40/40 | 1500 | CSR |
| `c3-n4096` / `c3-n8192` / `c3-n16385` | `n` 三档（含奇数尾） | ✔ | 40/40 | 1024/1500 | CSR |
| `c3-d3-n4096` / `c3-d3-ign` | D=3 邻档 | ✔ | 40/40 | 1024 | CSR |
| `c3-sparse` | `r=0.001`（整行空） | ✔ | 40/40 | 1024 | CSR |
| `c3-k32-nofit` / `c3-r0` / `c3-m1000-nofit` | scratch/`r`/`m` 越界 | ✔ | **0/40** | 1024/1000 | 回退 |
| `c4-hot` | 20480 / 4096 / hot=2 | ✔ | 40/40 | 4096 | CSR |

全部 16 例 `unwritten0 = unwritten1 = 0`。⇒ **语义等价在 c3 本体与其邻档上成立，回退路径同样逐字节等价。**

⚠️ `build/_suite_vec.py`（29 用例常设门）**对本血统编不过**，且**父包 v2072 报同一批错**
（`MrgSort/MrgSortSrcList` 未声明、`Cast<float,int32_t>` 无匹配）⇒ 那道门对 CSR 血统**零覆盖力**，
本报告不以它为依据。`build/v2072_gate/gate_v2072_csr.py` 已重定到本包并**多 10 例**（45 例 43 过，
2 例即上表的 `k=32` / `n=20480&m=1024` scratch 回退，A==B 仍为真）⇒ 与上表结论一致。

## 4. UB / scratch 预算（本包**零新增**）

内核未改 ⇒ UB 布局与父包逐字节相同（`RadiusTile4Scan` 的 `ubEnd ≤ 188 KB` 不变，
`RadiusCsrUB<DD>` 各槽不变）。新增的 GM scratch 需求为 **0**（`workspace_bytes` 仍 = 0）——
这也是为什么 §1 的 `RadiusGlobalCSR` 拿 `o0` 当 scratch：本仓红线禁止独立 GM scratch。

## 5. 为什么不做"照着蓝图改一遍"

1. **改了也不跑**：机制写在 `RadiusTile4Scan` 里，而 c3 不实例化该分支（§1.1–1.2）。
   ⇒ 唯一效果是给 **c1/c2/c7/c8 等真走 Tile4Scan/GridScan 的格子**加一份**死代码体积税**。
   仓内已两次实测过这种税的符号：`v2073-c3-na4` 加 4 126 B ⇒ c3 **+5.5 µs**；
   `v1031-netdel` 净删 677 B 仍 −4.536 均分（`FACTS.md` §22）⇒ **字节不决定税，但死分支必然白付**。
2. **就算跑也不触发**：§2 的 0/1500。
3. **要让它触发就得改语义**（例如改成"按距离取最近的 K"）⇒ 直接违反题面 first-K 扫描序契约。

## 6. 预登记判据 / 结论

- 本包**不发炮**，`sid: 未发`；判据：若强发，预期 c3 变化 = **0（噪声内）**，其余 7 格变化 ≤ 0（体积税）⇒ 不满足"预期均分 > +0.5"。
- 反证条件（若有人要推翻本报告）：给出 c3 的 `USE_CSR=0` 真凭据（如判题到 `RadiusTile4Scan` 的插桩计数 > 0），
  或给出 `h ≥ k` 的判题读数（`NHS/m ≥ 64`）⇒ 本报告的 §1 或 §2 其一失效。

## 7. 对 c3 的真方向建议（供 lead 决策，均为 `[UNVERIFIED]` 性能账）

先立一个**硬事实**：c3 68.7 µs × 1.803 GHz ÷ 40 核 ÷ 1500 查询 = **3 263 cycle/查询**，
而 `tbest` 32.367 µs ⇒ **1 556 cycle/查询**。⇒ 要 1.5× 必须让单查询机身腰斩，而不是省几次块扫描。

- **A（最高优先，机制已证）**：`RadiusGlobalCSR` 阶段 3 的扇入是 `40·C·4 B = 160 KB/核`
  （L3854–L3885：5 次 `8·C·4 = 32 KB` DMA + 40 次 1024 lane `Add`），**与 `gp` 无关、只与 `C=1024` 有关**。
  对 c3 这种 `n/C = 16 点/格`、`h < k` 的形态，`C` 降到 256/128 只让阶段 5 的候选从 `9n/C = 144` 涨到 576/1152 点/查询
  （仍远小于全扫 16384），却把扇入砍到 **40/20 KB/核**。这是**唯一一条既改算法又不碰扫描序**的路。
- **B**：`RadiusCsrPrefixVec` 现在对 `C` 个 lane 做前缀；若阶段 3 选 `C=256`，前缀长度同降 4×，与前一条同源。
- **C（不要做）**：`G=16/C=256` 或 `G=64/C=4096` 的"整体换档"——前者阶段 5 ×4、后者扇入 640 KB/核，都不成立。

## 8. 复现命令

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2086-c3-roww --parent=ops/radius/v2072-t11-combo
python -X utf8 -B build/v2086_gate/gate_v2086_c3.py          # 16 例，1 s
python -X utf8 -B build/v2086_gate/probe_trigger.py          # 前缀触发律
python -X utf8 -B build/v2086_gate/gate_v2086_csr.py         # 45 例扩展矩阵（含 c3 十例）
```
