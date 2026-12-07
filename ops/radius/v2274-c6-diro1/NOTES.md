# v2274-c6-diro1 —— `kDir`：k%4==0 时 o1 行直写，绕开 gST 中转

- 血统：**`ops/radius/v2272-csr-prefix-c6/`**（`op_kernel/radius.cpp` 345 007 B，md5 见 `handoff`/台账；本包 = 该包 + 1 处变量 + 5 类门控，见 §2）
- 唯一变量：**新增 `const bool kDir`** 并用它把 CSR 臂的 o1 写回从「Stage 5 写 `gST` → Stage 6 读回/压实/重写 o1」改成「Stage 5 **直写** `gO1`」；**`kW` / `rst` / `nc8` 一个字节都没动**。
- 体积：kernel **346 321 B**，**upload-4 = 374 114 B** < 389 000 B 红线；`CRLF = 0`；0 违禁词（`printf|fprintf|stdio|stderr|getenv`）；`currentWorkspace[0] = 0`（未改 host 的 workspace 行）。
- 门禁：`build/v2202_suite/run_suite.py` ⇒ **RESULT: PASS（34/34）**（`build/v2274_s1.log`）。
- **sid = 未发**（本包从未提交平台）。

---

## §1 为什么要它（成本账）

c6 单查询 **640 cycle** 的分解里，② 每查询 64 B `gST` DMA = 73 cycle，⑥ Stage 6 的「读回 gST + 掩码压实 + 重写 o1 + 1 道 `SyncAll`」≈ 231 cycle，① `pCN` 尾槽 GM 存 = 73 cycle。

根子是 `o1` 是 **int64**：行首字节 = `qi * k * 8`，32 B 落盘要求 `qi * k * 8 % 32 == 0 ⇔ qi * k % 4 == 0`。
`qi` 在 CSR 里是**乱序**的（按格子排），所以只有当 `k % 4 == 0` 时该式对**任意 `qi`** 成立 ⇒ 这时 o1 行首天然对齐，**根本不需要 gST 中转**。
`k % 4 != 0` 的 15/17 档只能继续走旧路 —— 这正是 ① `pCN` 尾槽优化（v2272/v2273 的那个）存在的前提：它把 `rst-1` 槽当"空槽尾"携带 `cnt`，让 Stage 6 能从 gST 里捞回计数。

## §2 改了什么（唯一变量：`kDir`）

1. **定义**（`RadiusGlobalCSR` 内、`cnOff` 之后）：
   ```cpp
   const bool kDir = ((a.k & 3) == 0) && (!hInO1) && (!cnInO1) && (!qxInO1) && (!qyInO1)
                     && (!qjInO1) && (!kScal);
   ```
   三条腿（批内 / `real>0` / 空查询）与 Stage 6 原本就是同一个形状
   `if (kW && kScal) {ROWSCAL} else if (kW) {gST 中转} else {直写 gO1}`，
   ⇒ `kDir` 只需**落进既有的 `else` 直写支**，零插入分支：
   - 5 处 `} else if (kW) {` → `} else if (kW && (!kDir)) {`（三条写回腿 + Stage 6 压实块）；
   - 直写长度 `(uint32_t)(kk8 * 8)` → `(uint32_t)(kk * 8)`（**`!kW` 时 `kk8 == kk` ⇒ 对旧路逐字节等价**）；
   - 2 处批内 `Cast` 门 `if (!kW)` → `if ((!kW) || kDir)`；
   - 4 处「`cnt` 搭空尾槽」`if (kW && (!kScal))` → 加 `&& (!kDir)`；
   - 4 处 `if (!(kW && (!kScal)))`（`pCN` 写 + `u.dd` 块载）→ 加 `&& (!kDir)`。
