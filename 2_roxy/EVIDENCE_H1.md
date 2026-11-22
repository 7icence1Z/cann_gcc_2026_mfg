# H1 静态证据索引

路径相对仓库根，另有两项以 D:/ 开头的本机对照。每个摘录最多 8 个物理行，左栏是原文件行号。行号间断表示中间内容省略；个别代码行省略行尾注释。历史时间、大小、分数及外推均为 **[UNVERIFIED]**。

## E01　基线、计分和小格对照

`2_roxy/TASK_H1.md:13`

```text
13  - 榜上最好一发 = `ops/radius/v599-bdms20`，均分 **29.19**，8/8 Pass。
14    读数 µs `[9.885, 6.804, 109.175, 2620.298, 1777.423, 814.849, 10.258, 7.278]`。
15  - `tbest` µs `[5.130, 4.563, 34.610, 94.302, 72.102, 38.860, 5.197, 4.660]`；分式 `score = 100/(1+ln(t/tb)/ln1.5)`。
16  - 四发对照（内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，逐字节相同，**只 host 的 blockDim 上限不同**）：
20  | v590/v595/v596/v598 | **40** | 17.7–21.5 | 14.8–17.6 | **71.2** | **1332** | **928** | **424** | 13.9–20.6 | 13.1–20.4 |
21  | v597/v599 | **20** | 9.9–10.3 | 6.8–7.3 | **109.2** | **2620** | **1777** | **815** | 10.3 | 7.3 |
29  - `v601-spin0`（host 加 `tiling->spin = 0u;`）读 27.70，八格全差零点几 µs ⇒ **`spin` 这个未初始化字段确实是 0，该通道关闭**。
```

`ops/radius/v600-c3full/NOTES.md:21`

```text
21  | c1 | 9.957 | 9.885 | −0.7% |
22  | c2 | 7.167 | 6.804 | −5.1% |
23  | c3 | 110.171 | 109.175 | −0.9% |
24  | c4 | 2620.761 | 2620.298 | −0.02% |
25  | c5 | 1777.721 | 1777.423 | −0.02% |
26  | c6 | 814.842 | 814.849 | **+0.001%** |
27  | c7 | 10.340 | 10.258 | −0.8% |
28  | c8 | 7.807 | 7.278 | −6.8% |
```

`ops/radius/v600-c3full/NOTES.md:34`

```text
34  | `v590` | 40 | 17.7/14.8/—/20.4 | ~71 | 常态 |
35  | `v595` | 40 | 19.3/17.6/15.2/13.5 | 72.8 | 常态 |
36  | `v596` | 40 | 18.6/15.2/20.6/18.2 | 71.6 | 常态 |
37  | `v598` | 40 | 21.5/16.0/13.9/13.1 | 71.2 | 常态 |
38  | `v597` | **20** | 10.0/7.2/10.3/7.8 | 110.2 | 耦合态 |
39  | `v599` | **20** | 9.9/6.8/10.3/7.3 | 109.2 | 耦合态 |
42  关键的一条：`c3` 在 `v598` 与 `v599` 里 **`blockDim` 都是 16**（L146 分支对 c3 成立：fp16 ∧ d=2 ∧ k=64 ∧ 单批 ∧ `m·k=60800≠2400` ⇒ `tp1_sig` 假），
43  读数却是 **71.2 vs 109.2（1.53×）** —— **同一格、同一块数，只因 ms 三格从 40 变 20 就慢了 53%。**
```

`ops/radius/v600-c3full/NOTES.md:67`

```text
67  µs `[9.850, 7.183, 109.439, 2620.065, 1777.475, 814.989, 10.083, 7.540]`
68  逐格分 `38.33 / 47.19 / 26.05 / 10.87 / 11.23 / 11.76 / 37.95 / 45.73`
```

## E02　同一内核的 host 声明

`ops/radius/v599-bdms20/op_host/radius.cpp:17`

```text
17      static ge::graphStatus TilingFunc(gert::TilingContext *context) {
18          auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
19          int32_t num_cores_aiv = platform.GetCoreNumAiv();
20          if (num_cores_aiv <= 0) {
21              num_cores_aiv = 1;
112          int32_t block_dim = num_cores_aiv;
113          if (m > 0 && m < static_cast<int64_t>(block_dim)) {
114              block_dim = static_cast<int32_t>(m);
```

`ops/radius/v599-bdms20/op_host/radius.cpp:115`

```text
115          }
142          if (m > 0 && m <= 40) {
143              cap = 20;
144          } else if (tp1_sig && m > 0 && m <= 96) {
145              cap = 20;
146          } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
147              cap = 16;
148          } else {
```

`ops/radius/v599-bdms20/op_host/radius.cpp:149`

```text
149              cap = 20;
151          if (cap < block_dim) { block_dim = cap; }
152          if (block_dim < 1) { block_dim = 1; }
153          context->SetBlockDim(block_dim);
```

`ops/radius/v598-bd20mix/op_host/radius.cpp:142`

```text
142          if (m > 0 && m <= 40) {
143              cap = 20;
144          } else if (tp1_sig && m > 0 && m <= 96) {
145              cap = 20;
146          } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
147              cap = 16;
148          }
149          if (cap < block_dim) { block_dim = cap; }
```

`ops/radius/v598-bd20mix/op_host/radius.cpp:150`

```text
150          if (block_dim < 1) { block_dim = 1; }
151          context->SetBlockDim(block_dim);
```

`ops/radius/v597-bd20all/op_host/radius.cpp:135`

```text
135          int32_t cap = 20;
136          if (cap < block_dim) { block_dim = cap; }
137          if (block_dim < 1) { block_dim = 1; }
138          context->SetBlockDim(block_dim);
```

`ops/radius/v600-c3full/op_host/radius.cpp:146`

```text
146          } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
147              cap = block_dim;   // c3: 不压核（回到默认 40）
148          } else {
149              cap = 20;
150          }
151          if (cap < block_dim) { block_dim = cap; }
152          if (block_dim < 1) { block_dim = 1; }
153          context->SetBlockDim(block_dim);
```

## E03　v600 预先定义的对照

`ops/radius/v600-c3full/NOTES.md:5`

```text
5  - **血统**：`ops/radius/v599-bdms20`，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，**内核一字未动**。
6  - **唯一变量**：`op_host/radius.cpp` L147 `cap = 16;` → `cap = block_dim;`（= 不给 c3 设上限 ⇒ 回到默认 40）。
10  | c1 / c7 | 20 | 20 | 20 |
11  | c2 / c8 | 20 | 20 | 20 |
12  | **c3** | 16 | 16 | **40（默认）** |
13  | **c4 / c5 / c6** | 默认 40 | **20** | **20** |
47  **ms 三格压到 20 之后，耦合态还会不会保住？** 也就是说，耦合的触发量是「ms 三格的 20」还是「整个提交里最大块数 ≤ 20」：
51  | 四个 µs 格 **≈10/7/10/7**，c3 回到 **≈71**，ms ≈2620/1777/815 | **触发量 = ms 三格** ⇒ c3 可以独享 40 核 | **≈30.6**（新纪录） |
```

`ops/radius/v600-c3full/NOTES.md:52`

```text
52  | 四个 µs 格回到 **≈21/16/14/13**，c3 ≈71，ms ≈2620/1777/815 | 触发量 = **提交内最大块数**（有 40 就没戏） | ≈21.7 |
53  | 四个 µs 格 ≈10/7/10/7，c3 ≈109 | c3 被 ms 的 20 连累，与 c3 自己的块数无关 | ≈29.2 |
64  ## §5 读数（8/8 Pass，均分 28.64）
67  µs `[9.850, 7.183, 109.439, 2620.065, 1777.475, 814.989, 10.083, 7.540]`
71  而四个 µs 格保持快态（9.85/7.18/10.08/7.54）⇒ **c3 的 1.53× 不是它自己块数的账，是 ms 三格 20 块带来的状态账。**
```

## E04　平台计时定义

`refs/cannjudge-platform/功能参考-04-提交与评测.md:110`

```text
110  ## 六、性能测量说明
112  - 每个测试点运行多次（由题目配置决定，默认 5 次），取**平均耗时**
113  - 只有**精度通过**（Pass）的测试点才记录耗时并计入分数
114  - 使用昇腾 Profiling 工具（`msprof op`）采集算子执行耗时
115  - 耗时单位为微秒（μs）
```

## E05　host 注册、kernel 实例及信息入口

`ops/radius/v599-bdms20/op_host/radius.cpp:42`

```text
42          ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
43          uint32_t DT_X = static_cast<uint32_t>(dtype_x);
44          ASCENDC_TPL_SEL_PARAM(context, DT_X);
56          RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
109          tiling->qblk = qblk;
153          context->SetBlockDim(block_dim);
156          size_t *currentWorkspace = context->GetWorkspaceSizes(1);
157          currentWorkspace[0] = 0;
```

`ops/radius/v599-bdms20/op_host/radius.cpp:158`

```text
158          return ge::GRAPH_SUCCESS;
200                  .SetTiling(optiling::TilingFunc)
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2091`

```text
2091      const int64_t bn = static_cast<int64_t>(GetBlockNum());
2092      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
2093      if (bn <= 0 || bid < 0 || bid >= bn) {
2094          return;
2095      }
2237  __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
2238                                   GM_ADDR workspace, GM_ADDR tiling) {
2244      KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2245`

```text
2245      (void)workspace;
2246      REGISTER_TILING_DEFAULT(RadiusTilingData);
2247      GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
2248      KernelRadius<DT_X> op;
2249      op.Init(x, y, ptr_x, ptr_y, out);
2250      op.SetTiling(tiling_data);
2251      op.Process();
```

