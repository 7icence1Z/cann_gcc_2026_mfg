# agent_audit：29 个 subagent 交付物的清点 / 去重 / 决策价值筛查

> 只读审计，2026-11-17 00:10（Asia/Shanghai）。**零提交、零 git**，只写本文件。
> 口径：不重做研究，只判"这份结论今天还能不能用"。与主办人给的现状不一致处一律标"已被真机推翻/已被采纳"。
> ⚠️ 两个限制先声明：① 派单记录**不在仓内**（`team_task_list` 为空、无 agent 日志、文档多数不署名）⇒ 下表"派它的 agent"列只写文档**自称身份**，其余写**未留档**；② 29 个 agent 的产出**不止文档**，最高价值的三件是代码包（v43/v110/v111），文档只是它们的旁注。
> `ops/radius/SHOTS.md` **不存在**；等价物是 `ops/radius/LEDGER.md:382-390` 的「00:00 发射顺序」。

## 1. 交付物清单

| 文件（按产出时间） | 派它的 agent | 一句话结论 | 状态 |
|---|---|---|---|
| [repo-distillation.md](../repo-distillation.md) | `rev-compile`（自称） | 该做的是「证据→门禁脚本」，不是新文档；A1–A4 四条门禁 | **已被采纳**（`tools/pre_submit.py` 即其落地） |
| [final-repo-study.md](../final-repo-study.md) | 未留档 | 决赛仓是**另一道题**；可迁移的是"一行=一条指令"+热路径零固定开销 | 仍有效，但 #1/#2 两处与 newer 文档冲突（§3.7/§3.5） |
| [speedup-playbook.md](../speedup-playbook.md) | 未留档 | 唯一进 2× 的是 V1 内层扫描向量化；先花一发做 12 B 拆包探针 | **已被采纳**（V1 已由 v110-vec 实现，且**绕过了**它要求的探针） |
| [web-hunt.md](../web-hunt.md) | 未留档 | `ignore_same_index` = 全局序号判据，且剔除在 `count++` **之前** | 判据部分**已被采纳**；§7.2 四组合矩阵**已被真机吸收**（§3.2） |
| [case-data-hunt.md](../case-data-hunt.md) | 未留档 | shape/attr/`impl` 6 层封锁，拿不到；别再挖 | 仍有效（唯一被验证"此路不通"的交付物） |
| [robustness-matrix.md](../robustness-matrix.md) | 未留档 | v25 的 9 条边界本地全绿 | **重复冗余**：审计对象 v25 已被 v97/v102/v111 取代 |
| [golden-recon.md](../golden-recon.md) | 未留档 | 最佳拟合 = `impl_xbatch`（批号取 `ptr_x`、窗 `[px[b],px[b+1])`、剔全局 `j==i`），模型 1.0000 | **最新且有效**（v111 就是它）；仅 `:202` 一句错（§3.1） |
| [us_roofline.md](us_roofline.md) | 未留档 | 标量已贴天花板，只有向量化能进量级 | 方向有效；"最多 10~20%" 已被 us_engineering 的标量预筛挡住（§3.8） |
| [vector_api.md](vector_api.md) | 未留档 | 钉死 9.0.0 真实 API 面 + 5 个坑；x 93.75 KB 可常驻 UB | 大部分有效；`:315`（Gather 元素域）**已被 v110 实证推翻**（§3.9） |
| [robustness_matrix.md](robustness_matrix.md) | `contract-audit`（自称） | v102 唯一的赌注是"全量窗"，且**本地 0/519 不是 oracle** | 仍有效（唯一敢说"没有独立契约用例"的审计） |
| [us_engineering.md](us_engineering.md) | 未留档 | 42.510 = 31.6 扫描 + 10.9 固定；**13 行手段只有 2 行值得做** | **最新最硬，当前最高决策价值**（§2 的"标量预筛""tiling 直读"两条出自它） |
| [refs_others.md](refs_others.md) | 未留档 | `refs/others` 两份其实是一份 pinv，944 KB，只能抄手法 | 仍有效（边界清楚，无过时） |
| [judge_economics_econ2.md](judge_economics_econ2.md) | 未留档（同题独立版） | time_us 口径 / 10.893 拆账 / 投入顺序 | **重复冗余**：主文件已覆盖，且自己声明"冲突以主文件为准" |
| [judge_economics.md](judge_economics.md) | `judge-economics`（自称） | 计量经济学：1~2 bit/发、50 发/天、连射计划 | 部分有效（**配额结论是权威**；§4.3 连射计划已过时，§3.11） |
| `ops/radius/v43-pxbatch` | 未留档 | 批号改 `ptr_x`、不剔除（`impl_xbatch_noexcl`，模型 .9735） | **未提交**（golden-recon 建议先交它，被跳过） |
| `ops/radius/v110-vec` | 未留档 | 全量向量路径，目标 13~16 µs，645 例 0 不一致 | **未提交**（唯一能改量级的一件，!） |
| `ops/radius/v111-xbatch-skip` | 未留档 | v43 + 恢复**全局**剔除（= 下一枪） | **待交**（门禁 519/0，NOTES 已写好读法表） |