2. **`kW = ((a.k & 7) != 0)` 与 `rst = ceil8(k)` 原封不动。** 父包 v2272 L4202-4206 记「两个判据必须分开（**P4 验证 22 例 A==B 失败**换来的）」：`kW` 管的是 **8-lane 补位/掩码机器**，`kAln` 才是 32 B 对齐判据。v2273 曾把 `kW` 放宽成 `(kk & 3) != 0` 并已回退，机制原因是 `nc8 = (cnt + 7) & ~7`：`k=12, cnt=12 ⇒ nc8=16 > kk=12`，若同时把 `rst` 压成 `kk`，整池排序的压实会**越行写脏下一条查询**；而相邻行恰好 `cnt == 0` 时没有 `Cast` 覆盖 ⇒ 静默 WA。本包 `rst = ceil8(k) ≥ nc8`（因 `cnt ≤ kk`）⇒ 该危险**结构性关闭**，`kDir` 只缩短 **GM 侧**长度。
3. **`kDir` 是 no-op 的档**：`k % 8 == 0`（k=8/16/24/32）时 `kW == false`，上述 5 类门控全部本来就成立 ⇒ 逐字节等价；`kScal` 为真时同。⇒ 只有 **`k ∈ {12,20,28}`**（臂窗 `k ∈ [9,31]` 内且 `k%4==0 ∧ k%8!=0`）行为改变。

## §3 安全边界核查（这是本包最要紧的一节）

**(a) `hInO1`（直方图复用 `gO1` 内存）在 Stage 5 写 `gO1` 前是否已彻底用完且过了 `SyncAll`？**
- H 组的三块（`hB = 1280 + 320*C` 的直方图 + 前缀 + 回收）住在**某一半**输出区，由 `hInO1` 决定是 `b0` 还是 `b1`；它的最后读者是**Stage 5 内的建表/前缀步**，之后是 `syncAll #5`（v2272 L5566）。
- 也就是说：**`hInO1 == true` 时 Stage 5 的 o1 写就可能踩到 H 组**（先跑完的核写、后跑完的核还在读）⇒ 本包直接把它排除在 `kDir` 之外。
- c6 档：`DD == 2 ∧ !FP16 ∧ !seg ∧ bn == 40` ⇒ `qInO0 = 4` ⇒ `cnInO1 = (DD==2 && qInO0 < 4) = false`，且 `qInO0 == 4` ⇒ `qxInO1/qyInO1/qzInO1/qjInO1` 全 `false`（查询平面全在 `b0`）。⇒ 对 c6，`kDir` 的安全门只由 `hInO1` 决定：c6 上 `hInO1` 由候选循环 (L4299-4319) 定，凡它落 `b1` 就自动回退旧路，**零 WA 风险**。

**(b) `gSX/gSY/gSJ` 等 scratch 与 `gO1` 有重叠吗？**
- 无。三者是 `qb / qb + 2*m*4 / ...` 段（`cnInO1` 为假时挂在 `b0`），`pCN` 与 `gST` 也都在 **`b0`**（`gST.SetGlobalBuffer(b0 + stOff)`，`pCN = (cnInO1 ? b1 : b0) + cnOff`）。
- `kDir` 直写的是 `gO1`（`hInO1 ? phOff + 2*histB : 0` 起的那一半，**另一块**）。⇒ 只有当 `o1` 那一半里还住着 H 组（`hInO1`）或计数/查询平面（`cnInO1 / q*InO1`）时才有交集 —— 这些已被 §2 的六个条件全部排除。**因此不需要再加 `o1InUse` 之类的额外门。**

**(c) 计数去哪了（`out0` 仍然要对）**
- 旧路：`kW && !kScal` 把 `cnt` 塞进 `gST` 行尾槽 `rst-1`，Stage 6 从 gST 读回，`out0` 再用 `GatherMask` 压实。
- 本包：`kDir` 直接写 `pCN[qi] = cnt`（4 处原 `pCN` 门放开），Stage 6 的 `u.dd` 块载（原 `if (!(kW && !kScal))`）也随之放开 ⇒ `u.dd` 从 `gCN` 取回 `cnt`。
- `out0` 填充是**独立一趟**（v2272 L5693 `} else if (kW) { uint64_t nh`），它吃的是 `u.dd` 与自算的 `rowF`，**不读 `gST`** ⇒ `kDir` 下保持 `kW` 支路即可，本包**未动它**。这也是为什么 `else if (kW)` 的 5 处门控里必须漏掉那一处（改了会把 `out0` 的 `rst` 步长压实整块跳过 ⇒ 必 WA）。

