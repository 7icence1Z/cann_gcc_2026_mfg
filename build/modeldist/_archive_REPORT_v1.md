# 04 Radius 用例 2 —— 竞争假设模型选择（numpy 参考实现）

本文件由 `build/modeldist/sim.py` 单次运行自动生成；正文里的每个数字都来自该次运行
的标准输出（附录 A 全文照录），没有手算、没有插值。复跑：

    python build/modeldist/sim.py > build/modeldist/sim.log

## 0. 结论（先读这段）

**0.1 三支读数不可能来自自然的随机布局。** 在 `r` 扫描 + 「golden 自己候选池每查询 3–5.5 命中」
两条约束下，`iid` / `sorted` / `clustered` 三个布局的 `fill` 上限中位数（full 窗，49 个 case 的中位数）
只有 **102 / 108 / 无带内 r**（满分 160，表 A），离 159 差 50 格以上；147 个自然 case 里 full 窗 C1 通过的只有 **8** 个。
原因是硬的：fill=159/160 要求 99.4% 的查询都凑满 K 个命中，而泊松型数据在均值 ≤5.5 时
凑满率只有 ~80–98%。⇒ **任何能产生这三支读数的 golden，其数据都必须是结构化的**
（每查询命中数近乎确定，且查询自己那一批的近邻极少）。

**0.2 唯一贴得上的语义：suffix 窗 + 按距离取前 K + 索引升序输出。**
490 个（布局, M, K, Bx, By）case × 12 个竞争假设里，同时满足 C1/C2/C3 的有 32 行；
其中把三支读数对到 ±10 格以内的只有距离族。最佳拟合：

| 项 | 值 |
|---|---|
| 假设 | `G_dist_suffix_idxorder` |
| 布局 / 参数 | `planted_sandwich_mix`，M=80, K=2, Bx=4, By=4 |
| 选中的 r | 0.5494（fill=159，均值 3.962 命中/查询） |
| 三支读数（模型） | full=172, suffix=218, closed=57 |
| 实测 | full=162, suffix=224, closed=54 |
| 偏差 | +10, -6, +3（L1=19） |
| u(full,suffix,closed) | 159, 160, 40 |
| 预测 `ours_full_dist_idxorder` | **213 / 320** |

**0.3 scan 族的「通过」是恒等式伪迹，不是候选。** 6 行 plain `G_scan*` 里，
`G_scan_suffix` 与我们的 `ours_suffix` **同窗同算法**，模型必然给它自己那支 320，
而实测是 224；`G_scan_full` 同理给 320 / 实测 162。⇒ scan 族由**读数本身**否掉，
不需要几何论证。（`_localrow1` 行是 row1 坐标系对照，不属于 H_dist。）

**0.4 distorder vs idxorder：索引升序赢。** 同一参数组、同一 r 上：

| 输出顺序 | 三支读数 | L1 vs 实测 |
|---|---|---|
| 索引升序（idxorder） | (172,218,57) | 19 |
| 距离升序（distorder） | (170,202,55) | 31 |

距离升序把 suffix 读数从 218 拉到 202（实测 224），closed 从 57 拉到 55（实测 54）。
⇒ **不要**改距离升序输出；这与 `build/refsdeep/TRUNC_ORDER.md` 的外部结论（索引升序，置信中）一致。

**0.5 对下一炮的直接预测：全量窗是几何赌博，后缀窗是稳健解。** 在最佳参数组上：

| 下一炮的语义 | 混合半径几何 | 本批全近几何 |
|---|---|---|
| 全量窗 + 距离前 K + 索引序 | **213**/320 | **320**/320 |
| 后缀窗 + 距离前 K + 索引序 | 320（= golden） | 320（= golden） |

全量窗那两个预测相差 107 格，而三支实测读数**无法区分**这两种几何。
另外，`ours_suffix`（后缀窗 + **扫描**前 K，即 v115）在混合几何下预测 218/320：
说明「扫描 → 距离」这一改即可把 224 抬到 320，不需要动窗。
⇒ 该发的是 **suffix 窗 + 距离前 K + 索引升序**（v195 的语义），不是新造的全量窗变体。

