# v2547-c7forge —— c7 薄路径「逐查询窄体 op → 整批宽体 op」：净删 4 条向量 op

> 只改 c7（`DD==3 ∧ FP16 ∧ SMALL_US`）。未发炮：**本包无 sid**。

## 1. 血统与自检

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2523-c4dbl`（整目录复制，未改其它三个文件） |
| 血统 `op_kernel/radius.cpp` md5 | `4fa010aeff5dc90dec3d899bebf56e37` |
| 本包 `op_kernel/radius.cpp` md5 | `60cab5687ccc72c19ec91d0388797aa5` |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | **逐字节相同**（md5 自检 `same = True ×3`） |
| 换行/编码 | `CRLF=0`、裸 `CR=0`、控制字符=0、`U+FFFD=0`、末尾 LF=True（`LF-only`） |
| 四文件总量 | **379 167 B** < 390 KB 上限 |
| UB | **一个字节没动**：没有新缓冲、没有改任何 `oXxx` 偏移，`uEnd` 不变（以下改动全部在既有 `tmpf` / `qv` 上做） |

血统包八格读数（`v2523-c4dbl`，2026-12-05 台账）：c1 6.887 / c2 7.000 / c3 66.439 / c4 415.463 /
c5 196.578 / c6 184.527 / **c7 7.300** / c8 7.240 ⇒ 均分 38.02；最新一发 c7 读数 **7.284 µs**，
`tbest(c7) = 5.197`。

## 2. 唯一变量（`文件:行`，before → after）

唯一的机制：**把「每查询一条窄体向量 op」合并成「整批一条宽体向量 op」**。两处都是同一机制、同一文件、
同一函数（`RadiusSmallDirect`）、同一个 `FP16 && DD == 3` 编译期门，因此不拆成两炮（§4 已逐条论证
两者不能单独生效：单拆任一处都只删 1~3 条，拆两处才把「预填」和「`qv` 播种」两条都吃完）。

### 改动 ①（主）：尾部空槽预填 `rem` 条窄 `Duplicate` → 1 条宽 `Duplicate`

文件 `ops/radius/v2547-c7forge/op_kernel/radius.cpp`

**before**（血统包 L2692–2697，在 `for (int32_t t = 0; t < rem; ++t)` 体内 ⇒ 每批执行 `rem` 次）：

```cpp
            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
```

**after**（本包 L2692–2705 循环体只留 `segA` 支 + **L2706–2715** 整批一条宽预填）：

```cpp
            if constexpr (FP16 && DD == 3) {              // L2692
                if (segA) { Duplicate(cS[...], -1.0f, kk8i); }
            } else {                                       // 其它 7 格：原样保留
                if (!segA) { Duplicate(tmpf[t * asw], -1.0f, kk8i); } else { Duplicate(cS[...], -1.0f, kk8i); }
            }
        }
        if (!segA) {
        if constexpr (FP16 && DD == 3) {                   // L2707
            Duplicate(tmpf, -1.0f, (uint32_t)tl);          // L2713  ← 1 条覆盖 [0, rem*as)
        }
        PipeBarrier<PIPE_V>();
```

### 改动 ②：`qv`（魔数链的「查询号」向量）`nq` 条窄 `Duplicate` → 播种 + 倍长 `Adds`

**before**（血统包 **L2816–2818**）：

```cpp
    for (int64_t q = 0; q < nq; ++q) {
        Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);
    }
```

**after**（本包 **L2831–2845**）：

```cpp
    if constexpr (FP16 && DD == 3) {
        Duplicate(qv, (float)(int32_t)(qs0 + 1), (uint32_t)kk8i);      // 播 1 个块
        PipeBarrier<PIPE_V>();
        for (int64_t sp = 1; sp < nq; sp <<= 1) {                       // 倍长：与 L2510 造表循环同一写法
            const int64_t cnt = ((nq - sp) < sp) ? (nq - sp) : sp;
            Adds(qv[(uint32_t)(sp * (int64_t)kk8)], qv, (float)(int32_t)sp, (int32_t)(cnt * (int64_t)kk8i));
            PipeBarrier<PIPE_V>();
        }
    } else { /* 原样 nq 条 Duplicate */ }