**(d) `SyncAll` 数一致性**
- `kDir` 只依赖 shape 标量（`a.k`、候选选择结果 `hInO1/cnInO1/q*InO1/kScal`），**与核号无关**：候选循环 L4325 明写「判据与核号无关 ⇒ 40 核一致回退」。⇒ 40 核同时删掉 `syncAll #6`，不会出现"部分核等、部分核不等"的死锁。

## §4 预期收益（**全部 `[UNVERIFIED]`，模型账**）

| 项 | 旧路（cycle/query） | `kDir` | 依据 |
|---|---|---|---|
| ① `pCN` 尾槽 GM 存 | 73 | 73（改为块载，摊薄） | 原 `pCN` 指数不变 |
| ② `gST` 64 B DMA | 73 | **0** | 不写 gST |
| ⑥ Stage 6：读 gST 73 + 掩码 35 + o1 重写 73 + `SyncAll` 50 | 231 | **0** | 整块跳过 |
| 合计 | 377 | ≈ 73 | **预期 −300 cycle/query** |

- c6 现行 **181.8 µs / 640 cycle/query** ⇒ −300 cycle ≈ **−47 %** ⇒ **≈ 96 µs**。这是**上界式记账**（假设 gST 往返完全消失且没有新开销），不兑现的部分主要来自 `pCN` 块载与 `-1` 预填仍在。
- **预登记判据**：c6 `t ≤ 170 µs` ⇒ 机制兑现；`170 < t ≤ 181` ⇒ 部分兑现；`t > 181` ⇒ 反证（说明 `kDir` 未命中 —— 先查 c6 的 `hInO1` 是否为真，它会静默关掉整个优化）。
- **注意**：臂窗 `k ∈ [9,31]` ⇒ 若判题 c6 的 `k ∉ {12,20,28}`，本包在 c6 上**零收益**（其余 7 格也不受影响：`kDir` 在 `kW == false` 时是逐字节 no-op）。

## §5 本地门禁覆盖（**必读：本包的核心路径没有被执行过**）

1. `34/34 PASS` 只证明"别的形状没退化"。`kDir` 需要的形状是 `kW ∧ kDir` ⇒ `k ∈ {12,20,28}` **且** CSR 臂真进。
2. **CSR 臂在本地基线里从未进入过**（`C6DBG call=40 true=0`，n ∈ {4096,8192} × m ∈ {1024,2048,4320}）。根因是容量式 `a0 + 32 ≤ gO`，而 `gO = m * kk * 8`：`m = 4320, k = 12` 时 `gO = 414 720 B`，仅 H 组 `hB = 1280 + 320*C`（C=1024）就 328 960 B ⇒ 必然 `!picked ⇒ return false`。
3. 把 `m` 提到判题量级后**终于进了**：`m = 20480, n = 8192, k = 12, bn = 40` ⇒ **`C6DBG call=40 true=40`**，但**该用例 CRASH**。**A/B 已做**：父包 `v2272-csr-prefix-c6` 在**同一用例上同样 CRASH**（`build/v2272_ab12.log` vs `build/v2274_ab12.log`）⇒ 这是**臂本身在 stub 下的既有缺陷/极限**，不是 `kDir` 引入的回归，也**不是** `kDir` 的验证。
4. ⇒ **`kDir` 的"零越行脏写"只有静态代数结论，没有执行证据**：
   - 行首字节 `qi * k * 8`，`k % 4 == 0 ⇒ qi * k % 4 == 0 ⇒` 32 B 对齐（任意乱序 `qi`）；
   - 写长度恰 `kk * 8` ⇒ 32 B 倍数，`[kk, rst)` 的补位槽**不出 UB**；
   - 源 `u.row64()[tq * kk8]` ⇒ 字节基址 `tq * rst * 8`，`rst` 为 8 的倍数 ⇒ 64 B 对齐；
   - `rst = ceil8(k) ≥ nc8 = (cnt+7)&~7`（因 `cnt ≤ kk`）⇒ 整池压实永不越行；`kDir` **不改 `rst`**，该不等式原样保留。