**0.6 但必须说清楚这个「复现」的条件性。** 最佳拟合布局 `planted_sandwich*` 是我按
「查询自己那批近邻≈0、更早批有一批在 r 内的命中、本批/后批有 4 个近邻」构造的，
它把 C3 的 `u_closed≤54` 与 C2 的 `suffix>full` 同时表达出来；换成 `planted_sandwich`
（更早批命中故意放得更远 0.40–0.50）读数变成 (175,218,57)，L1=22。
⇒ 0.2 的 ±10 格是**条件拟合**：几何参数是我按读数的形状反推的，
它证明「距离族能产生这个模式」，不证明「真实数据就是这个几何」。

## 1. 硬事实（题面/实测，任务书给定，未在此质疑）

- 题面 `04 Radius`：`data/statements.md` raw-LF **L242–L312**（文件是 `\r\r\n` 换行）。
- 语义：`y[M,D]`、`x[N,D]`、CSR `ptr` 切 `Bx`/`By` 批；每查询最多 K 个邻居写入
  `out[2, M*K]` 的 `[i*K,(i+1)*K)`；`out[0,s]=i`、`out[1,s]=j`；空槽 `(-1,-1)`。
- 判分逐元素：`precision = matched/(2E)`，`E=M*K`；**只有 1.0 算 Pass**。空槽 `(-1,-1)`
  与 golden 空槽相等时**也算命中**（这是 `u`/`v` 口径的一部分，见 §3）。
- 被测读数（同一 base、同一 `args_.seg=(td.bx>1)` 门控，只换窗）：

| 我们的包 | 窗 | matched/320 |
|---|---|---|
| `v169-fullscan` | `[0,n)` | **162** |
| `v115-suffixlocal` | `[px[b], n)` | **224** |
| `v202-faithful` | `[px[b], px[b+1])` | **54** |

- 尺度锁定：`E₂=160`、`D₂=320`、golden 填 **159/160**；由 `v202=54` 得 `u_closed≤54`，
  由 `v115=224` 得 `u_suffix≥111`。

## 2. 模型空间与实现

共 490 个 case（10 布局 × 7 个 (M,K) × 7 个 (Bx,By)），每个 case 跑 12 个竞争假设；
`M*K=160`：40x4、80x2、32x5、20x8、16x10、10x16、8x20；`(Bx,By)`：(2,2)、(2,3)、(3,3)、(3,2)、(4,4)、(1,2)、(2,1)。

布局（`x` 的空间结构）：

- `iid`：x ~ U[0,1]^2, batches = contiguous chunks of the iid array
- `sorted`：x sorted by coordinate 0, batches = contiguous spatial stripes
- `clustered`：batch b = one Gaussian cluster, queries near their own cluster
- `planted_uniform`：per-query planted neighbours, batch labels uniform random
- `planted_later`：per-query planted neighbours, labels in [b_x, Bx-1]
- `planted_edge`：planted neighbours, 15% forced into batches < b_x
- `planted_shift`：labels strictly in (b_x, Bx-1]; only the last batch is own
- `planted_sandwich`：3 later-batch hits + 12 *farther* earlier-batch hits; last batch own
- `planted_sandwich_mix`：same as sandwich but earlier-batch hits share the near radius
- `planted_sandwich_far`：near hits (0.20-0.35) later, *strictly farther* hits (0.40-0.50) earlier

golden 候选（12 个）：`G_scan_{full,closed,suffix}`（<=r² 命中按索引取前 K，三种窗）、
`G_dist_{full,closed,suffix}_{idxorder,distorder}`（距离前 K，索引/距离顺序输出）、
`G_scan_pystart`（窗 `[py[b],n)`）、`G_scan_suffix_localrow1` / `G_dist_suffix_localrow1`
（row1 = `j-px[b]`，坐标系对照）。我们自己的四支：`ours_full`、`ours_suffix`、
`ours_closed`（都是扫描前 K）、`ours_full_dist_idxorder`（全量窗 + 距离前 K + 索引序）。

映射与剔除口径：`b_x = min(b_y, Bx-1)`（Bx≠By 时题面未定义；golden 与我们共用，故不是
待判维度）；`j==i` 不剔除（实测 v169/v185 差 2/320，且在植入数据上会随机删掉命中）。

## 3. 方法与验收（C1/C2/C3）