## 2. 仍然会改变决策的结论（12 条）

### A. 对「用例 2 语义」

1. **下一枪就是 v111-xbatch-skip，不要再重新设计**——`ops/radius/v111-xbatch-skip/NOTES.md:32-39` 已给决定性读法表（≥0.95 收工 / 0.7–0.95 换右端 / ≈0.5 弃 `ptr_x` 轴）。
   动作：**直接交 v111**，并用同一发反证 `ops/radius/LEDGER.md:294`「剔除越少越好」这条旧结论。
2. **剔除判据必须是"全局 `j == i`"，且发生在 `count++` 之前**（被剔除项不占 K 名额）——[web-hunt.md:131](../web-hunt.md#L131)、[web-hunt.md:152](../web-hunt.md#L152)（上游内核原文）。
   动作：保持 v111 的写法；**不要**回退到 v22 的"不剔除"（model 0.558 已被 0.56875 实测否掉，[golden-recon.md:12](../golden-recon.md#L12)）。
3. **`golden-recon.md:202` 那句"xbatch 配下全局 `j==i` 与批内序号剔除恒等"是错的**，只在 `bx==yb` 成立——[v111/NOTES.md:12-14](../../ops/radius/v111-xbatch-skip/NOTES.md#L12-L14) 已用"用例 2 实测 `bx≠by`"修正。
   动作：若照 `:202` 简化条件表达式，v111 会退化成剔 `j == i + (xb−yb)`，等于白交一发。
4. **用例 2 的 precision 跨提交不可比**（数据每发重随机）——[LEDGER.md:319](../../ops/radius/LEDGER.md#L319)、[v111/NOTES.md:38-39](../../ops/radius/v111-xbatch-skip/NOTES.md#L38-L39)。
   动作：判据只用"是否 Pass"；**别把 0.56875 当门槛**——台账自己就有更高的 v84 = 0.66875（[LEDGER.md:325](../../ops/radius/LEDGER.md#L325)、[:391](../../ops/radius/LEDGER.md#L391)），主办人手上的"最好 0.56875"是局部口径。
5. **v43-pxbatch 从未提交 ⇒ v111 一次改了两处（px 批号 + 恢复剔除），若落 ≈0.5 无法归因**——[golden-recon.md:195](../golden-recon.md#L195) 原本要求"先交 v43"。
   动作：v111 若落在 0.7~0.95 或 ≈0.5，补交 v43 一发做单变量分离（成本 1 发，换来 1 bit）。
6. **`web-hunt` §7.2 的 A/B/C/D 四组合实验矩阵不必再打**（[web-hunt.md:463-477](../web-hunt.md#L463-L477)）——真机已把四格问完：v97(=A) 0.4875、v81(≈B) 0.16875、v22(py 批号不剔) 0.56875。
   动作：真实主因轴是"批号来自 `px` 还是 `py`"（[golden-recon.md:9-13](../golden-recon.md#L9-L13)、[:46](../golden-recon.md#L46)），别再花 4 发复验那两根轴。

### B. 对「µs 提速」

7. **v110-vec 已写好并门禁全绿、却没有任何提交记录**——目标 13~16 µs（[v110/NOTES.md:12-13](../../ops/radius/v110-vec/NOTES.md#L12-L13)），且它的读数表自带"Tier A 没触发"的判别（[:20](../../ops/radius/v110-vec/NOTES.md#L20)）。
   动作：语义包之外**并行**交 v110；用例 1 仍 Pass 时它的 `time_us` 是唯一能验证"向量化=量级"的读数，还顺带定 `N`（us_roofline 的三个未知数之一）。
8. **一行标量预筛 `if (fabs(x0 - y0) > r) continue;` 估 −8~−13 µs，零 API 风险，全仓没有任何变体做过**（`grep -r "fabs" ops/radius` 无命中）——[us_engineering.md:320](us_engineering.md#L320)、[:332-333](us_engineering.md#L332-L333)。
   动作：这是零风险备胎里最值的一条；标注为【推断未实测】，与 v110 分开交（否则无法归因）。
9. **tiling 直读不值得做**：44 B 结构体 ≈ 一条 64 B cache line，收益 0±0.05 µs —— [us_engineering.md:34](us_engineering.md#L34)、[:322](us_engineering.md#L322)。
   动作：**不要**为它占一发（与 speedup-playbook V4、final-repo-study #2 的"1~5 µs"直接冲突，见 §3.5）。
10. **`Gather` 的 `srcOffset`/`srcBaseAddr` 是字节域，不是元素域** —— [v110/NOTES.md:46-50](../../ops/radius/v110-vec/NOTES.md#L46-L50)（`refs/others/.../linalg_pinv.cpp:63-67` 实证，两处都显式乘 4）。
    动作：照 [vector_api.md:315](vector_api.md#L315) 的"元素偏移"写必错；索引表存 `e*DD*4`，三列共用一份、靠 `srcBaseAddr = 4/8` 取。
11. **`DataCopy(count)` 会静默向下取整到 32 B；尾块必须向上取整到 8 个 fp32** —— [vector_api.md:309](vector_api.md#L309)、[:614-615](vector_api.md#L614-L615)、[v110/NOTES.md:52-53](../../ops/radius/v110-vec/NOTES.md#L52-L53)。
    动作：`y`=900 B 必丢最后一个点（`vector_api.md:326`）；本地桩全绿、真机必 WA——这类尾巴是 v110/v111 唯一的高危区。
12. **"搬进 UB"本身不省，省的是"一次搬、多次复用"**：x = 93.75 KB 可常驻，当前每查询从 GM 直读 ⇒ M=75 时 **75×96 KB = 7.2 MB GM 读** —— [vector_api.md:325-333](vector_api.md#L325-L333)、[us_engineering.md:122-137](us_engineering.md#L122-L137)。
    动作：这是 v110 之外仍未被采纳的独立收益（L2 常驻/前置搬运），且它不依赖任何新 API。**10.893 µs 的构成至今无人拆开**（[us_engineering.md:308](us_engineering.md#L308)、[judge_economics_econ2.md:13](judge_economics_econ2.md#L13)）⇒ 想碰 9.16 之前先测空 kernel。

## 3. 互相矛盾 / 已过时的结论（点名 + 以谁为准）

1. **`golden-recon.md:202` vs `v111/NOTES.md:12-14`** — 以 **v111 NOTES** 为准：`bx≠by` 时"全局"与"批内"不等价（真机 8 位探针实测用例 2）。理由：NOTES 是对 `golden-recon` 的**定点修正**，且改了代码。
2. **`LEDGER.md:340-342`「golden 不用 `ptr_x` 定窗口 / 唯一自洽读法=全量窗」 vs `golden-recon.md:9-13`（窗口 = `[px[b],px[b+1])`）** — 以 **golden-recon** 为准：v97（全量窗 + 全局剔除）实测 **0.4875**，直接否掉 `LEDGER.md:386` 的"预期 1.0"；且 `robustness_matrix.md:13` 早就指出该结论与 v84 的 Pass 冲突。**`LEDGER.md:338-342` 应整节降级为"已推翻"。**
3. **`LEDGER.md:242`「每小时 50 次」 vs `judge_economics.md:302`「每天 50 次，`reset_at`=UTC16:00=北京 00:00」** — 以 **judge_economics** 为准（有 `【规则】` 原文 + 线上返回体；它自己也点名 `LEDGER:242` 是误读）。这条错误会让人**按小时规划连射**，代价是全天真配额。
4. **`LEDGER.md:317`「配额 50/50 用尽」 vs `judge_economics.md:304-305`「`remaining` 可直接读，当时至少还剩 27」** — **未裁定**。动作：以后只看返回体的 `remaining`（`judge_economics.md:304`），不要凭"用尽了"的印象推迟发射。
5. **tiling 直读：`us_engineering.md:34`（0 µs） vs `speedup-playbook.md:108-111`（1~3 µs）与 `final-repo-study.md:96,111`（~3 µs、"对半"的一环）** — 以 **us_engineering** 为准：它的算术可当场验（44 B ≈ 1 cache line），官方"µs 级"针对大结构。`final-repo-study` 那句是把别人的 44 B 当成了"每次启动都付的钱"。
6. **输出初始化：`speedup-playbook.md:99`（V2 −3~4 µs） vs `us_engineering.md:38,325`（已摊平 −0.1~−0.3，且有 32 B 越界风险、明确"不做"）** — 以 **us_engineering** 为准（未实测的一方不许占预算）；v04 的 10.893 已含填 -1 的成本。
7. **`final-repo-study.md:110`「blockDim 8→40 ~5×，唯一能解释差 5 倍」 vs `speedup-playbook.md:48`（E1/E2 官方互相反调）与 `us_engineering.md:36,279`（0~−3 µs，向量化之后再扫）** — **未裁定，且底层事实都没人核**：现在那个 8 到底是 `m=8` 还是 `GetCoreNumAiv()` 返回 8，`speedup-playbook.md:102-103` 与 `us_engineering.md:310` 都说没人知道。动作：host 侧一次 `SetBlockDim` 探针即可定，别当作"差 5 倍"的依据。
8. **`us_roofline.md:39-40`「标量没有余量，任何优化最多 10~20%」 vs `us_engineering.md:320`（标量预筛 −8~−13 µs ≈ 20~30%）** — 以 **us_engineering** 为准，但两者都没实测；`us_roofline` 的"N≈8000"本身就是反解估算（`us_roofline.md:83`）。
9. **`vector_api.md:338-340`「c1 那个洞是固定开销，向量化不解决」 vs `us_engineering.md:14-26`（扫描占 74%，固定只有 10.893）** — 以 **us_engineering** 为准（v04/v89 两次实测），且它已把这条写进 `us_engineering.md:24-25`。
10. **门禁命令：`LEDGER.md:362`「必须带 `RADIUS_FULLSKIP=1`」 vs `v111/NOTES.md:49-50`「跑 v111 必须**不**设」** — 以**变体**为准。这不是文档错，是**条件依赖**：带 `FULLSKIP=1` 会把 v111 的切批整个关掉 ⇒ 假绿（[v111/NOTES.md:50](../../ops/radius/v111-xbatch-skip/NOTES.md#L50) 记为"白查 20 分钟"）。
11. **连射计划：`judge_economics.md:316-322`（前 5 发 = v97/v99/v98/v101/v102） vs `golden-recon.md:195-205`（先 v43、再 v47/v111）** — 以 **golden-recon** 为准：econ 的方案写于 px 轴发现之后却没有并入，且第 1 发（v97）已被真机否掉。另：主办人的"00:00–09:00 间隔 ≥30 min"与 `judge_economics.md:309`"20 发 40~60 min 打完"直接冲突 —— **09:00 前该计划不可执行（9 h 最多 18 发）**。

## 4. 明显没人认领的空白

1. **`us_engineering.md:271-279` 的探针序列 ①–⑤ 一个都没做**（`ops/radius/` 无 v104–v109 目录）：空 kernel 计时边界、分块 DMA 吞吐、tiling 直读 A/B、核数扫——全部悬空，而 §3 的多条冲突都要靠它们判。
2. **已门禁未提交的包至少 4 个**：v110-vec、v111-xbatch-skip、v100-quadrant、v99-selfpair（v97 是 00:00 唯一发出的）。v43-pxbatch 更是一直没交。**"下一枪"其实有 5 个候选，但没有一份文档做过优先级仲裁**（本文件 §2 的 A5 与 B1 是补上的）。
3. **"本地 0/519 / 645 例全绿"不构成语义证据**：参考实现是我们自己写的、与内核同义（[robustness_matrix.md:15](robustness_matrix.md#L15)、[v110/NOTES.md:74](../../ops/radius/v110-vec/NOTES.md#L74)）⇒ AGENTS §6 要求的"每条契约一个独立本地用例"至今**没有任何交付物认领**。
4. **`case-data-hunt` 承诺的两条替代路径只走了一条**：`precision_ratio` 侧信道已被采纳（v04 的 582=2H 就是它），但 `case-data-hunt.md:353-355` 的"34 队 × 8 用例时间反演定 `M·N`"**没人做过**——而 `us_roofline.md:83` 与 `us_engineering.md:308` 都把 `M·N` 列为头号未知数。
5. **`vector_api.md:595-596` 的 Compare→GatherMask 探针（未核实清单第 1/2 项）没做**，但 v110 用 `WholeReduceMax` gate 绕开了 ⇒ 可以正式宣布"方案 A 废弃"，省掉两次探针。
6. **`GetCoreNumAiv()` 线上到底返回几**（`us_engineering.md:310`）——影响 §3.7 的判定，一发 host 探针即可，无人认领。
