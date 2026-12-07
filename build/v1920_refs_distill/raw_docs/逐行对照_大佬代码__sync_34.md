# sync_34 · 34 号（snnu v189 上半 1-2550）手册增补

来源：`34_snnu_我方v189_上半逐行.md`；行号均指 snnu v189 `linalg_pinv.cpp`。**不直接改 playbook 原文件。**

## R2 死亡名单新增

- L934 `slotF`：死指针，全文仅此一处（[V20] 投票写删了指针没删）。
- L944-945/1006 `allOk`：`uint32_t allOk = 1u; (void)allOk;` + 永假 `if (allOk==0u) return`，[V19] 投票绕过后的死控制流。
- L411/860 `sA`：`const float sA = 1.0f;` 使 gatePass 的 `sA > 0.0f` 恒真——假条件项。
- L1307 `colv()`：死访问器，正文零调用（pcol() 已成单一真源），仅注释提及。
- L2156-2169 `PinvCore::ApplyH`：Householder 应用助手全文件无调用。
- L388-389 `SND/RCV`：UB 别名建而未用；L406 UG 写 1.0f 只喂已死的 sA 读。
- L1485-1489（QrInv）`PN.SetValue(t*Bzp+kk, vv)`：读出再原样写回的同值标量往返。
- L870-877/902-908 `fstep/fbase`：`for(i<n-1) fstep += 1.0f;` 伪标量计算（v160 在 L412-414 已换 cast，此处漏网），且嵌在 per-s 循环里重复算。
- L1690 `(void)rtolEff;`：One() 里算完即弃，LU 路 rtol 语义为空。
- L104/1168/1216/1218：CIFAbs/FastAbs/FAbs/BFAbs 四份 abs；FastSqrt 两份（L128/L1171）、FastInvSqrt(L1183) 疑似死。

## R4 案例库新增（编号硬分配 K129-K136）

- **K129**（L739-745）[v123]：atomic store 在 C 落地前发出 → 四个大点全 WA（precision ~1e-3）。"CPU 模型按序执行看不见这类 bug，只有真机跑得出来"——最快版本 ≠ 正确版本，模拟器≠真机。
- **K130**（L690-694/701/765）[v189]：把 PIPE_ALL 换成"更精确"的 CIPipeM32 反而慢 3.8 µs——eidM32 已被 atomic 循环占用，同 event id 的 Set/Wait 对互相串行。事件 id 是共享资源，复用前先查占用。
- **K131**（L2214-2221）[v188]：50 宽点改走 LU（repeat 数少 1300）反而慢 2.05/1.74 µs——LU 每步回代有 ~0.1 µs 固定成本（Gather+Brcb+标量读），不随 repeat 收缩；顺带更正 v93 的错误归因（"v93 在测别的东西"）。
- **K132**（L2509-2522）[V42]：尾零向量化要门控——50 宽点省 700 次标量 store（4.5 µs=12%），但 15/16 宽尾只有 1 个浮点，整行 Duplicate 反而慢 1.3 µs。门：AV−n≥8 才走向量路。
- **K133**（L2295-2325）[v186]：主元搜索跳过阈值是精度×速度的跷跷板——16x 阈值在 64² 积累误差失败 1.2% 元素；v181 的 pivotMult=1 在 15² 丢精度；最终 4.0f + 按阶选窗 looseEnd（50 宽 7n/8、64 宽 3n/4）。
- **K134**（L2196-2231、2411-2434）[v182]：增广块 [A|I] 行交错布局使 MulAddDst 每 repeat 写 64 浮点跳 64（4KB/列空洞），分离成 A/I 两块后 dstRepStride 16→8 blocks 变纯顺序流，逐位等价；非目标形状靠编译期折叠回旧地址，零风险切换。
- **K135**（tiling.h L46-51 + cpp L246-257）[v106/v118/v127]：① 加第三个 TCubeTiling 撑大 TilingData → 判题机第一个小点直接运行时报错（host→device 唯一通道是 TilingData）；② C 板尺寸不按 GEMM 实际 N=nP+yW 算 → 差 12 块×26KB 压坏后续 AS/BS（precision 0.003）；③ yW 只 8 对齐 → Cube N 向 fractal 16 宽造成行步长歧义静默出错。三条都是 workspace/tiling 尺寸的隐形契约。
- **K136**（L946-967）[REFINE]：跨核握手必须双侧同分支——AIC 卡在 WaitFlag(10)，AIV 提前 return 即真机挂死（全点 Fail 且 time=0）；256² 且 batch=1 时 8 核中 7 个 bid≥B 曾进块死等旗语 11。旗语协议的"谁必须进块"要用 launch 几何论证。

## R5 触发器新增

- 见 `pipe_barrier(PIPE_ALL)` 密集出现 → 先问依赖真实方向（V↔S / MTE2↔V / V→MTE3），可换事件对（v148/v153/v162/v184 共省 4.4% 总时长，L78）。
- 见 `const float X = 1.0f;` 或 gate 里恒真项 → 查死条件链（sA 模式，L411/860）。
- 见"精确等待/更小粒度同步"的新改动 → 查同 event id 是否已被别处占用（v189 回滚，L690）。
- 想加宽分块/面板 → 先算 UB scratch 是否翻倍（CI_NB 16→32 时 200² 从 758 µs 恶化到 5593 µs，L27-30）。
- 想"repeat 数更少所以更快" → 先算每步固定成本（Gather/Brcb/标量读）是否吃掉节省（K131）。
- 想向量化行尾清理 → 门控 AV−n≥8，尾宽 1 个浮点时向量 op 反而慢（K132）。
- 见注释里的归因结论被后续版本推翻 → 信任重测，不信任旧注释（v188 更正 v93）。
- 见 `union {float f; int32_t i;}` 取 ReduceMax 索引 → max+idx 一次归约出两个标量（v116，L515-534）。

## R11 分诊表新增

- 密集 PIPE_ALL + 每步标量读回 → 分诊为"同步粒度"问题，按 v134 模式把标量读并入既有 drain（in-order 管线一个 drain 兑现全部旧写，L503-511）。
- gatePass / allOk / (void) 常量 → 分诊为死代码，进 R2 名单（allOk/sA/slotF/colv/ApplyH）。
- "更快但 WA" 的历史版本注释 → 分诊为乱序 store 案例（K129），同步缺失只能真机暴露。
- 新增编译期常量失败（运行期索引变慢 3-7%）→ 分诊为模板参数折叠问题，小实例化必须保 AV 字面量（L2186-2213）。
- aicore 编译报 cast 错误 → 分诊为类型限制：float↔unsigned cast 被拒（L2299-2302、L414），改 (float)(int32_t) 双跳或整数比较。