对每个 case：① 用 numpy 算 `D2[M,N]`；② 在 110 个 `r` 上扫描，对每个窗记录
`(fill, mean)`；③ **C1**：要求 `fill ∈ {159,160}` 且 `3.0 ≤ mean ≤ 5.5`，
按 `(fill==159 优先, |mean-4| 小, r 小)` 选一个 r；④ 用同一 r 让 golden 假设与我们的四支
各自产出 `out[2,M*K]`（-1 预填）并逐元素比对，得三支 `matched/320` 与 `u/v` 分解；
⑤ **C2**：`suffix > full > closed`；**C3**：`u_closed ≤ 54` 且 `u_suffix ≥ 111`。

未满足 C1 的组合不进入 C2/C3（表 A/表 B 已计数）；每个 layout/window 的「C1 通过数」
与「带内最大 fill 的中位数」在表 A。

## 4. 关键表

表 A/B/C/D/E/F/G 依次是：C1 可行性、按假设的 C2/C3 汇总、三条件都通过的参数组、
按偏差排序的最近行、`ours_full_dist_idxorder` 预测、distorder−idxorder 差值、
存活参数组的 idxorder/distorder 对照。全文见附录 A，这里只摘三个数：

- 自然布局 C1 通过数（full 窗）：**8** / 147 个 case（iid/sorted/clustered）。
- 存活行总数：**32**；其中 plain scan 族 6（恒等式伪迹）、dist 族 21。
- 最佳 L1：**19**（G_dist_suffix_idxorder，planted_sandwich_mix）。

## 5. 局限与不可越过的边界

1. **构造性**：能通过 C1 的布局（`planted_shift/sandwich/mix/far`）都是植入数据。
   它们的结构参数（更早批命中个数/半径、本批近邻≈0）是我按三支读数的形状搭出来的，
   所以 0.2 的「±10 格」是**条件拟合**，不是独立预测。
2. **`E₂/D₂` 仍是锁定值**：本模拟按 `E=160`、`D=2E=320` 算；若真实 `E=80`，
   所有槽数等比减半（比例结论不变，绝对数不可跨口径引用）。
3. **用例 2 重随机**：AGENTS 记录用例 2 每次提交重随机（同族散布 0.02–0.31）。
   三支读数若来自不同实例，任何单一数据集都不必精确复现它们；本报告按任务书
   「同底座只换窗」的前提处理。
4. **r 选择规则**只是对「生成器把 r 调到 ~4 命中」的一种建模（取 `|mean-4|` 最小）；
   真实 r 落在带内别处时，suffix 窗的距离前 K 读数会移动，`pred` 也会移动（见 0.6）。
5. 未建模：`ignore_same_index` 的自剔除、`Bx≠By` 的别的批映射、KD-tree 遍历序。

## 附录 A：`sim.py` 本次运行完整标准输出