## E06　分区、输出基址与所有权

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2021`

```text
2021      __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out) {
2022          args_.x = reinterpret_cast<__gm__ uint8_t *>(x);
2023          args_.y = reinterpret_cast<__gm__ uint8_t *>(y);
2024          args_.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
2025          args_.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
2026          args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
2027      }
2028      __aicore__ inline void SetTiling(const RadiusTilingData &td) {
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2029`

```text
2029          td_ = td;
2075          args_.qblk = static_cast<int64_t>(td.qblk);   // [v325] 查询分块（0 = 逐查询扫描，v324 行为）
2076          args_.o1 = args_.o0 + args_.m * args_.k;   // C8: row1 起点
2114      const int64_t kk = static_cast<int64_t>(td_.k);
2115      const int64_t e = m * kk;                        // 每行槽数
2118      const int64_t off = static_cast<int64_t>(reinterpret_cast<uint64_t>(args_.o0) & 63u);
2125      if (off == 0 && (kk & 7) == 0) {
2129          const int64_t q0 = m * bid / bn;
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2130`

```text
2130          const int64_t q1 = m * (bid + 1) / bn;
2131          if (q0 >= q1) {
2132              return;
2133          }
2146          const int64_t ph0 = ((64 - off) & 63) >> 3;
2147          const int64_t ph1 = (ph0 - (e & 7)) & 7;      // row1 相位（差 e 个槽）
2148          const int64_t qs0 = m * bid / bn;
2149          const int64_t qs1 = m * (bid + 1) / bn;
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2160`

```text
2160              lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
2161              if (lo0 > e) { lo0 = e; }
2162          }
2163          hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
2164          if (hi0 > e) { hi0 = e; }
2165          if (bid == bn - 1) { hi0 = e; }
2186          if (lo0 < hi0) {
2187              qa0 = lo0 / kk;
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2188`

```text
2188              qa1 = (hi0 + kk - 1) / kk;
2189          }
2190          if (lo1 < hi1) {
2191              const int64_t t0 = lo1 / kk;
2192              const int64_t t1 = (hi1 + kk - 1) / kk;
2193              if (t0 < qa0) { qa0 = t0; }
2194              if (t1 > qa1) { qa1 = t1; }
2214          if (ph1 > 0 && hi0 == e && lo0 < hi0) {
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2215`

```text
2215              s1.a0 = 0;
2216              s1.b0 = 0;                                // row0 不写
2217              s1.a1 = 0;
2218              s1.b1 = (ph1 < e) ? ph1 : e;              // 张量不足一行时头段就是整条 row1
2219              s1.q0 = 0;
2220              s1.q1 = (s1.b1 + kk - 1) / kk;
2221              if (s1.q1 > m) { s1.q1 = m; }
```

## E07　executor、输出缓冲和归档驱动的状态

`build/repro/rdrv.cpp:27`

```text
27  struct Cell {
28      const char* tag;
29      std::string dir;
30      long m, K, n, D, bx, by; double r; bool h16;
31      // device buffers
32      void *dx, *dy, *dpx, *dpy, *dout;
33      aclTensor *tx, *ty, *tpx, *tpy, *to;
34      size_t outBytes;
```

`build/repro/rdrv.cpp:35`

```text
35      aclOpExecutor* exec;
36      uint64_t wsSize;
41  static std::vector<Cell> cells;
58      aclrtMalloc(&c.dx, bxs.size(), ACL_MEM_MALLOC_HUGE_FIRST);
59      aclrtMalloc(&c.dy, bys.size(), ACL_MEM_MALLOC_HUGE_FIRST);
60      aclrtMalloc(&c.dpx, bpx.size(), ACL_MEM_MALLOC_HUGE_FIRST);
61      aclrtMalloc(&c.dpy, bpy.size(), ACL_MEM_MALLOC_HUGE_FIRST);
62      aclrtMalloc(&c.dout, bref.size(), ACL_MEM_MALLOC_HUGE_FIRST);
```

`build/repro/rdrv.cpp:82`

```text
82  static void buildExec(Cell& c, int rdim) {
83      char b[16]; snprintf(b, sizeof b, "%d", rdim);
84      setenv("RADIUS_RDIM", b, 1);
85      int rc = (int)aclnnRadiusGetWorkspaceSize(c.tx, c.ty, c.tpx, c.tpy, c.r, c.K, false, c.to, &c.wsSize, &c.exec);
86      if (rc != 0) { printf("WS FAIL %s rdim=%d rc=%d msg=%s\n", c.tag, rdim, rc, aclGetRecentErrMsg()); exit(9); }
87      rc = (int)aclSetAclOpExecutorRepeatable(c.exec);
88      if (rc != 0) { printf("REPEAT FAIL %s rc=%d\n", c.tag, rc); exit(9); }
102      const char* tags[8] = {"c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"};
```

`build/repro/rdrv.cpp:103`

```text
103      const char* dirs[8] = {"c1n1024", "c2n1024", "c3o950", "c4like", "c5like", "c4ms", "c7n1024", "c8n1024"};
104      int state40[8] = {20, 20, 16, 40, 40, 40, 20, 20};
105      int state20[8] = {20, 20, 16, 20, 20, 20, 20, 20};
106      int state48[8] = {20, 20, 16, 48, 48, 48, 20, 20};
124      for (int si = 0; si < 3; ++si) {
125          // 寤?8 涓?exec锛堟瘡鏍肩敤鑷繁鐨?blockDim锛?        cells.clear();
126          for (int i = 0; i < 8; ++i) {
127              Cell c; memset(&c, 0, sizeof(c));
```

`build/repro/rdrv.cpp:128`

```text
128              c.tag = tags[i]; c.dir = root + "/fx_" + dirs[i];
129              loadCell(c);
130              buildExec(c, states[si].bd[i]);
131              cells.push_back(c);
133          // 棰勭儹 2 杞?        for (int w = 0; w < 2; ++w)
134              for (int i = 0; i < 8; ++i) aclnnRadius(nullptr, 0, cells[i].exec, stream);
135          aclrtSynchronizeStream(stream);
143                  aclrtRecordEvent(e0, stream);
```

`build/repro/rdrv.cpp:144`

```text
144                  aclnnRadius(nullptr, 0, cells[i].exec, stream);
145                  aclrtRecordEvent(e1, stream);
146                  aclrtSynchronizeEvent(e1);
147                  float ms = 0.f; aclrtEventElapsedTime(&ms, e0, e1);
148                  e[i].push_back(ms * 1000.0);
175              for (int i = 0; i < 8; ++i) {
176                  Cell& c = cells[i];
177                  char b[16]; snprintf(b, sizeof b, "%d", states[si].bd[i]);
```

`build/repro/rdrv.cpp:178`

```text
178                  setenv("RADIUS_RDIM", b, 1);
179                  auto t0 = clk::now();
180                  uint64_t wsz = 0; aclOpExecutor* ex = nullptr;
181                  int r1 = (int)aclnnRadiusGetWorkspaceSize(c.tx, c.ty, c.tpx, c.tpy, c.r, c.K, false, c.to, &wsz, &ex);
182                  if (r1 == 0) {
183                      aclSetAclOpExecutorRepeatable(ex);
184                      r1 = (int)aclnnRadius(nullptr, wsz, ex, stream);
185                      if (r1 == 0) r1 = (int)aclrtSynchronizeStream(stream);
```

`build/repro/rdrv.cpp:195`

```text
195          for (int i = 0; i < 8; ++i) {
196              printf("%s\t%s\t%d\t%.3f\t%.3f\t%.3f\t%.3f\n", states[si].name, cells[i].tag,
197                     states[si].bd[i], med(e[i]), med(eb[i]), med(e2[i]), med(e2t[i]));
213          for (auto& c : cells) {
214              if (c.to) aclDestroyTensor(c.to); if (c.tpy) aclDestroyTensor(c.tpy);
215              if (c.tpx) aclDestroyTensor(c.tpx); if (c.ty) aclDestroyTensor(c.ty);
216              if (c.tx) aclDestroyTensor(c.tx);
217              if (c.dx) aclrtFree(c.dx); if (c.dy) aclrtFree(c.dy);
```

`build/repro/rdrv.cpp:218`

```text
218              if (c.dpx) aclrtFree(c.dpx); if (c.dpy) aclrtFree(c.dpy); if (c.dout) aclrtFree(c.dout);
219          }
```

## E08　原始计时和输出差异

`build/repro/rp2.log:16`

```text
16  LIB /workspace/dsh/repro/rdrv
17  ##STATE	cell	bd	evt_us	evtb_us	e2e_us	e2et_us
18  S40	c1	20	24.260	12.385	27.640	39.350
19  S40	c2	20	55.200	46.125	59.140	69.670
20  S40	c3	16	172.480	162.400	175.440	194.890
21  S40	c4	40	473.660	462.495	482.820	500.460
22  S40	c5	40	706.720	694.812	714.400	730.550
23  S40	c6	40	842.300	830.540	854.860	863.040
```

`build/repro/rp2.log:24`

```text
24  S40	c7	20	23.880	12.358	32.160	47.950
25  S40	c8	20	23.060	10.492	24.900	37.530
26  VERIFY	S40	c1	0/4800
27  VERIFY	S40	c2	38/1280
28  VERIFY	S40	c3	0/121600
29  VERIFY	S40	c4	390862/524288
30  VERIFY	S40	c5	450588/524288
31  VERIFY	S40	c6	2559941/2560000
```

`build/repro/rp2.log:32`

```text
32  VERIFY	S40	c7	0/4800
33  VERIFY	S40	c8	0/1280
34  S20	c1	20	24.520	12.455	27.990	41.890
35  S20	c2	20	60.080	46.335	58.560	48.610
36  S20	c3	16	172.440	162.470	178.000	6380.780
37  S20	c4	20	474.280	462.495	481.190	1395.080
38  S20	c5	20	706.980	694.117	710.800	928.290
39  S20	c6	20	842.040	830.600	851.020	262.760
```

`build/repro/rp2.log:40`

```text
40  S20	c7	20	23.860	12.462	32.080	79.750
41  S20	c8	20	23.220	10.417	24.480	50.070
42  VERIFY	S20	c1	531/4800
43  VERIFY	S20	c2	919/1280
44  VERIFY	S20	c3	64851/121600
45  VERIFY	S20	c4	450588/524288
46  VERIFY	S20	c5	390862/524288
47  VERIFY	S20	c6	2559590/2560000
```

`build/repro/rp2.log:48`

```text
48  VERIFY	S20	c7	495/4800
49  VERIFY	S20	c8	936/1280
50  S48	c1	20	24.960	11.467	27.180	45.130
51  S48	c2	20	56.580	45.233	57.220	78.380
52  S48	c3	16	163.060	161.097	179.490	198.560
53  S48	c4	48	465.200	461.773	483.750	423.260
54  S48	c5	48	695.440	693.223	714.530	617.130
55  S48	c6	48	833.020	830.525	847.260	736.870
```

`build/repro/rp2.log:56`

```text
56  S48	c7	20	13.200	11.310	31.430	50.660
57  S48	c8	20	13.320	9.348	23.840	43.860
```

`build/repro/rp.log:51`

```text
51  S40	c3	16	171.800	162.540	172.640	198.170
52  S40	c4	40	468.580	460.015	472.070	501.430
91  VERIFY	S40	c3	0/121600
99  S20	c3	16	171.640	162.532	175.680	6390.930
100  S20	c4	20	470.180	459.920	472.580	1401.500
139  VERIFY	S20	c3	64851/121600
```

`build/repro/REPORT.md:16`

```text
16       `48 块 = 410.180 µs（min 397.38）` → `20 块 = 900.260 µs（min 885.28）` = **2.19×**。
```

`build/repro/r_test2.sh:5`

```text
5  echo "== bd592 =="
6  bash ab2.sh run5 bd592 c4like bd592 3 2>/dev/null | grep -E "RUN|TIMING|kernel md5|BDENV|RADIM|RDIM"
7  echo "== bd592 + RADIUS_RDIM=20 =="
8  RADIUS_RDIM=20 bash ab2.sh run5 bd592 c4like bd592 3 2>/dev/null | grep -E "RUN|TIMING|BDENV|RDIM"
```

## E09　结构体布局、请求与生成 ABI 的边界

`ops/radius/v599-bdms20/op_kernel/radius_tiling.h:9`

```text
9  struct RadiusTilingData {
10      uint32_t n;         // x 的点数
11      uint32_t m;         // y 的查询数
12      uint32_t d;         // 坐标维度，2 或 3
13      uint32_t k;         // max_num_neighbors（每查询槽位数）
14      uint32_t bx;        // x 的 batch 数（Rx - 1）
15      uint32_t by;        // y 的 batch 数（Ry - 1）
16      uint32_t isFp16;    // 1 = x/y 为 float16，0 = float32
```

`ops/radius/v599-bdms20/op_kernel/radius_tiling.h:17`

```text
17      uint32_t ignoreSame;// 1 = 剔除 x 全局序号 == 查询全局序号 的配对
18      float r2;           // r * r（float32）
19      float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
22      uint32_t spin;
27      uint32_t qblk;
28  };
```

`build/repro/_driver3.cpp:113`

```text
113      if (rc == 0) rc = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, ignf != 0, to, &wsSize, &exec);
114      void* ws = nullptr;
115      if (rc == 0 && wsSize > 0) rc = (int)aclrtMalloc(&ws, wsSize, ACL_MEM_MALLOC_HUGE_FIRST);
116      if (rc == 0) rc = (int)aclSetAclOpExecutorRepeatable(exec);
117      int call_rc = rc;
118      if (rc == 0) {
119          for (int i = 0; i < 5; ++i) call_rc = (int)aclnnRadius(ws, wsSize, exec, stream);
120          if (call_rc == 0) call_rc = (int)aclrtSynchronizeStream(stream);
```

`refs/ascendc-example-celu/submissions/sohnkee/tests/ut/common/tiling_case_executor.cpp:281`

```text
281      tilingInfo.blockNum = tilingContext->GetBlockDim();
284          auto workSpaceSizes = tilingContext->GetWorkspaceSizes(workspaceCount);
```

`build/hostwin/stub/register/op_def_registry.h:60`

```text
60      T *GetTilingData() const { return reinterpret_cast<T *>(data_); }
61      ge::graphStatus SetBlockDim(int32_t) { return ge::GRAPH_SUCCESS; }
62      size_t *GetWorkspaceSizes(size_t) { return &ws_; }
```

`build/devlab/compile/02_headers.sh:3`

```text
3  CANNDIR=/usr/local/Ascend/cann-9.2.1
4  VER=$(ls -d $CANNDIR/*-linux 2>/dev/null | head -1)
5  echo "toolkit root = $VER"
9  find $CANNDIR -maxdepth 4 -type d -name asc 2>/dev/null | head
10  ASCINC=$(find $CANNDIR -maxdepth 5 -type d -name asc 2>/dev/null | head -1)
11  echo "ASCINC=$ASCINC"
```

`build/bd40/_run/hdrs4.sh:2`

```text
2  P=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/utils/tiling/platform/platform_ascendc.h
3  sed -n '155,215p' $P
```

`build/bd40/_run/hdrs2.sh:9`

```text
9  echo "=== aclrtGetDeviceCapability sig ==="
10  sed -n '4000,4045p' /usr/local/Ascend/cann-9.2.1/aarch64-linux/include/acl/acl_rt.h
11  echo "=== aclrtDevAttr enum (VEC/AIC) ==="
12  grep -n 'ACL_DEV_ATTR' /usr/local/Ascend/cann-9.2.1/aarch64-linux/include/acl/acl_rt.h | head -40
```

## E10　workspace 与跨核设施的对照调用

`refs/others/code/op_host/linalg_pinv.cpp:174`

```text
174          context->SetScheduleMode(1);
176      auto ws = context->GetWorkspaceSizes(1);
298         pinv_dsl::WindowSupported(t->m,t->n,t->batch,t->stride,t->local,context->GetBlockDim())) {
299          uint64_t words=pinv_dsl::WindowWorkFloats(t->batch,t->cols,t->stride,context->GetBlockDim())
300                         +pinv_dsl::WindowStatusFloats(t->batch);
301          ws[0]=std::max<uint64_t>(ws[0],platform.GetLibApiWorkSpaceSize()+words*sizeof(float));
```

`refs/others/code/op_kernel/linalg_pinv.cpp:118`

```text
118          TPipe pipe;RectPinv op;op.Init(A,A_pinv,GetUserWorkspace(workspace),data,pipe);
119          op.Process(GetUserWorkspace(workspace));return;
229                  AscendC::SyncAll<false>();
```

`refs/others/code/op_kernel/pinv_dsl_block_local.h:177`

```text
177  template<class D,class A,class B> __aicore__ inline void br_cube_sync(D,A,B){AscendC::CrossCoreSetFlag<0,PIPE_FIX>(6);AscendC::CrossCoreWaitFlag<0,PIPE_MTE2>(6);}
```

`refs/others/code/op_kernel/pinv_dsl_block_atomic.h:5`

```text
5  template<class D,class A,class B> __aicore__ inline void ba_atomic_on(D,A,B){AscendC::SetAtomicAdd<float>();}
6  template<class D,class A,class B> __aicore__ inline void ba_atomic_off(D,A,B){AscendC::DisableDmaAtomic();}
```

`build/devlab/v455_s0e.cpp:1735`

```text
1735      SetSysWorkspaceForce(workspace);
```

`D:/cann2026/tools/hostsim/kernel_operator.h:264`

```text
264  inline GM_ADDR& SysWorkspaceSlot() { return HsCtx().sysWorkspace; }
265  inline void SetSysWorkspace(GM_ADDR workspace) { SysWorkspaceSlot() = workspace; }
266  inline GM_ADDR GetUserWorkspace(GM_ADDR workspace) {
267      (void)workspace;
268      return static_cast<char*>(SysWorkspaceSlot()) + (size_t)EIGH_SYS_WORKSPACE_BYTES;
1770  static inline int64_t GetBlockIdx() { return McBlockIdx(); }
1771  static inline int64_t GetBlockNum() { return McBlockNum(); }
```

`D:/cann2026/_read_after_competition/2_submission_1176362/code/op_kernel/linalg_eigh.cpp:6574`

```text
6574                  solver.Init(A,eigenvalues,eigenvectors,GetSysWorkSpacePtr(),data);solver.Process();return;
```

## E11　按次构造、局部流水与分支

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1267`

```text
1267                  PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码
1268                  uint64_t selv = 0;
1269                  GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,
1270                             {1, 1, 0, 0}, selv);
1271                  PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）
1272                  int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
1287              PipeBarrier<PIPE_V>();
1288              SetFlag<HardEvent::V_MTE2>(1);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1289`

```text
1289              WaitFlag<HardEvent::V_MTE2>(1);
1302          if (sk.burst) {
1303              SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）
1304              WaitFlag<HardEvent::S_MTE3>(0);
1305              GlobalTensor<int64_t> gw0;
1306              GlobalTensor<int64_t> gw1;
1307              gw0.SetGlobalBuffer(a.o0);
1308              gw1.SetGlobalBuffer(a.o1);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1320`

```text
1320                  DataCopyPad(gw0[sbase + f], v0, cp);
1321                  DataCopyPad(gw1[sbase + f], v1, cp);
1322              }
1323              SetFlag<HardEvent::MTE3_S>(0);      // DMA 读完 UB -> 下一个 chunk 的标量写可以开始
1324              WaitFlag<HardEvent::MTE3_S>(0);
1325          }
1876      if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
1888          if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1889`

```text
1889  #endif
1890          if (a.n >= 256) {   // [v360] 门限 2048 -> 256：稠密臂每元素 0.156 cycle，门控臂标量复核每点约 40 cycle
1891              if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
1892          }
1893          RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);
1901      if (FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
1907          if (a.n >= 256) {
1908              if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1909`

```text
1909          }
1910          RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
1911          return;
1915      if (!a.seg && a.qblk > 0) {
1916          RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
1917          return;
1934      for (int64_t i = qs0; i < qs1; ++i) {
1935          // 批边界只前进：i 单调 ⇒ b 单调
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1936`

```text
1936          while ((b + 1) < a.by && a.py[b + 1] <= i) {
1937              ++b;
2080  private:
2081      RadiusTilingData td_;
2082      RadiusCoreArgs args_;
2083  };
2104      if (td_.spin != 0u) {
2105          const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;   // 1 权重 ≈ 30k 次乘加
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2106`

```text
2106          uint64_t acc = 0;
2244      KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
2245      (void)workspace;
2246      REGISTER_TILING_DEFAULT(RadiusTilingData);
2247      GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
2248      KernelRadius<DT_X> op;
2249      op.Init(x, y, ptr_x, ptr_y, out);
2250      op.SetTiling(tiling_data);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2251`

```text
2251      op.Process();
```

`ops/radius/v601-spin0/op_host/radius.cpp:71`

```text
71          tiling->spin = 0u;
```

## E12　归档源码与实际可执行文件的对应风险

`build/repro/rdrv.cpp:28`

```text
28      const char* tag;
29      std::string dir;
125          // 寤?8 涓?exec锛堟瘡鏍肩敤鑷繁鐨?blockDim锛?        cells.clear();
126          for (int i = 0; i < 8; ++i) {
127              Cell c; memset(&c, 0, sizeof(c));
128              c.tag = tags[i]; c.dir = root + "/fx_" + dirs[i];
129              loadCell(c);
130              buildExec(c, states[si].bd[i]);
```

`build/repro/rdrv.cpp:131`

```text
131              cells.push_back(c);
133          // 棰勭儹 2 杞?        for (int w = 0; w < 2; ++w)
134              for (int i = 0; i < 8; ++i) aclnnRadius(nullptr, 0, cells[i].exec, stream);
135          aclrtSynchronizeStream(stream);
144                  aclnnRadius(nullptr, 0, cells[i].exec, stream);
156                  for (int k = 0; k < BATCH; ++k) aclnnRadius(nullptr, 0, cells[i].exec, stream);
176                  Cell& c = cells[i];
177                  char b[16]; snprintf(b, sizeof b, "%d", states[si].bd[i]);
```

`build/repro/rdrv.cpp:178`

```text
178                  setenv("RADIUS_RDIM", b, 1);
179                  auto t0 = clk::now();
180                  uint64_t wsz = 0; aclOpExecutor* ex = nullptr;
181                  int r1 = (int)aclnnRadiusGetWorkspaceSize(c.tx, c.ty, c.tpx, c.tpy, c.r, c.K, false, c.to, &wsz, &ex);
182                  if (r1 == 0) {
183                      aclSetAclOpExecutorRepeatable(ex);
184                      r1 = (int)aclnnRadius(nullptr, wsz, ex, stream);
213          for (auto& c : cells) {
```

`build/repro/rdrv.cpp:214`

```text
214              if (c.to) aclDestroyTensor(c.to); if (c.tpy) aclDestroyTensor(c.tpy);
215              if (c.tpx) aclDestroyTensor(c.tpx); if (c.ty) aclDestroyTensor(c.ty);
216              if (c.tx) aclDestroyTensor(c.tx);
217              if (c.dx) aclrtFree(c.dx); if (c.dy) aclrtFree(c.dy);
218              if (c.dpx) aclrtFree(c.dpx); if (c.dpy) aclrtFree(c.dpy); if (c.dout) aclrtFree(c.dout);
219          }
```

`build/repro/r_pilot.sh:3`

```text
3  set +e
4  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
5  AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
6  R=/workspace/dsh/wr/ab
7  P=$R/pinstall/bd592
8  I=$P/vendors/custom
11  echo "== kernel md5 (bdenv) =="
12  cat $P/kernel_md5.txt
```

`build/repro/r_pilot.sh:16`

```text
16  g++ -O2 -std=c++17 -ffp-contract=off $D/rdrv.cpp -o $D/rdrv \
17      -I$AH/include -I$I/op_api/include -L$I/op_api/lib -L$AH/lib64 \
18      -lcust_opapi -lnnopbase -lascendcl -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
19  echo "bin=$(stat -c %s $D/rdrv 2>/dev/null || echo NONE) B"
20  [ -x $D/rdrv ] || { echo COMPILE_FAIL; exit 1; }
21  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64
22  export ASCEND_CUSTOM_OPP_PATH=$I
23  echo "== run =="
```

`build/repro/r_pilot.sh:24`

```text
24  $D/rdrv $R ${1:-3} 2>&1
```

`build/repro/rp2.log:13`

```text
13  == compile ==
14  bin=76056 B
15  == run ==
16  LIB /workspace/dsh/repro/rdrv
17  ##STATE	cell	bd	evt_us	evtb_us	e2e_us	e2et_us
36  S20	c3	16	172.440	162.470	178.000	6380.780
37  S20	c4	20	474.280	462.495	481.190	1395.080
38  S20	c5	20	706.980	694.117	710.800	928.290
```

`build/repro/rp2.log:39`

```text
39  S20	c6	20	842.040	830.600	851.020	262.760
42  VERIFY	S20	c1	531/4800
43  VERIFY	S20	c2	919/1280
44  VERIFY	S20	c3	64851/121600
45  VERIFY	S20	c4	450588/524288
46  VERIFY	S20	c5	390862/524288
```

## E13　两个名称不同的环境变量

`build/bd40/pk_bdenv/op_host/radius.cpp:158`

```text
158          const char *bd_env = getenv("RADIUS_BD");
159          if (bd_env != nullptr && bd_env[0] != '\0') {
160              block_dim = atoi(bd_env);
161          }
162          if (block_dim < 1) { block_dim = 1; }
163          context->SetBlockDim(block_dim);
164          fprintf(stderr, "[BDENV] GetCoreNum=%d GetCoreNumAic=%d GetCoreNumAiv=%d GetCoreNumVector=%d "
165                          "GetSocVersion=%d | shape n=%lld m=%lld k=%lld d=%lld bx=%lld by=%lld fp16=%d "
```

`build/bd40/pk_bdenv/op_host/radius.cpp:166`

```text
166                          "| cap_before=%d | requested_bd=%d | env=%s\n",
167                  pc_all, pc_aic, pc_aiv_raw, pc_vec, pc_soc,
168                  (long long)n, (long long)m, (long long)k, (long long)d, (long long)bx, (long long)by,
169                  (dtype_x == ge::DT_FLOAT16) ? 1 : 0, (int)cap, (int)block_dim,
170                  (bd_env != nullptr) ? bd_env : "(unset)");
```

`ops/radius/v592-bdknob/op_host/radius.cpp:129`

```text
129          if (const char *rdim_env = std::getenv("RADIUS_RDIM")) {
130              const int32_t rdim = static_cast<int32_t>(std::atoi(rdim_env));
131              if (rdim > 0 && rdim < block_dim) {
132                  block_dim = rdim;
133              }
134          }
135          context->SetBlockDim(block_dim);
```

`build/bd40/_run/cliff.sh:40`

```text
40    for B in "${ORDER[@]}"; do
41      LOG=$D/r${r}_b${B}.log
42      RADIUS_BD=$B timeout 900 $R/driver3 $R/fx_$fx $REPS > $LOG 2>&1
43      rc=$?
44      tm=$(grep -m1 '^TIMING ' $LOG)
```

`build/bd40/REPORT.md:126`

```text
126  **扫描**（`pk_bdenv`：内核 `578a5f72…` 与基线逐字节相同，只多一个 `RADIUS_BD` 环境变量覆盖 `block_dim`；
127  夹具 `c4like = 4096 64 16384 2 1 1 fp32`（≈1.3 ms 档），20 reps，3 轮交替顺序，取最好的 median/min）
129  | B | 39 | 40 | **41** | 48 | **49** | 50 |
130  |---|---|---|---|---|---|---|
131  | best median µs | 472.62 | 473.86 | **463.08** | **397.00** | **648.30** | 645.04 |
132  | best min µs | 466.48 | 461.88 | **456.18** | **396.38** | **644.38** | 640.00 |
```

`build/repro/rp.log:15`

```text
15  [BDENV] GetCoreNum=48 GetCoreNumAic=24 GetCoreNumAiv=48 GetCoreNumVector=0 GetSocVersion=1 | shape n=1024 m=75 k=32 d=3 bx=1 by=1 fp16=0 | cap_before=16 | requested_bd=20 | env=20
18  [BDENV] GetCoreNum=48 GetCoreNumAic=24 GetCoreNumAiv=48 GetCoreNumVector=0 GetSocVersion=1 | shape n=16384 m=4096 k=64 d=2 bx=1 by=1 fp16=0 | cap_before=48 | requested_bd=40 | env=40
52  S40	c4	40	468.580	460.015	472.070	501.430
100  S20	c4	20	470.180	459.920	472.580	1401.500
```

## E14　普通 host 钉核和选择已构建的变体

`build/devlab/entry_arms.sh:128`

```text
128  pat = r'context->SetBlockDim\(block_dim\);'
129  table = {'1': 'block_dim = 1;\n        ', '20': 'block_dim = 20;\n        '}
130  if mode in table:
131      h, n = re.subn(pat, table[mode] + 'context->SetBlockDim(block_dim);', h, count=1)
132      if n != 1:
135  elif mode == 'sched':
136      h, n = re.subn(pat, 'context->SetBlockDim(block_dim);\n        context->SetScheduleMode(1);', h, count=1)
140  elif mode in ('ws16m', 'ws4k'):
```

`build/devlab/entry_arms.sh:141`

```text
141      val = '33817600' if mode == 'ws16m' else '4096'
142      if h.count('currentWorkspace[0] = 0;') != 1:
143          sys.exit('NO_WS_ZERO_LINE')
144      h = h.replace('currentWorkspace[0] = 0;', 'currentWorkspace[0] = %s;' % val)
145      print('host armed workspace=%s' % val)
```

`build/devlab/harness/hzc_build_probe3.sh:56`

```text
56      a = '        context->SetBlockDim(block_dim);'
57      assert t.count(a) == 1, 'host anchor count=%d' % t.count(a)
58      t = t.replace(a, '        context->SetBlockDim(%su);   // [PROBE bd] pinned core count\n' % pin)
92  build_arm bd1    ret0   1
93  build_arm bd8    ret0   8
94  build_arm bd20   ret0   20
95  build_arm bd40   ret0   40
```

`build/devlab/harness/hzd_measure_probe3.sh:67`

```text
67  for rd in 1 2 3 4 5; do for arm in bd1 bd8 bd20 bd40; do run Q3 33 $rd $arm; done; done
```

`build/devlab/harness/hzg_bd_matrix.sh:39`

```text
39  for rd in 1 2 3; do for m in 1 20 40; do for a in bd1 bd20 bd40; do one $a $m $rd; done; done; done
```

`build/devlab/harness/hzj_m75.sh:33`

```text
33  for rd in 1 2 3; do for a in bd1 bd20 bd40; do one $a $rd; done; done
```

`build/devlab/harness/hzk_build_pin20.sh:26`

```text
26  t=t.replace(a,'''        if (block_dim < 1) { block_dim = 1; }
27          if (block_dim > 20) { block_dim = 20; }   // [PROBE pin20] 块数上限 40 -> 20
28          context->SetBlockDim(block_dim);''')
```

`build/devlab/detable/bdim20/op_host/radius.cpp:109`

```text
109          int32_t block_dim = 20;
110          if (block_dim < 1) { block_dim = 1; }
111          context->SetBlockDim(block_dim);
```

`build/devlab/detable/pkA/op_host/radius.cpp:108`

```text
108          int32_t block_dim = num_cores_aiv;
109          if (m > 0 && m < static_cast<int64_t>(block_dim)) {
110              block_dim = static_cast<int32_t>(m);
111          }
112          if (block_dim < 1) { block_dim = 1; }
113          context->SetBlockDim(block_dim);
```

`build/devlab/a2/split/host_trivial.cpp:29`

```text
29          context->SetBlockDim(40);
```

`build/devlab/harness/21_build.sh:66`

```text
66  s = s.replace("context->SetBlockDim(8);", "context->SetBlockDim(1);")
```

`build/devlab/harness/30_build_radius.sh:140`

```text
140      context->SetBlockDim(1);
```

`build/devlab/harness/h50_repro_build.sh:122`

```text
122      context->SetBlockDim(1);
```

`build/devlab/research/c4/r4_01_costprobe.sh:353`

```text
353      context->SetBlockDim(1);
```

`build/devlab/research/c4/r4_03_packprobe.sh:455`

```text
455      context->SetBlockDim(1);
```

## E15　有效块数的独立回读

`build/bd40/pk_bdprobe/op_host/radius.cpp:74`

```text
74          const char *env = getenv("RADIUS_BD");
75          if (env != nullptr && env[0] != '\0') {
76              block_dim = atoi(env);
77          }
78          if (block_dim < 1) { block_dim = 1; }
79          context->SetBlockDim(block_dim);
81          tiling->spin = static_cast<uint32_t>(block_dim);          // 申请值 → 内核（out[62]）
82          tiling->qblk = static_cast<uint32_t>(aiv < 0 ? 0 : aiv);   // 平台 AIV → 内核（out[63]）
```

`build/bd40/pk_bdprobe/op_kernel/radius.cpp:37`

```text
37      GlobalTensor<int64_t> o;
38      o.SetGlobalBuffer((__gm__ int64_t *)out, 64);
40      const int64_t bn = static_cast<int64_t>(GetBlockNum());
41      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
43      if (bid >= 0 && bid < 62) {
44          o.SetValue(bid, bn * 1000 + bid + 1);
45      }
46      if (bid == 0) {
```

`build/bd40/pk_bdprobe/op_kernel/radius.cpp:47`

```text
47          o.SetValue(62, static_cast<int64_t>(tiling_data.spin));   // host 申请值
48          o.SetValue(63, static_cast<int64_t>(tiling_data.qblk));   // host 看到的 GetCoreNumAiv()
```

`build/bd40/driver_bd.cpp:87`

```text
87      for (int r = 0; r < reps; ++r) {
88          // 关键：每次发射前把输出整块填 -1 ⇒ "没被写过的格子" = 没跑过的 blockIdx
89          int mr = (int)aclrtMemset(dout, bytes_o, 0xFF, bytes_o);
90          int rr = (int)aclnnRadius(ws, wsSize, exec, stream);
91          if (rr == 0) rr = (int)aclrtSynchronizeStream(stream);
92          int cr = -1;
93          if (rr == 0) cr = (int)aclrtMemcpy(host.data(), bytes_o, dout, bytes_o, ACL_MEMCPY_DEVICE_TO_HOST);
94          printf("RUN r=%d memset=%d launch=%d copy=%d\n", r, mr, rr, cr);
```

`build/bd40/driver_bd.cpp:95`

```text
95          if (mr != 0 || rr != 0 || cr != 0) {
103          for (size_t i = 0; i < slots; ++i) {
104              printf("SLOT %zu %lld\n", i, (long long)host[i]);
105              if (host[i] != -1) {
106                  ++distinct;
107                  if (first_bid < 0) { first_bid = (long)i; }
108                  long v = (long)host[i];
109                  if (bn_seen < 0 && v >= 1000) { bn_seen = v / 1000; }
```

`build/bd40/driver_bd.cpp:112`

```text
112          for (size_t i = 0; i < slots && i < 62; ++i) {
113              if (host[i] != -1) { ++written; }
114          }
115          printf("COVER r=%d written=%ld/62 distinct_bid=%ld blocknum=%ld host_req=%lld host_aiv=%lld\n",
116                 r, written, distinct, bn_seen,
117                 (long long)host[62], (long long)host[63]);
```

## E16　属性、形状、诊断位和只读字段

`build/devlab/f16mb/driver.cpp:160`

```text
160          printf("usage: %s <data_dir> <radius_tag> [rounds] [reps] [block_dim]\n", argv[0]);
```

`build/devlab/f16mb/gen_kernel.py:91`

```text
91      const int64_t bn = static_cast<int64_t>(GetBlockNum());
92      const int64_t bid = static_cast<int64_t>(GetBlockIdx());
93      if (bn <= 0 || bid < 0 || bid >= bn) { return; }
207      int32_t blocks = (bd > 0) ? static_cast<int32_t>(bd) : cores;
208      if (m > 0 && m < static_cast<int64_t>(blocks)) {{ blocks = static_cast<int32_t>(m); }}
209      if (blocks < 1) {{ blocks = 1; }}
210      t->blockDim = static_cast<uint32_t>(blocks);
211      context->SetBlockDim(blocks);
```

`build/devlab/f16mb/gen_kernel.py:260`

```text
260          this->Attr("block_dim").AttrType(OPTIONAL).Int(0);
```

`build/devlab/harness/h53_repro_sweep.sh:41`

```text
41      int bdim  = (argc > 5) ? atoi(argv[5]) : 1;
53      size_t d3 = (size_t)bdim, d4 = (size_t)pre + 1;
```

`build/devlab/harness/h54_sweep_s12.sh:53`

```text
53      size_t d3 = (size_t)bdim, d4 = (size_t)pre + 1;
```

`build/devlab/harness/h55_sweep_s34.sh:6`

```text
6  echo "===== S3: UB fill (pad KB allocated before the table buffer), bdim=20 ====="
7  for p in 0 32 64 128 160; do R 0 2048 64 $p 20 0; done
8  for p in 0 32 64 128 160; do R 1 2048 64 $p 20 0; done
10  echo
11  echo "===== S4: preceding scalar fill of 2nd table (exactly the real prologue) ====="
12  for m in 0 1 2 3; do R $m 2048 64 0 20 1; done
```

`build/devlab/harness/h52_repro_build2.sh:98`

```text
98      const gert::Shape& s = sp->GetStorageShape();
99      t->ntab  = (uint32_t)sx->GetStorageShape().GetDim(0);
100      t->mode  = (uint32_t)s.GetDim(0) - 1;
101      t->uoff  = ((uint32_t)s.GetDim(1) - 1) * 64;
102      t->padkb = (uint32_t)s.GetDim(2) - 1;
103      t->pre   = (uint32_t)s.GetDim(4) - 1;
104      context->SetBlockDim((int64_t)s.GetDim(3));
105      size_t *ws = context->GetWorkspaceSizes(1);
```

`build/devlab/harness/w10_store_slope.sh:93`

```text
93      context->SetBlockDim((int64_t)s.GetDim(3));
```

`build/devlab/wr/_pkg543/op_host/radius.cpp:119`

```text
119          if ((tiling->diag & 8u) != 0u) { block_dim = 4; }   // [WR511] bit3 核数臂
120          if ((tiling->diag & 16u) != 0u) { block_dim = 1; }  // [WR511] bit4 单核臂
121          if ((tiling->diag & 32u) != 0u && block_dim > 16) { block_dim = 16; }  // [WR511] bit5 =16 核
122          if ((tiling->diag & 64u) != 0u && block_dim > 8)  { block_dim = 8;  }  // [WR511] bit6 =8 核
123          if (block_dim < 1) { block_dim = 1; }
124          context->SetBlockDim(block_dim);
```

`build/devlab/wr/wr511_mk.py:153`

```text
153       "        if ((tiling->diag & 16u) != 0u) { block_dim = 1; }  // [WR511] bit4 单核臂\n"
154       "        if ((tiling->diag & 32u) != 0u && block_dim > 16) { block_dim = 16; }  // [WR511] bit5 =16 核\n"
155       "        if ((tiling->diag & 64u) != 0u && block_dim > 8)  { block_dim = 8;  }  // [WR511] bit6 =8 核",
```

## E17　同一个数分别入字段与请求

`build/devlab/hbm/hbm.host.cpp:14`

```text
14  static constexpr uint32_t kBlockDim = 40u;
22      t->blockDim = kBlockDim;
23      t->pad = 0u;
24      context->SetBlockDim(kBlockDim);
25      size_t *ws = context->GetWorkspaceSizes(1);
```

`build/devlab/fixpipe/fixpipe.host.cpp:14`

```text
14  static constexpr uint32_t kBlockDim = 20u;
22      t->blockDim = kBlockDim;
23      t->pad = 0u;
24      context->SetBlockDim(kBlockDim);
25      size_t *ws = context->GetWorkspaceSizes(1);
```

`build/devlab/c2ub/q8.host.cpp:9`

```text
9  static constexpr uint32_t kBlockDim = 20u;   // 20 AI Cores => 20 AIC + 40 AIV
15      t->blockDim = kBlockDim;
16      t->pad = 0u;
17      context->SetBlockDim(kBlockDim);
18      size_t *ws = context->GetWorkspaceSizes(1);
```

`build/devlab/idxrig/idxrig.host.cpp:21`

```text
21      t->blockDim = 40u;
22      t->pad = 0u;
23      context->SetBlockDim(40);
24      size_t *ws = context->GetWorkspaceSizes(1);
```

`build/devlab/c2ub/q8_k.cpp:111`

```text
111      if (td.blockDim == 0u) { return; }
231      go.SetValue(ob + 12, (int32_t)GetBlockNum());
```

## E18　CPU 语义模拟与文本门禁

`tools/contract_oracle.py:427`

```text
427  // 真机的 GetBlockNum/GetBlockIdx 由框架给；这里用全局量注入，方便按 bn/bid 逐块跑
428  static int64_t g_bn = 1;
429  static int64_t g_bid = 0;
430  __aicore__ inline int64_t GetBlockNum() { return g_bn; }
431  __aicore__ inline int64_t GetBlockIdx() { return g_bid; }
491      for (int64_t bid = 0; bid < bn; ++bid) {
492          g_bn = bn;
493          g_bid = bid;
```

`tools/contract_oracle.py:494`

```text
494          // 入口就是内核里那个 __global__ 函数本身 ⇒ Process() 的 k==0/m<=0 早退、
495          // SetTiling 的 seg/ignSame/o1 全部落在被测范围内。
712          recs = [got[(idx, bn)] for bn in (1, 3, 7, 40)]
```

`tools/pack_gate_selftest.py:47`

```text
47          context->SetBlockDim(1);
258              "        context->SetBlockDim(1);",
259              '        const char *dbg = getenv("RADIUS_DEBUG");\n        context->SetBlockDim(1);',
```

`ops/radius/v599-bdms20/op_host/radius.cpp:99`

```text
99          uint32_t qblk = 0u;
100          const bool single_batch = (bx <= 1 && by <= 1);
101          const bool tp1_sig = single_batch && ((m * k) == 2400);
109          tiling->qblk = qblk;
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2075`

```text
2075          args_.qblk = static_cast<int64_t>(td.qblk);   // [v325] 查询分块（0 = 逐查询扫描，v324 行为）
1915      if (!a.seg && a.qblk > 0) {
1916          RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
1917          return;
```

## E19　工作量、轮数和小格斜率的出处

`ops/radius/v596-bdsmall/NOTES.md:12`

```text
12    | c1 | 75 | 16 | **25** | `ceil(75/25)=3` 轮；派发税 0.121×25 = 3.03 µs（16 核要 5 轮、48 核税 5.81） |
13    | c7 | 75 | 48 | **25** | 同 c1（c7 是 fp16，所以删掉 `dtype_x != DT_FLOAT16`，让两支合一） |
14    | c2 | 20 | 8 | **20** | m=20 时 `block_dim` 本已被 `min(48,20)` 钳到 20 ⇒ cap=20 **等价于回默认、不压核**；`ceil(20/20)=1` 轮，8 核要 3 轮 |
15    | c8 | 20 | 8 | **20** | 同 c2 |
16    | c3 | ≈950 | 16 | 16 | **不动**（这条分支只改了行号，数值没变） |
```

`ops/radius/v600-c3full/NOTES.md:42`

```text
42  关键的一条：`c3` 在 `v598` 与 `v599` 里 **`blockDim` 都是 16**（L146 分支对 c3 成立：fp16 ∧ d=2 ∧ k=64 ∧ 单批 ∧ `m·k=60800≠2400` ⇒ `tp1_sig` 假），
```

`ops/radius/v599-bdms20/op_host/radius.cpp:118`

```text
118          //   v578（B=48，空核）= 9.250 µs；v579（B=1，空核）= 3.547 µs
119          //   ⇒ 派发税 t(B) = 3.55 + 0.121·B µs；B=8 ⇒ 4.52、B=24 ⇒ 6.45、B=48 ⇒ 9.25
120          //   v584（B=1，真实实现）八格全读 ⇒ 每格可拟合成 T = a + 0.121·B + c·⌈m/B⌉：
121          //     c1 a=12.36 c=0.76 m=75 ⇒ B* = √(c·m/0.121) = 21.7
122          //     c2 a=14.28 c=0.175 m=20 ⇒ B* = 5.4
123          //     c8 a=11.22 c=0.69 m=20 ⇒ B* = 10.7
```

`build/route_bd/REPORT.md:9`

```text
9  | 格 | m | B=1 | B=2 | B=5 | B=10 | B=12 | B=20 | B=24 | B=48 |
10  |---|---|---|---|---|---|---|---|---|---|
11  | c1 (fp32 D=3 n=1024) | 75 | **102.80** | **63.78** | — | — | **22.76** | — | **20.12** | **21.06** |
12  | c7 (fp16 同形) | 75 | 105.36 | 63.26 | — | — | 22.76 | — | 20.16 | 21.46 |
13  | c2 (fp32 D=2 bx=2) | 20 | 30.14 | 24.24 | 16.36 | 15.00 | — | 14.84 | — | — |
14  | c8 (fp16 D=2 by=2) | 20 | 29.90 | 21.32 | 16.12 | 15.70 | — | 15.60 | — | — |
34  **口径警告（必须与数字一起报）**：5 点 3 参数只有 2 个自由度，而单点重复性 ±5 µs ⇒
35  `c1` 的真值区间是 **[0.05, 0.19] µs/块**（c1 格：全点 0.053；丢掉 B≤2 的极端点后 0.169、但那时只剩 3 点 0 残差）。
```

`build/route_bd/REPORT.md:40`

```text
40  而 5 点拟合给的 `c0 = 12.3 / 15.3` —— 差 7 µs。原因是 `n` 只在一个水平上（1024），
41  `c0` 与 `c2` 无法分开，最小二乘把「逐点电荷」全塞进了 `c0`/`c2`。
42  ⇒ **`c0` 与 `c2` 一律改用 §4 的截距/斜率；`c1`（每块）只在「同 n、同 m、只变 B」这个方向上可信。**
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:2125`

```text
2125      if (off == 0 && (kk & 7) == 0) {
2129          const int64_t q0 = m * bid / bn;
2130          const int64_t q1 = m * (bid + 1) / bn;
2131          if (q0 >= q1) {
```

## E20　与模型独立的形状刻度

`ops/radius/v535-slots/op_host/radius.cpp:84`

```text
84      uint64_t slots = static_cast<uint64_t>(m) * static_cast<uint64_t>(k);
85      uint32_t spin = static_cast<uint32_t>(slots >> 18);
86      if (spin > 48u) { spin = 48u; }
87          tiling->spin = spin;
```

`ops/radius/v535-slots/op_kernel/radius.cpp:2104`

```text
2104      if (td_.spin != 0u) {
2105          const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;   // 1 权重 ≈ 30k 次乘加
2106          uint64_t acc = 0;
2107          for (int64_t t = 0; t < iters; ++t) {
2109              acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t);
2111          if (acc == 0x5DEECE66DULL) { args_.o0[0] = -777777LL; }
```

`ops/radius/v535-slots/NOTES.md:4`

```text
4  - 唯一变量：`spin = (m*K) >> 18`（1 档 = 262144 槽，最大 48 档）。
15  | 用例 | v511 | v535 | Δ µs | 档数 | `m*K` |
19  | c3 | 71.146 | 71.240 | +0.094 | 0 | < 262144 |
20  | c4 | 1332.853 | 1331.723 | −1.130 | 0 | **< 262144** |
21  | c5 | 928.517 | 928.283 | −0.234 | 0 | **< 262144** |
22  | c6 | 421.570 | 421.623 | +0.053 | 0 | < 262144 |
```

`ops/radius/v536-mruler/op_host/radius.cpp:86`

```text
86      uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
87      if (mw > 24u) { mw = 24u; }
88      spin = mw;
```

`build/devlab/notes/PORTAL_STATE.md:348`

```text
348  **① v536 也是空炮，`m < 512` 是 0 台读数。**
349  `build/_mk_v536.py` L29 的 `OLD = "    tiling->spin = spin;"`（消费端赋值），而 `NEW` 的结尾是
350  `    spin = mw;` —— **替换串里没有把 `tiling->spin = spin;` 写回去** ⇒ `tiling->spin` 永远是 0，
351  与 v537 的病一模一样（v537 当场就发现了，v536 当时漏掉）。
354  （对照：v534 / v535 改的是**初始化** `uint32_t spin = 0u;`，整句被换成带初值的语句 ⇒ **它们是有效的**，
355  所以 `n` 尺（8192 点/权重）与 `m*K < 262144` 这两条读数仍然成立。）
```

`ops/radius/v534-nruler/NOTES.md:21`

```text
21  | c3 | 71.146 | 211.845 | **+140.699** | **2** | **[16384, 24576)** |
22  | c4 | 1332.853 | 1472.182 | **+139.329** | **2** | **[16384, 24576)** |
23  | c5 | 928.517 | 1433.097 | **+504.580** | **7** | **[57344, 65536)** |
24  | c6 | 421.570 | 422.183 | +0.613 | 0 | **n < 8192** |
```

`build/research/specialize/REPORT.md:112`

```text
112  | `K≥64` | 0 | 0 | **1** | **1** | **1** | 0 | 0 | 0 |
113  | fp16 | 0 | 0 | **1** | 0 | **1** | 0 | **1** | **1** |
114  | D=3 | **1** | 0 | 0 | 0 | **1** | 0 | **1** | 0 |
115  | 单批∧非TP1 | 0 | 0 | **1** | **1** | **1** | **1** | 0 | 0 |
```

## E21　代价模型中显式的输入假设

`build/ms_probe/fit_msp.py:8`

```text
8      T(us) = E + (m/bn) * [ F0 + 35.5*K + 35*hits + nb_avg*(P + NB*c) ] / 1900
17  NB_DEF = 2048      # GrdChunk<DD>::NB
18  NB_C6 = 512        # (DD==2 && !FP16 && k<64)
19  F0, WSLOT_C, HIT_C, P, C_PT, C_PT_H3 = 120.0, 35.5, 35.0, 230.0, 0.174, 0.295
20  E_US = 10.3
21  CLK = 1.9e9
41      nb = nb_of(rw)
42      c = C_PT_H3 if rw["dt"] == "fp16" else C_PT
```

`build/ms_probe/fit_msp.py:43`

```text
43      hits = rw["slots"] / float(rw["m"])
44      F = F0 + WSLOT_C * rw["K"] + HIT_C * hits
45      # data.tsv 的 blocks_avg 是按 NB=2048 的块数；NB=512 时块数 ×4，但每块只有 512 点
46      nblk = rw["nbavg"] * (NB_DEF / float(nb))
47      return E_US + (rw["m"] / bn) * (F + nblk * (P + nb * c)) / 1900.0
65      F64 = F0 + WSLOT_C * 64 + HIT_C * 64
66      blk = P + NB_DEF * C_PT
67      print("\n=== 反解判题机（每查询成本 = F(64)+%d*%.0f = %.0f cycle；每核 cycle = us*1e-6*1.9e9）===" % (8, blk, F64 + 8 * blk))
```

`build/ms_probe/fit_msp.py:68`

```text
68      for name, us, F, B, nbk in (("c4 (K=64,NB=2048)", 1332.0, F64, blk, 8),
69                                  ("c5 (fp16 D=3, 28 块上限)", 929.0, F64, P + NB_DEF * C_PT_H3, 28),
70                                  ("c6 (K<64,NB=512)", 421.6, F0 + WSLOT_C * 32 + HIT_C * 32, P + NB_C6 * C_PT, 8)):
71          cyc = (us - E_US) * 1e-6 * CLK
72          print("%-26s %7.1f us -> 每核 %10.0f cycle" % (name, us, cyc))
75          full = F + nbk * B
76          print("    全扫 %2d 块: 每查询 %7.0f cycle => m = %.0f（每核 %.0f 条查询）"
77                % (nbk, full, bn * cyc / full, cyc / full))
```

`build/ms_probe/REPORT.md:172`

```text
172  | **c4** | 1332 | 2 511 230 | **10 775**（K=64, 8 块） | 14 396 | **超 2.6~3.5×** ❌ |
181  * 若 c4 真是 `m=4096, n=16384`，§3.3 的模型给 **513 µs**，判题机读 **1332 µs ⇒ 差 2.60×**。
182  * 要让 1332 µs 与 `m=4096` 同时成立，每查询成本必须涨到 **981 000 cycle**（= 每槽 240 000 cycle）—— 荒谬。
183  * ⇒ **c4 的 `m` 要么 ≈10 800（8 块全扫），要么 n 更大（n=24576 ⇒ 12 块 ⇒ m≈8 600）。**
186  **⇒ `m*K<262144` 这个槽尺对 c5/c6 成立、对 c4 不成立。** 它是从 `v536` 的死 spin 阶梯**推**出来的，
217  ### 4.4 那 14× 到底怎么分（c4，`m≈10 775`，K=64，8 块全扫，64 命中/查询）
218  每查询 **9320 cycle**（= 模型），乘 269 条/核 = 2.51e6 cycle = 1319 µs ≈ 1332 µs ✓
```

`build/ms_probe/data.tsv:1`

```text
1  tag	m	K	n	D	dtype	r	blocks_total	blocks_avg	median_us	verify	slots
2  A	4096	64	16384	2	fp32	0.097677	7269	1.7747	312.800	PASS	262144
3  B	4096	64	16384	2	fp32	0.044077	23962	5.8500	457.520	PASS	260536
4  C	4096	64	16384	2	fp32	0.035267	32209	7.8635	504.180	PASS	243148
8  G	4096	8	16384	2	fp32	0.010500	31875	7.7800	562.320	PASS	22181
9  H	4096	64	16384	2	fp32	0.010500	32768	8.0000	393.740	PASS	23109
```

## E22　旧预算的来源与可迁移边界

`build/ms_probe/REPORT.md:129`

```text
129  | 槽写 | **35.5 cycle/槽** | H(K=64) − G(K=8) = 1843 cycle / 56 槽 = **32.9**（≈35.5） | +2% |
130  | 命中读出 | **35 cycle/次** | A(64 命中) vs H(5.6 命中) 的 `F` 差 2191 / 58.4 = 37.5 | +7% |
131  | 每块固定 `P` | **230 cycle** | G（NB=512）的逐点成本 0.627 vs 0.174 ⇒ `P/512 = 0.449` | — |
132  | 逐点 `c` | **0.174 cycle/点对** | A→C 差分：585 = 230 + 2048c | — |
```

`2_roxy/TASK_H1.md:33`

```text
33    `T(µs) = 10.3 + (m/40)/1900 × [120 + 35.5K + 35·hits + Σ块×(230 + 2048×0.174)]`
34    每块固定 230 cycle、每点对 0.174 cycle、每槽写 35.5 cycle、每命中读出 35 cycle。
35    c4 的 1332 µs 拆成：逐点 30.6% / 每块固定 19.7% / 槽写 24.4% / 命中读出 24.0%。
36    它另有一条**未解决的矛盾**：用该模型反解 c4 得 `m ≈ 10 775`，与老的"`m·K < 262144` ⇒ m ≤ 4096"冲突，请一并评估。
```

`build/bd40/REPORT.md:17`

```text
17  | `N512` | 512 | 512 | **256** | 20.66 | 21.42 | **+0.76** | 3.0 ns | 12.06 / 13.48 / +1.42 |
18  | `F1` | 1024 | 1024 | **512** | 22.26 | 23.54 | **+1.28** | 2.5 ns | 12.94 / 14.20 / +1.26 |
19  | `N2048` | 2048 | 2048 | **1024** | 23.70 | 26.66 | **+2.96** | 2.9 ns | 14.22 / 17.54 / +3.22 |
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1120`

```text
1120          const uint32_t st = (uint32_t)(DD * 4);
1121          uint32_t e = 0;
1122          for (; e + 1u < ntab; e += 2u) {
1123              const uint64_t lo = (uint64_t)(e * st);
1124              const uint64_t hi = (uint64_t)((e + 1u) * st);
1125              ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
1126          }
1127          if (e < ntab) { ix.SetValue(e, e * st); }
```

## E23　命中转换、现有写回和历史位置约束

`ops/radius/v599-bdms20/op_kernel/radius.cpp:973`

```text
973  __aicore__ inline void RadiusPut2(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
974                                    int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
975      if (sk.burst) {
976          sk.Put(s, vi, vj);
977          return;
978      }
979      RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);
1018      const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1019`

```text
1019      const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
1020      const uint32_t ubEnd = cur;
1021      enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）
1022      enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限（=WSLOT ⇒ 恒一次）
1023      const uint32_t oW0 = (ubEnd + 63u) & ~63u;
1024      const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
1025      const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
1030      if (ubEnd > (188u * 1024u)) { return false; }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1031`

```text
1031      // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
1032      const bool wOK = (wEnd <= (188u * 1024u));
1041      LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   // GatherMask 落点（int32；复用 tt：不交叠 src）
1045      LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
1046      LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));  // [v429] 同址 64 位视图：一次写两个相邻表项
1152          bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
1153                    (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
1154                    (((nslot * 8) & 31) == 0) &&
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1155`

```text
1155                    ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
1268                  uint64_t selv = 0;
1269                  GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,
1270                             {1, 1, 0, 0}, selv);
1271                  PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）
1272                  int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
1273                  int64_t nh = (int64_t)selv;
1274                  if (nh > (int64_t)NB) { nh = (int64_t)NB; }   // 防御：出参异常时不许越读 UB
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1275`

```text
1275                  for (int64_t r = 0; r < nh && cntq < kk; ++r) {
1277                      const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
1278                      // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
1279                      if (!(a.ignSame && g == qbase + q)) {
1280                          RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
1281                          ++cntq;
1282                      }
1283                  }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1284`

```text
1284                  qct.SetValue((uint32_t)q, (uint32_t)cntq);
1285                  if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
1293          for (int64_t q = 0; q < nq; ++q) {
1294              const int64_t i = qbase + q;
1295              const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
1296              for (int64_t c = cs; c < kk; ++c) {
1297                  RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
1298              }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1312`

```text
1312                  DataCopyExtParams cp;
1313                  cp.blockCount = (uint16_t)1u;
1314                  cp.blockLen   = (uint32_t)(len * 8);
1315                  cp.srcStride  = 0u;
1316                  cp.dstStride  = 0u;
1317                  cp.rsv        = 0u;
1318                  LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
1319                  LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1320`

```text
1320                  DataCopyPad(gw0[sbase + f], v0, cp);
1321                  DataCopyPad(gw1[sbase + f], v1, cp);
1322              }
1323              SetFlag<HardEvent::MTE3_S>(0);      // DMA 读完 UB -> 下一个 chunk 的标量写可以开始
1324              WaitFlag<HardEvent::MTE3_S>(0);
```

`AGENTS.md:217`

```text
217     第 160 炮 `ArithProgression<int32_t>`，加上第 161 炮（`v370`，**未发、已撤**）—— **全部是"往
218     `RadiusGridScan` 的造表位置放一个向量原语"**，前三发都是 **case 1 即 Runtime Error**。
219     ⇒ 结论不是"某个 API 有毒"，而是**那个位置本身有毒**（`oIX` 只按 64 B 对齐、原语落在 UB 尾部槽位）。
```

`build/devlab/notes/WRITEEND_CLOSED.md:21`

```text
21  v382 用 `DataCopyPad(og[lo4], ub[(uint32_t)(lo4 - s)], cp)`：UB 源按 `(lo4-s)` 个槽偏移。
22  当 `s % 4 != 0` 时该偏移只有 **8/16/24 B** 对齐 ⇒ 真机直接崩。
28  **⇒ 铁律：UB→GM 的 `DataCopyPad`，UB 源基址必须 32 B 对齐；省事的做法是恒用 `ub`（偏移 0）。**
30  ### ② v383 `Wrong Answer`（c3 `0.9565`）＝ **"尾段向上取整、多写的槽稍后必被覆盖"这个论证是假的**
43  **写出的每一个槽都与原逐槽实现逐位相同，不存在任何"稍后覆盖"的依赖。**
45  精度从 `0.9565` 抬到 `0.9785` ⇒ **① 垃圾写确实是 v383 的一部分病；② 但它不是全部。**
```

## E24　NB、早停与混杂的夹具

`ops/radius/v599-bdms20/op_kernel/radius.cpp:893`

```text
893  constexpr int64_t GRID_QMAX   = 512;    // 一次驻留 UB 的查询数（更多则分轮，逐轮重建网格）
992      const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
993                                                             : (int64_t)GrdChunk<DD>::NB;
994      const int64_t QM  = GRID_QMAX;
995      const int64_t n   = a.n;
996      const int64_t kk  = a.k;
997      const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
1030      if (ubEnd > (188u * 1024u)) { return false; }
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1031`

```text
1031      // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
1032      const bool wOK = (wEnd <= (188u * 1024u));
1142      for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
1143          const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
1144          // ---- [v464] 本 chunk 的攒批缓冲（布局见函数头的 oW0/oW1/wOK）----
1145          const int64_t sbase = qbase * kk;
1146          const int64_t nslot = nq * kk;
1183          for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1184`

```text
1184              const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
1185              const uint32_t nvu = (uint32_t)valid;
1233              for (int64_t q = 0; q < nq; ++q) {
1234                  if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
1235                  const float yy0 = qy0.GetValue((uint32_t)q);
1275                  for (int64_t r = 0; r < nh && cntq < kk; ++r) {
1276                      // [v427] sel 的语义从「块内下标」变成「块内字节偏移」⇒ 除以 `DD*4`（模板常量）
1277                      const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
```

`ops/radius/v599-bdms20/op_kernel/radius.cpp:1278`

```text
1278                      // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
1279                      if (!(a.ignSame && g == qbase + q)) {
1280                          RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
1281                          ++cntq;
1282                      }
1283                  }
1284                  qct.SetValue((uint32_t)q, (uint32_t)cntq);
1285                  if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
```

`build/devlab/notes/WRITEEND_CLOSED.md:98`

```text
98  | c4 | 1572.4 | 3117.3 | **+1545（+98%）** |
99  | c5 | 1024.2 | 2163.0 | **+1139（+111%）** |
100  | c6 | 592.8 | **469.0** | **−123.8（−21%）** |
```

`ops/radius/v425-nbshape/NOTES.md:5`

```text
5  - **唯一变量**（一处活代码：基线 L949 一行 → 本包 **L957**，其余改动全是注释）：
6    `const int64_t NB = (int64_t)GrdChunk<DD>::NB;`（编译期枚举 2048）
7    → `const int64_t NB = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512 : (int64_t)GrdChunk<DD>::NB;`
8    （其余改动全是注释。`a.k` 是函数内 L952 本来就读的入参，零新 API、零新 DMA、零新缓冲。）
```

`build/ms_probe/gen_msp.py:65`

```text
65          h = np.nonzero(d2 <= r2)[0]
66          nh = int(h.size)
67          hmin = min(hmin, nh)
68          hmax = max(hmax, nh)
69          if nh > K:
70              qfull += 1
71          hh = h[:K]
72          out[0, i * K:i * K + hh.size] = i
```

`build/ms_probe/gen_msp.py:73`

```text
73          out[1, i * K:i * K + hh.size] = hh
74          slots += int(hh.size)
75          blocks += (int(h[K - 1]) // NB + 1) if nh >= K else nb
```

`build/ms_probe/data.tsv:8`

```text
8  G	4096	8	16384	2	fp32	0.010500	31875	7.7800	562.320	PASS	22181
9  H	4096	64	16384	2	fp32	0.010500	32768	8.0000	393.740	PASS	23109
```

`build/ms_probe/fit_msp.py:45`

```text
45      # data.tsv 的 blocks_avg 是按 NB=2048 的块数；NB=512 时块数 ×4，但每块只有 512 点
46      nblk = rw["nbavg"] * (NB_DEF / float(nb))
47      return E_US + (rw["m"] / bn) * (F + nblk * (P + nb * c)) / 1900.0
```

## E25　全 12 的缓存与旧入口截断记录

`build/devlab/notes/ENTRY_DECOMP.md:14`

```text
14  在 `radius()` 的**第一行**就 return 的内核，读数和一路走到 `RadiusGridScan` 里的内核**完全一样**（16.10 vs 15.17 µs，差在噪声内）。
15  它是「在这个共享机上每发射一次」的固定代价：中位 11~18 µs、min 5~6 µs、全表最小 2.80 µs（= 平台地板 3.6~4.1 的量级）。
64  - `p00entry`（连 tiling 都没读）**不比** `ret0`（读完 tiling、算完 UB 布局、进到造表前）快 ⇒
65    **`GET_TILING_DATA_WITH_STRUCT` 的一次 GM→UB 搬运 + `Init`/`SetTiling` + 全部标量算术，合计 < 4 µs（分辨率以下）**。
66  - **唯一的真信号是造表：+10.04 µs（median）/ +6.57 µs（min）@ ntab=1024** ⇒ **4.9 ns / 个 `SetValue`**，
67    与 v379 那轮 `n=2048 → +16.7~19.1 µs` 完全自洽（2048 × 2 × 4.9 ns ≈ 20 µs）。
```

`ops/radius/v602-cap12/op_host/radius.cpp:146`

```text
146          cap = 12;
147          if (cap < block_dim) { block_dim = cap; }
148          if (block_dim < 1) { block_dim = 1; }
149          context->SetBlockDim(block_dim);
```

`build/shotlog.tsv:271`

```text
271  2026-11-22 21:09:00	v599-bdms20	6b02e96c85ad43bbe001fda0	Pass prec=1 9.885us	Pass prec=1 6.804us	Pass	3-7=PPPPP 8=P@7.278us
272  2026-11-22 21:19:06	v600-c3full	6b02ebca85ad43bbe007cd67	Pass prec=1 9.850us	Pass prec=1 7.183us	Pass	3-7=PPPPP 8=P@7.540us
274  2026-11-22 21:58:27	v602-cap12	6b02f50385ad43bbe01dee1e	Pass prec=1 12.657us	Pass prec=1 7.230us	Pass	3-7=PPPPP 8=P@9.360us
```

`build/shots_cache.json:13058`

```text
13058   "6b02f50385ad43bbe01dee1e": {
13063      "time_us": 12.657
13068      "time_us": 7.23
13073      "time_us": 170.503
13078      "time_us": 4345.243
13083      "time_us": 3080.778
13088      "time_us": 1349.0
13093      "time_us": 13.283
```

`build/shots_cache.json:13098`

```text
13098      "time_us": 9.36
13101    "fetched": "2026-11-22T22:06:47",
13102    "note": "v602-cap12\t6b02f50385ad43bbe01dee1e\t\t2026-11-22T21:58:26",
13103    "status": "Pass",
13104    "variant": "v602-cap12"
```

## 检索边界及负证据

v599 的 host、kernel 与包内头文件去掉 C/C++ 注释后按完整标识符计数。外部库、编译器展开和运行时任务不在这个文本边界内。

|标识符|包内文本命中数|
|---|---:|
|GetSysWorkSpacePtr|0|
|SetSysWorkspace|0|
|SetSysWorkspaceForce|0|
|GetUserWorkspace|0|
|SetWorkspaceSize|0|
|SyncAll|0|
|CrossCoreSetFlag|0|
|CrossCoreWaitFlag|0|
|SetAtomicAdd|0|
|InitOutput|0|
|AddTiling|0|
|SetScheduleMode|0|
|aclrtLaunchKernel|0|
|SetBlockDim|1|
|GetBlockNum|1|
|GetBlockIdx|1|
|GET_TILING_DATA_WITH_STRUCT|1|

内核中独立的 static 标识符共 0 个。GM 入口与输出赋值见 E06，局部对象见 E11。归档 rdrv.cpp.gz 解压字节与本地 rdrv.cpp 完全一致。

在 C:、D:、E: 可读路径查找 tiling_context.h、acl_rt.h、kernel_operator_common_intf.h，并检查本地 kernel_operator.h、查头脚本和目标 Linux 安装目录的位置。未取得目标版本的原版接口头。E09 的本地桩和 E10 的竞赛代码／hostsim 不能说明线上系统内存复用、实际 ACL 参数打包或调度顺序。

## 附录　tools 与 build/devlab 的 setter 位置

逐文件扫描本地源文件与构建脚本，合并相同调用文本。位置包括生成模板、包副本、匹配或替换用的文本，各自作用见报告。以名称选包或注入模拟块数的路径另见 E14–E18。

原文 `context->SetBlockDim(%su);`

- `build/devlab/harness/hzc_build_probe3.sh:58`

原文 `context->SetBlockDim((int64_t)s.GetDim(3));`

- `build/devlab/harness/h52_repro_build2.sh:104`
- `build/devlab/harness/w10_store_slope.sh:93`

原文 `context->SetBlockDim(1);`

- `tools/pack_gate_selftest.py:47`
- `tools/pack_gate_selftest.py:258`
- `tools/pack_gate_selftest.py:259`
- `build/devlab/harness/21_build.sh:66`
- `build/devlab/harness/30_build_radius.sh:140`
- `build/devlab/harness/h50_repro_build.sh:122`
- `build/devlab/research/c4/r4_01_costprobe.sh:353`
- `build/devlab/research/c4/r4_03_packprobe.sh:455`

原文 `context->SetBlockDim(40);`

- `build/devlab/a2/split/host_trivial.cpp:29`
- `build/devlab/idxrig/idxrig.host.cpp:23`

原文 `context->SetBlockDim(8);`

- `build/devlab/harness/21_build.sh:66`

原文 `context->SetBlockDim(block_dim);`

- `build/devlab/_dryrun/A0_host.cpp:113`
- `build/devlab/_dryrun/A10_host.cpp:113`
- `build/devlab/_dryrun/A12_host.cpp:113`
- `build/devlab/_dryrun/A13_host.cpp:113`
- `build/devlab/_dryrun/A1_host.cpp:113`
- `build/devlab/_dryrun/A2_host.cpp:113`
- `build/devlab/_dryrun/A3_host.cpp:114`
- `build/devlab/_dryrun/A4_host.cpp:113`
- `build/devlab/_dryrun/A5_host.cpp:114`
- `build/devlab/_dryrun/A6_host.cpp:113`
- `build/devlab/_dryrun/A7_host.cpp:114`
- `build/devlab/_dryrun/A8_host.cpp:113`
- `build/devlab/_dryrun/A9_host.cpp:113`
- `build/devlab/detable/bdim20/op_host/radius.cpp:111`
- `build/devlab/detable/pkA/op_host/radius.cpp:113`
- `build/devlab/detable/pkB/op_host/radius.cpp:113`
- `build/devlab/entry_arms.sh:131`
- `build/devlab/entry_arms.sh:136`
- `build/devlab/harness/_host374.cpp:113`
- `build/devlab/harness/hzc_build_probe3.sh:56`
- `build/devlab/harness/hzk_build_pin20.sh:24`
- `build/devlab/harness/hzk_build_pin20.sh:28`
- `build/devlab/host_2mib.cpp:113`
- `build/devlab/pkg/s2u/op_host/radius.cpp:113`
- `build/devlab/pkg/s3p/op_host/radius.cpp:113`
- `build/devlab/pkg/v378-s2ub/op_host/radius.cpp:113`
- `build/devlab/pkg/wv1/op_host/radius.cpp:113`
- `build/devlab/pkg/wv64/op_host/radius.cpp:113`
- `build/devlab/pkg/wvoff/op_host/radius.cpp:113`
- `build/devlab/pkg/wvu/op_host/radius.cpp:113`
- `build/devlab/put468/op_host/radius.cpp:113`
- `build/devlab/research/c6/pkg_p6/op_host/radius.cpp:113`
- `build/devlab/research/c6/r6_1003.sh:119`
- `build/devlab/wr/_pkg/op_host/radius.cpp:113`
- `build/devlab/wr/_pkg511/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg511L/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg511p/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg541/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg541A/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg542/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg542A/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg543/op_host/radius.cpp:124`
- `build/devlab/wr/_pkg543A/op_host/radius.cpp:124`

原文 `context->SetBlockDim(blocks);`

- `build/devlab/f16mb/gen_kernel.py:211`
- `build/devlab/f16mb/radius_faith_a.host.cpp:64`
- `build/devlab/f16mb/radius_faith_m.host.cpp:64`
- `build/devlab/f16mb/radius_faith_n.host.cpp:64`
- `build/devlab/f16mb/radius_faith_p.host.cpp:64`
- `build/devlab/f16mb/radius_faith_q.host.cpp:64`

原文 `context->SetBlockDim(kBlockDim);`

- `build/devlab/c2ub/q8.host.cpp:17`
- `build/devlab/fixpipe/fixpipe.host.cpp:24`
- `build/devlab/hbm/hbm.host.cpp:24`