5. **仍未做的实验（留给能上真机/能修 stub 的人）**：① 修 `m=20480,k=12` 的 CRASH（拦截式最小用例）后重跑，拿到 `kDir` 的语义证据；② 判题 c6 的 `k` 到底是不是 12/20/28（决定本包在 c6 上是否有收益）。

## §6 复现

```
python -B build\v2274_patch6.py          # 从 v2272 复制 + 打 kDir（幂等断言：cast=2/tail=4/pcn=4/else=5/len=2）
python -B build\v2202_suite\run_suite.py v2274-c6-diro1    # 34/34
python -B build\v2274_c6big.py v2274-c6-diro1             # m=20480 探臂（k=12 进臂但 CRASH，父包同）
```

---

## §7 【2026-12-03 追记，读上面 §1/§4/§5 之前先读这里】容量律判决 + CRASH 定位

> 全文与代数推导见 **`build/c6_newfam/FINDINGS_1203.md`**。本节是**降级/更正**，优先于上文。

1. **`kDir` / ① `pCN` 尾槽都只在「垫存区 `stg` 装得下」时才活**，因为两者的门都是 `kW && (!kScal)`，
   而 `kScal = (kW && !stg)`（L4319）。`stg` 的容量式 `stB = align32(4*rst*m)` 给出
   **`m ≥ (hB + plA + nqA*qStep) / (8*kk − 4*rst)`**：`k=12 ⇒ m ≥ 23 400`、`k=20 ⇒ 11 700`、`k=28 ⇒ 7 800`。
   ⇒ 判题 c6（`m≈20 480`）上：**`k=12` 装不下 ⇒ `kScal=true` ⇒ 本包 `kDir` 完全不生效（值 = 0）**；
   `k=20/28` 装得下 ⇒ 才有机会生效。**`KWSTAT batch=0 fall=0` 的原因不是"没测到"，是这条分支
   `!kScal` 在本仓所有形状里都不可达。**
2. **§5 第 5 条的"`kDir` 只有静态代数结论"现在再加一条硬约束**：`kDir` 目前**连可达性都没有**（上一条）。
3. **CRASH 已定位**（不是 stub 的锅，父包 v2272 同崩）：`rc=0xC0000005`，栈顶 `radius.cpp` **L4834
   `pSX[(uint32_t)dst] = vx;`**，`dst = -2147483648`（`cvttss2si` 溢出饱和）⇒ `u.cMy[cid]` 是超出 int32
   范围的浮点（该格偏移前缀没被写过）。**只在 `kW` 档且 `m ≥ 8192` 时可达**（`k=16` 同 m/n PASS）。
   ⇒ **本包在判题 c6 上是一颗雷**：若真进该配置，真机同样崩。**发炮前必须先修或把 `kW` 加进 reject 门。**
4. **§3(a) 的 `hInO1` 论证仍然成立但结论要改**：`hInO1` 对 c6 恒 `false`
   （`4*qStep + plA + hB = 754 944 ≤ gO = 1 966 080`），**它不是杀手，杀手是 `kScal`** ⇒
   「改 layout 避开 `hInO1`」是伪需求。
5. **§5 第 2 条（`NOTES.md` 里"181.8 µs → ≈96 µs"）作废**：那条账假设 gST 往返存在；`kScal` 档没有 gST
   ⇒ **c6 的 640 cycle/query 是"逐命中标量写"的价**。下一炮应做 `v2275-c6-rowdirect`
   （把 `kDir` 从 `!kScal` 里解放出来、用行装配 + 整行 `DataCopyPad(kk*8)` 替掉逐命中标量写，
   顺带让 `stB` 消失 ⇒ 臂在 `m=4320` 也能进 ⇒ **本地可验证**）。