```
====================================================================================================
04 Radius  case-2  competing-hypothesis model selection  (numpy reference)
====================================================================================================
readings (matched/320): full=162  suffix=224  closed=54   E=160  golden fill=159
r grid: 110 points in [0.040, 2.000]; mean-hits band [3.00, 5.50]
layouts: iid, sorted, clustered, planted_uniform, planted_later, planted_edge, planted_shift, planted_sandwich, planted_sandwich_mix, planted_sandwich_far
(M,K) grid: 40*4, 80*2, 32*5, 20*8, 16*10, 10*16, 8*20
(Bx,By) grid: 2,2, 2,3, 3,3, 3,2, 4,4, 1,2, 2,1
golden hypotheses: 12   our implementations: 4

----------------------------------------------------------------------------------------------------
TABLE A  golden fill feasibility (C1): for each layout/window,
         N_valid = cases with a scanned r giving fill in {159,160} and
         mean hits in the band; max_fill_in_band = largest fill reached
         *inside* the mean band (median over the layout's cases).
----------------------------------------------------------------------------------------------------
layout           cases | full     suffix   closed   pystart 
iid                 49 | 3/49@102 1/49@98  6/49@105 2/49@103
sorted              49 | 5/49@108 5/49@105 5/49@107 4/49@108
clustered           49 | 0/49@-1  0/49@-1  0/49@-1  0/49@-1 
planted_uniform     49 | 7/49@107 2/49@85  1/49@39  3/49@105
planted_later       49 | 7/49@108 7/49@108 1/49@55  7/49@108
planted_edge        49 | 7/49@108 4/49@107 1/49@44  4/49@108
planted_shift       49 | 7/49@106 7/49@106 1/49@-1  5/49@108
planted_sandwich    49 | 3/49@101 7/49@108 1/49@-1  2/49@100
planted_sandwich_mix    49 | 2/49@103 7/49@107 1/49@-1  1/49@102
planted_sandwich_far    49 | 11/49@101 7/49@101 1/49@-1  10/49@101

TABLE A2  same, but max_fill_any (no mean-hits restriction) -- shows the
          fill is reachable only by making the query pool very dense.
layout           | full       suffix     closed     pystart   
iid              | 160        160        160        160       
sorted           | 160        160        160        160       
clustered        | 160        160        160        160       
planted_uniform  | 153        123        71         146       
planted_later    | 153        153        103        153       
planted_edge     | 153        141        90         149       
planted_shift    | 153        153        49         150       
planted_sandwich | 160        153        49         160       
planted_sandwich_mix | 160        153        49         160       
planted_sandwich_far | 160        153        49         160       

----------------------------------------------------------------------------------------------------
TABLE B  per golden hypothesis:  C1 = valid (fill 159/160 + mean in band),
         nC2 = order suffix>full>closed, nC3 = u_closed<=54 & u_suffix>=111,
         nALL = all three; best = (full,suffix,closed) with min L1 deviation
----------------------------------------------------------------------------------------------------
hypothesis                    C1   nC2   nC3   nALL | best triple       L1 best params                   
G_scan_full                   52     0    12      0 | (320,247,71)     198 planted_sandwich_far 40x4 Bx3 By3
G_scan_closed                 18     0     0      0 | (204,318,320)    402 iid 80x2 Bx4 By4              
G_scan_suffix                 47    11    16      6 | (199,320,80)     159 planted_sandwich 80x2 Bx4 By4 
G_dist_full_idxorder          52    10    12      2 | (244,313,0)      225 planted_sandwich_far 40x4 Bx3 By2
G_dist_full_distorder         52     8    12      2 | (188,195,66)      67 planted_sandwich_far 40x4 Bx3 By3
G_dist_suffix_idxorder        47    11    16      6 | (172,218,57)      19 planted_sandwich_mix 80x2 Bx4 By4
G_dist_suffix_distorder       47    13    16      6 | (170,202,55)      31 planted_sandwich_mix 80x2 Bx4 By4
G_dist_closed_idxorder        18     0     0      0 | (174,198,198)    182 iid 80x2 Bx2 By3              
G_dist_closed_distorder       18     0     0      0 | (168,196,196)    176 iid 80x2 Bx2 By3              
G_scan_pystart                38     0    12      0 | (316,247,71)     194 planted_sandwich_far 40x4 Bx3 By3
G_scan_suffix_localrow1       47     9    16      5 | (213,215,55)      61 planted_sandwich_mix 80x2 Bx3 By3
G_dist_suffix_localrow1       47     9    16      5 | (179,181,55)      61 planted_sandwich_mix 80x2 Bx3 By3

----------------------------------------------------------------------------------------------------
TABLE C  parameter sets satisfying ALL THREE constraints
----------------------------------------------------------------------------------------------------
layout              M   K  Bx  By hyp                        triple        dev   pred   u(f,s,c)       fill  mean     r       
planted_sandwich_mix   80   2   4   4 G_dist_suffix_idxorder     (172,218,57)  19    213    (159,160,40) 159   3.962    0.5494  
planted_sandwich   80   2   4   4 G_dist_suffix_idxorder     (175,218,57)  22    288    (159,160,40) 159   3.962    0.5494  
planted_sandwich_mix   80   2   4   4 G_dist_suffix_distorder    (170,202,55)  31    189    (159,160,40) 159   3.962    0.5494  
planted_sandwich   80   2   3   3 G_dist_suffix_idxorder     (170,217,77)  38    299    (159,160,54) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   3 G_dist_suffix_idxorder     (179,216,74)  45    225    (159,160,54) 159   3.962    0.5695  
planted_sandwich   80   2   4   4 G_dist_suffix_distorder    (166,186,50)  46    215    (159,160,40) 159   3.962    0.5494  
planted_sandwich_mix   80   2   3   3 G_dist_suffix_distorder    (177,204,68)  49    177    (159,160,54) 159   3.962    0.5695  
planted_sandwich   80   2   3   3 G_dist_suffix_distorder    (169,195,69)  51    227    (159,160,54) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   3 G_dist_suffix_localrow1    (179,181,55)  61    213    (159,160,54) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   3 G_scan_suffix_localrow1    (213,215,55)  61    179    (159,160,54) 159   3.962    0.5695  
planted_sandwich_far   40   4   3   3 G_dist_full_distorder      (188,195,66)  67    197    (160,158,50) 159   4.875    0.4123  
planted_sandwich   80   2   4   4 G_dist_suffix_localrow1    (175,177,41)  73    199    (159,160,40) 159   3.962    0.5494  
planted_sandwich_mix   80   2   4   4 G_dist_suffix_localrow1    (172,174,41)  73    199    (159,160,40) 159   3.962    0.5494  
planted_sandwich_mix   80   2   4   4 G_scan_suffix_localrow1    (199,201,41)  73    172    (159,160,40) 159   3.962    0.5494  
planted_sandwich   80   2   4   4 G_scan_suffix_localrow1    (200,201,41)  74    175    (159,160,40) 159   3.962    0.5494  
planted_sandwich   80   2   3   2 G_dist_suffix_idxorder     (182,219,2)   77    303    (159,160,1) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   2 G_dist_suffix_idxorder     (194,221,2)   87    252    (159,160,1) 159   3.962    0.5494  
planted_sandwich   80   2   3   2 G_dist_suffix_distorder    (176,200,2)   90    219    (159,160,1) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   2 G_dist_suffix_distorder    (186,207,2)   93    201    (159,160,1) 159   3.962    0.5494  
planted_sandwich_far   40   4   3   2 G_dist_full_distorder      (194,202,0)   108   204    (160,157,0) 160   5.400    0.4274  
planted_sandwich   80   2   3   2 G_dist_suffix_localrow1    (182,184,2)   112   239    (159,160,1) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   2 G_dist_suffix_localrow1    (194,196,2)   112   240    (159,160,1) 159   3.962    0.5494  
planted_sandwich   80   2   3   2 G_scan_suffix_localrow1    (239,241,2)   146   182    (159,160,1) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   2 G_scan_suffix_localrow1    (239,241,2)   146   195    (159,160,1) 159   3.962    0.5494  
planted_sandwich   80   2   4   4 G_scan_suffix              (199,320,80)  159   207    (159,160,40) 159   3.962    0.5494  
planted_sandwich_mix   80   2   4   4 G_scan_suffix              (199,320,80)  159   184    (159,160,40) 159   3.962    0.5494  
planted_sandwich   80   2   3   3 G_scan_suffix              (213,320,108) 201   204    (159,160,54) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   3 G_scan_suffix              (213,320,108) 201   184    (159,160,54) 159   3.962    0.5695  
planted_sandwich_far   40   4   3   2 G_dist_full_idxorder       (244,313,0)   225   320    (160,157,0) 160   5.400    0.4274  
planted_sandwich   80   2   3   2 G_scan_suffix              (239,320,2)   225   209    (159,160,1) 159   3.962    0.5695  
planted_sandwich_mix   80   2   3   2 G_scan_suffix              (239,320,2)   225   202    (159,160,1) 159   3.962    0.5494  
planted_sandwich_far   40   4   3   3 G_dist_full_idxorder       (252,315,99)  226   320    (160,158,50) 159   4.875    0.4123  

----------------------------------------------------------------------------------------------------
TABLE D  closest 20 C1-valid (hypothesis, parameter set) rows to (162,224,54)
         sorted by (violated-constraint count, L1 deviation)
----------------------------------------------------------------------------------------------------
hyp                        layout              M  K Bx By triple       L1   dev      u(f,s,c)     viol  
G_dist_suffix_idxorder     planted_sandwich_mix   80  2  4  4 (172,218,57) 19   +10,-6,+3 (159,160,40) 0     
G_dist_suffix_idxorder     planted_sandwich   80  2  4  4 (175,218,57) 22   +13,-6,+3 (159,160,40) 0     
G_dist_suffix_distorder    planted_sandwich_mix   80  2  4  4 (170,202,55) 31   +8,-22,+1 (159,160,40) 0     
G_dist_suffix_idxorder     planted_sandwich   80  2  3  3 (170,217,77) 38   +8,-7,+23 (159,160,54) 0     
G_dist_suffix_idxorder     planted_sandwich_mix   80  2  3  3 (179,216,74) 45   +17,-8,+20 (159,160,54) 0     
G_dist_suffix_distorder    planted_sandwich   80  2  4  4 (166,186,50) 46   +4,-38,-4 (159,160,40) 0     
G_dist_suffix_distorder    planted_sandwich_mix   80  2  3  3 (177,204,68) 49   +15,-20,+14 (159,160,54) 0     
G_dist_suffix_distorder    planted_sandwich   80  2  3  3 (169,195,69) 51   +7,-29,+15 (159,160,54) 0     
G_scan_suffix_localrow1    planted_sandwich_mix   80  2  3  3 (213,215,55) 61   +51,-9,+1 (159,160,54) 0     
G_dist_suffix_localrow1    planted_sandwich_mix   80  2  3  3 (179,181,55) 61   +17,-43,+1 (159,160,54) 0     
G_dist_full_distorder      planted_sandwich_far   40  4  3  3 (188,195,66) 67   +26,-29,+12 (160,158,50) 0     
G_dist_suffix_localrow1    planted_sandwich   80  2  4  4 (175,177,41) 73   +13,-47,-13 (159,160,40) 0     
G_scan_suffix_localrow1    planted_sandwich_mix   80  2  4  4 (199,201,41) 73   +37,-23,-13 (159,160,40) 0     
G_dist_suffix_localrow1    planted_sandwich_mix   80  2  4  4 (172,174,41) 73   +10,-50,-13 (159,160,40) 0     
G_scan_suffix_localrow1    planted_sandwich   80  2  4  4 (200,201,41) 74   +38,-23,-13 (159,160,40) 0     
G_dist_suffix_idxorder     planted_sandwich   80  2  3  2 (182,219,2)  77   +20,-5,-52 (159,160,1)  0     
G_dist_suffix_idxorder     planted_sandwich_mix   80  2  3  2 (194,221,2)  87   +32,-3,-52 (159,160,1)  0     
G_dist_suffix_distorder    planted_sandwich   80  2  3  2 (176,200,2)  90   +14,-24,-52 (159,160,1)  0     
G_dist_suffix_distorder    planted_sandwich_mix   80  2  3  2 (186,207,2)  93   +24,-17,-52 (159,160,1)  0     
G_dist_full_distorder      planted_sandwich_far   40  4  3  2 (194,202,0)  108  +32,-22,-54 (160,157,0)  0     

----------------------------------------------------------------------------------------------------
TABLE E  prediction of ours_full_dist_idxorder (window [0,n), dist top-K,
         index-order output) on the closest set of each golden hypothesis
----------------------------------------------------------------------------------------------------
hypothesis                 closest params                 triple         pred     note    
G_scan_full                planted_sandwich_far 40x4 Bx3 By3 (320,247,71)   252      CLOSEST 
G_scan_closed              iid 80x2 Bx4 By4               (204,318,320)  191      CLOSEST 
G_scan_suffix              planted_sandwich 80x2 Bx4 By4  (199,320,80)   207      CLOSEST 
G_dist_full_idxorder       planted_sandwich_far 40x4 Bx3 By2 (244,313,0)    320      same algorithm -> pred=320 tautological
G_dist_full_distorder      planted_sandwich_far 40x4 Bx3 By3 (188,195,66)   197      CLOSEST 
G_dist_suffix_idxorder     planted_sandwich_mix 80x2 Bx4 By4 (172,218,57)   213      CLOSEST 
G_dist_suffix_distorder    planted_sandwich_mix 80x2 Bx4 By4 (170,202,55)   189      CLOSEST 
G_dist_closed_idxorder     iid 80x2 Bx2 By3               (174,198,198)  260      CLOSEST 
G_dist_closed_distorder    iid 80x2 Bx2 By3               (168,196,196)  212      CLOSEST 
G_scan_pystart             planted_sandwich_far 40x4 Bx3 By3 (316,247,71)   252      CLOSEST 
G_scan_suffix_localrow1    planted_sandwich_mix 80x2 Bx3 By3 (213,215,55)   179      CLOSEST 
G_dist_suffix_localrow1    planted_sandwich_mix 80x2 Bx3 By3 (179,181,55)   213      CLOSEST 

----------------------------------------------------------------------------------------------------
TABLE F  G_dist_*_distorder vs G_dist_*_idxorder on the same data/r, for
         our four implementations  [full, suffix, closed, full_dist_idx]
----------------------------------------------------------------------------------------------------
window                 closest params   r            idxorder               distorder              delta                 
full                   planted_sandwich_far 40x4 Bx3 By2 0.4274       [244, 313, 0, 320]     [194, 202, 0, 204]     [-50, -111, 0, -116]  
full                   planted_sandwich_far 40x4 Bx3 By3 0.4123       [252, 315, 99, 320]    [188, 195, 66, 197]    [-64, -120, -33, -123]
suffix                 planted_sandwich_mix 80x2 Bx4 By4 0.5494       [172, 218, 57, 213]    [170, 202, 55, 189]    [-2, -16, -2, -24]    
suffix                 planted_sandwich_mix 80x2 Bx4 By4 0.5494       [172, 218, 57, 213]    [170, 202, 55, 189]    [-2, -16, -2, -24]    
closed                 iid 80x2 Bx2 By3 0.0791       [174, 198, 198, 260]   [168, 196, 196, 212]   [-6, -2, -2, -48]     
closed                 iid 80x2 Bx2 By3 0.0791       [174, 198, 198, 260]   [168, 196, 196, 212]   [-6, -2, -2, -48]     

----------------------------------------------------------------------------------------------------
TABLE G  surviving parameter sets: G_dist_*_idxorder vs _distorder on the
         SAME data/r.  triple = (ours_full, ours_suffix, ours_closed);
         pred = ours_full_dist_idxorder; delta = distorder - idxorder.
----------------------------------------------------------------------------------------------------
layout             M  K Bx By window  base hyp                   triple idx     triple dist    delta idx->dist
planted_sandwich_mix  80  2  4  4 suffix  G_dist_suffix              (172,218,57)   (170,202,55)   -2,-16,-2   
planted_sandwich  80  2  4  4 suffix  G_dist_suffix              (175,218,57)   (166,186,50)   -9,-32,-7   
planted_sandwich  80  2  3  3 suffix  G_dist_suffix              (170,217,77)   (169,195,69)   -1,-22,-8   
planted_sandwich_mix  80  2  3  3 suffix  G_dist_suffix              (179,216,74)   (177,204,68)   -2,-12,-6   
planted_sandwich_far  40  4  3  3 full    G_dist_full                (252,315,99)   (188,195,66)   -64,-120,-33
planted_sandwich  80  2  3  2 suffix  G_dist_suffix              (182,219,2)    (176,200,2)    -6,-19,+0   
planted_sandwich_mix  80  2  3  2 suffix  G_dist_suffix              (194,221,2)    (186,207,2)    -8,-14,+0   
planted_sandwich_far  40  4  3  2 full    G_dist_full                (244,313,0)    (194,202,0)    -50,-111,+0 

====================================================================================================
VERDICT
====================================================================================================
  32 rows survive C1+C2+C3.
  survivor split: G_scan*=11, G_dist*=21

  BEST FIT (min L1):
    G_dist_suffix_idxorder  layout=planted_sandwich_mix M=80 K=2 Bx=4 By=4 r=0.5494 fill=159 mean=3.962
    triple=(172,218,57)  measured=(162,224,54)  deviation=(+10,-6,+3)  L1=19
    u(full,suffix,closed)=(159,160,40)  (C3: closed<=54, suffix>=111)
    pred(ours_full_dist_idxorder)=213

  WARNING: the 6 plain G_scan* 'survivors' are identity artefacts:
    they use the same window+algorithm as one of our three packages, so
    that package is predicted exactly 320 while the measurement is 162/224/54.
    e.g. G_scan_suffix predicts ours_suffix=320; measured=224.  They are
    excluded by the measurement itself, not by the geometry.

  H_dist (nearest-K) fits badly only on the closed/full windows:
    closest suffix idxorder : planted_sandwich_mix 80x2 Bx4 By4 triple=(172,218,57) dev=(+10,-6,+3) L1=19
    closest suffix distorder: planted_sandwich_mix 80x2 Bx4 By4 triple=(170,202,55) dev=(+8,-22,+1) L1=31
    pred(ours_full_dist_idxorder) under the idxorder fit = 213
    pred(ours_full_dist_idxorder) under the distorder fit = 189

  READING: only the suffix-window nearest-K family can reproduce the
  pattern suffix >> full > closed at all, and only on structured data
  whose own-batch neighbourhood is nearly empty.  The residual is the
  numbers above: compare L1 with the 490-slot span of (162,224,54).

  elapsed: 3.0 s
```