```

## 3. 为什么是提速：价目律 + 逐 op 对账

价目律（`LEDGER_1205.md` §3，`arith23` 校准）：**一条向量 op 的价 = `max(73 cycle, 字节/231.5)`**。
c7 薄路径的 `kk8 ∈ [8, 64]`（`cS` 一行宽 32~256 B），`tl = rem*as = 4×512 = 2048` lane（8 192 B ⇒ 35 cycle）
⇒ **窄体 32 lane 与宽体 2048 lane 同价 73 cycle**。于是这四处合并**不引入任何 setup op**：

| 项 | 核内 `nq=4`（17 核，临界路） | 核内 `nq=3`（3 核） |
|---|---|---|
| 预填：`4 → 1` / `3 → 1` | **−3 op** | −2 op |
| `qv`：`4 → 1+2` / `3 → 1+2` | **−1 op** | 0（3 → 3，平） |
| 合计 | **−4 条向量 op** | −2 条 |

bottleneck 核（`q0 = ⌈m·bid/20⌉`，`m=77` ⇒ 17 核 `nq=4`、3 核 `nq=3`，见 §7）逐批 4 条 → 1 条，故：

* 每条 73 cycle ⇒ **−292 cycle**；判题机 ≈1.8 GHz ⇒ **−0.162 µs（−2.2 %）**
* 若按机身实测有效价（本函数约 41 条 op 摊 2.6 µs ≈ 115 cycle/op）⇒ **−460 cycle ⇒ −0.255 µs（−3.5 %）**

## 4. 等价性论证（为什么输出逐位不变，且不可能动别的七格）

1. **预填的覆盖是超集、且多出的段永不被读**：`[0, tl)` 覆盖每个槽的整宽 `asw`；`GatherMask` 只覆写
   每槽前 `H` 格（`H` = 命中数，可 > `kk8`），其余保持 `-1`；发布 `Adds(cS[rowOff], tmpf[t*asw], 0, kk8i)`
   只读每槽**前 `kk8` 格** ⇒ 多填的 `[kk8, asw)` 段是死数据。**没有改任何比较、没有改任何求和次序、
   没有碰 `r2` 判据** ⇒ fp16 1e-3 贴边处一个舍入都没动。
2. **`qv` 倍长逐 lane 相等**：`qv` 的语义是 `qv[q*kk8 + i] = qs0+q+1`。播种块给 `q=0`，第 `sp` 轮
   `Adds(qv[sp*kk8], qv, sp, cnt*kk8)` 把 `qv[q*kk8]` 变成 `qs0+q+1+sp` 恰为第 `q+sp` 块所需值
   （`cnt = min(sp, nq-sp)` 保证越界不写、读段不与写段重叠）⇒ 逐 lane 与旧循环**完全相同**。
3. **WAR/RAW**：播种与每轮倍长后各一道 `PipeBarrier<PIPE_V>()`（与既有造表循环 L2510–2516 同写法）；
   宽预填之后仍沿用原有的一道 `PipeBarrier<PIPE_V>()`（预填 → `GatherMask`），且它仍排在上一批发布
   后的 `PipeBarrier<PIPE_V>()`（"读 `tmpf` ⇒ 下一轮覆写"）之后 ⇒ 多批情形同样安全。
4. **编译期门只对一格成立**：`RadiusSmallDirect` 只在 `if constexpr (SMALL_US)`（L6095）里被调用
   ⇒ `SMALL_US == 0`（c3/c4/c5/c6 四个 ms 格）**根本不实例化它，生成指令逐字节不变**；
   `SMALL_US == 1` 时 `<DD,FP16>` 的实例只有 `c1=<3,false>`、`c2=<2,false>`、`c8=<2,true>` ⇒
   `if constexpr (FP16 && DD == 3)` 对它们全部为假，走 `else` 支 = **原代码逐字**。
   `<3,true>` 在 `SMALL_US=1` 下只由 c7 用到（c7 与 c1 同 shape 只差 dtype）⇒ **只有 c7 的指令流变了**。

## 5. 两道门（全新跑的，日志尾巴逐字）

### 门 ① `python -X utf8 -B build\v2202_suite\run_suite.py v2547-c7forge` ⇒ **34/34 PASS**

```
c4-d2k64-f32             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     56 ms
c5-d3k64-f16             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     53 ms
c6-d2k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     36 ms
c7-d3k8-f16              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     35 ms
c7-d3k8-f16              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     36 ms
----------------------------------------------------------------------------------------------------------------
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.45 s + 运行 0.15 s
总编译 12.38 s + 总运行 2.17 s
RESULT: PASS
```

### 门 ② `python -X utf8 -B build\uslean2\harness_uslean32.py v2547-c7forge --bns=40` ⇒ **102/102 PASS**

```
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 4.0 s
RESULT: PASS  （4.3 s）
```

逐核计数（本包 `--bns=40` 全量日志里 `薄路:call=40  ok=40` 的 c7 类用例，`ok=B/B` 与 `Σnq==m` 逐行体检）：

```
f16-n128      b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m   36 ms
f16-n1024     b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m
f16-n2048     b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m
f16-n512      b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=42/42 ==m   (D=2 对照组)
```

### 附加检查（非门，用来证明「新机制真的被执行了」）：`--bns=20 --only=f16`

判题 µs 四格 `blockDim=20`、`m=77` ⇒ **每核 3~4 条查询**。这一档本地只有 `--bns=20` 能造出来：

```
f16-n128               b20 PASS ok=20/20 空核 0 cov=OK    tok=OK   薄路:call=20  ok=20  Σnq=75/75 ==m  243 ms
f16-n512               b20 PASS ok=20/20 空核 0 cov=OK    tok=OK   薄路:call=20  ok=20  Σnq=42/42 ==m   44 ms
f16-n2048              b20 PASS ok=20/20 空核 0 cov=OK    tok=OK   薄路:call=20  ok=20  Σnq=75/75 ==m   53 ms
f16-n1024              b20 PASS ok=20/20 空核 0 cov=OK    tok=OK   薄路:call=20  ok=20  Σnq=75/75 ==m   37 ms
用例 6/6 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 0.5 s
RESULT: PASS  （0.5 s）
```

**哪些本地用例真的执行了新机制**（`FP16 ∧ DD==3` ⇒ `if constexpr` 真支）：

| 用例 | 形状 | `bn` | 每核 `nq` | 走的哪条 |
|---|---|---|---|---|
| `f16-n128` | n=128, m=75, **D=3, k=32, fp16** | **20** | **3~4** ⇒ `rem=4` | **新支**（改动① 4→1、改动② 4→3） |
| `f16-n1024` | n=1024, m=75, **D=3, k=8, fp16** | **20** | **3~4** ⇒ `rem=4` | **新支** |
| `f16-n2048` | n=2048, m=75, **D=3, k=32, fp16** | 20 | 3~4 | **新支** |
| `f16-n128/1024/2048` | 同上 | 40 | 1~2 ⇒ `rem=2` | 新支（2→1、平） |
| `c7-d3k8-f16` | 题面 c7 名 | 1 / 40 | 1 / 1~2 | 新支（薄路径闸在 `bn=1` 时 `nq>16` ⇒ 走厚路径，只在 b40 生效） |
| `f16-n512` | D=**2** | 20/40 | 1~4 | **else 支**（对照：证明门没漏） |

⇒ 判题 c7 的单核形态（`rem=4`，`nq=4`）在本地 `--bns=20` 上**被真实执行且 golden 逐字节相等**；
`kk8=8` 与 `kk8=32` 两档都覆盖（`f16-n1024` vs `f16-n128`）。

## 6. 预期读数与预登记判据

### 预期（两列）

| 口径 | Δµs（c7 单格） | Δ单格分 | **Δ均分** |
|---|---|---|---|
| 价目律 73 cycle/op（保守） | **−0.162** | 54.57 → 56.25 | **+0.210** |
| 机身有效价 115 cycle/op | **−0.255** | 54.57 → 56.92 | **+0.294** |
| **反证情形**：4 条窄 `Duplicate` 本来就被流水线重叠 | **≈ 0** | 不动 | **0** |

（四步复算：`t=7.284` ⇒ `r=1.40158` ⇒ `ln r=0.33760` ⇒ `÷0.405465=0.83262` ⇒ `+1` ⇒ `54.57`；
`t=7.124` ⇒ `56.25`；`t=7.064` ⇒ `56.92`。）

**⚠️ 必须明说的两点**：(a) c7 单格重复性 **±0.15 µs**，本包预期 −0.16 µs **就在噪声边缘**
⇒ 单发读不出来，不许拿单发读数当证据；(b) 因此本包**不单独构成一发**（台账纪律：预期增益 > +0.5 均分才发），
它是 c7 封套的一个**零风险组件**（删除的是纯冗余指令，最坏情况是 0，不可能变慢）。

### 预登记判据（发炮前已写死）

* **成功**：c7 ≤ **7.12 µs**（Δ ≤ −0.16）且八格 `Pass`；同时 c1/c2/c3/c4/c5/c6/c8 的 |Δ| ≤ 0.05 µs
  （它们指令流逐字节不变，任何移动都说明门漏了）。
* **负结果/反证**：c7 ≥ **7.28 µs**（不动或更慢）⇒ 「窄体 op 同价 73 cycle、独立 op 不重叠」这条前提被推翻，
  本机制归零，**不许**再为其它的「多条窄 op 合并」型改动花额度。
* **噪声**：`7.12 < c7 < 7.28` ⇒ 判为不可分辨，必须**叠在其它 c7 改动里一起测**，不许单独宣称收益。
* **一票否决**：任何格 `WA` / `RE` / `Compile Error`、或 c7 精度「贴边」计数增加 ⇒ 立即作废本包。
* **不许**用本包去解释任何 > 0.5 均分的收益。

## 7. 结构事实（供后来者复用，本包没有改它们）

* c7 单核 `nq`：`q0=⌈77·bid/20⌉` ⇒ 17 核 4 条、**3 核 3 条（`bid ∈ {6,13,19}`）**，`Σnq = 77 = m` ✓（本地 `Σnq==m` 同式）。
* `Tb = min(4, NBB/as) = 4`（`NBB=4096`、`as=512`）⇒ `nq ≤ 4` 的核**恒只 1 批**，`rem = nq`。
* `al = 448`、`as = 512`、`tl = 2048`；`tmpf` 容量 `NBB = 4096` float ⇒ `tl ≤ NBB` 恒成立。
* 本包**没有**碰：薄路径闸、`blockDim`、UB 布局、`segA` 支、`DD==2` 支、`.kk8 != .kk` 慢尾、入口段。

## 8. 变异体自证（新分支**真的被执行**）＋ 干净复跑

### 8.1 两道门的覆盖能力不一样 —— 必须用变异体验

`run_suite.py`（门①）对本包的两处改动**完全没有区分力**（两个变异体都 34/34 全绿）；
`harness_uslean32.py`（门②）对两处都有区分力。⇒ 本包的正确性证据来自**门② + golden 逐字节**，
不能拿门①的绿当证据。

| 变异体（一次性改动，跑完即还原） | 破坏了什么 | 门① `run_suite` | 门② `--bns=40` |
|---|---|---|---|
| **A** 宽预填 `Duplicate(tmpf, -1.0f, (uint32_t)tl)` → `(uint32_t)kk8i`（只填第 0 槽） | 改动① 的**覆盖范围** | **34/34 PASS**（零覆盖） | **97/102 FAIL**：`full-n128` `f16-n128` `f16-n2048` `f16-n1024` DIFF |
| **B** `qv` 倍长 `(float)(int32_t)sp` → `(float)(int32_t)(sp + 1)` | 改动② 的**语义**（倍长步长） | **34/34 PASS**（零覆盖） | **99/102 FAIL**：`full-n128` `f16-n2048` `f16-n1024` DIFF（`got(3,8) gold(2,8)` 型偏移） |

⇒ 两处都在本地**真执行**；`f16-n*`（`D=3 ∧ fp16`）就是覆盖它们的用例。变异体 A 的失败正好落在
「`[kk8, asw)` 那段必须也是 `-1`」这条**等价性论证的另一半**上：不是"多填没人读"这么宽松，
而是**少填就会漏 `rem−1` 个槽** —— 这正是本条改动唯一的正确性支点。

### 8.2 干净复跑（避开并发抢 `_out/` 的那一次）

`v2202_suite` 与 `uslean2` 都把所有输出写进**同一个** `build/v2202_suite/_out/`；并发期间别人撞出过
`PermissionError`（`v2543` 那一发）。本包最终证据是下面这一次**单独**跑（前面没有别的门禁在跑）：

```
backup md5=60cab5687ccc72c19ec91d0388797aa5
start 2026-12-05 12:45:53
SUITE_EXIT=0
USLEAN_EXIT=0
end 12:46:31
用例 34/34 PASS
RESULT: PASS
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 3.9 s
RESULT: PASS  （4.1 s）
```

`op_kernel/radius.cpp` 在跑门禁前后 md5 均为 `60cab5687ccc72c19ec91d0388797aa5`（= 上面这份交付态），
`CRLF=0`、裸 `CR=0`、控制字符=0。**变异体跑完后已按字节还原并用 md5 逐字节核对**（`match_good=True`）。

> ⚠️ 留给后来者的一条坑：本仓的文本 `edit` 工具在多行替换收尾带 `        }` 的块时，
> 曾把收尾的 `}` **重复插了一行**（文件仍能过"看起来对"的肉眼检查，但 `if (!segA) {` 被提前闭合，
> 编译报 `error: 'else' without a previous 'if'`）。⇒ 改完这类块必须**跑门禁**，并且
> `wc -c / md5` 与上次通过的态**对得上**才算改完。

### 8.3 与 fp16 结构封锁的关系（`lead` 2026-12-05 通报）

本地桩 `build/research/2dtile/shim2dt.h` 的 `struct half` **没有任何算术运算符** ⇒ 对 `half` 做
`>`/`+`/`-`/`*` 一律编译失败（`v2545-c5forge` 就死在这一点上）。**本包完全不碰它**：
两处改动只对 `float` 张量（`tmpf` / `qv`）做 `Duplicate` 与 `Adds`，`qv` 的初值走
`(float)(int32_t)(qs0 + 1)`（先转有符号整数再转浮点，遵守 AICore 禁 `unsigned↔浮点` 强转）；
`half` 在本包里仍然**只做搬运与 `Cast`**，与本包改动前逐字节一致。⇒ 这道封锁对 c7 这条路**不构成障碍**。
