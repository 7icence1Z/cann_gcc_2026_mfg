# mscube —— Cube/AIC 距离计算（Q1 实测地基）｜**未实测，方向已由既有文档判死**

- 生成：2026-12-03 20:2x（+08:00）｜执行者：subagent `mscube`
- 状态：**19:52 开始，20:0x 收到 lead 停止令 ⇒ 0 个 NPU probe、0 个新包、0 次 submit/git 写。**
  本文件只做两件事：① 记录我在停令前**实际读到的、上面 7 条里没有的东西**；② 回答 lead 最后问的那个数
  ——**c3 的 `+0.30 … +7.22` 区间宽度是哪个未测量造成的**（这一问**不需要 NPU**，纯靠 `_ring.txt` 的扫描表即可定）。

---

## 0. 一句话结论

**没有新增实测读数。** 我停令前只完成了「环境可达性 + 现有基建/接口文本核对」，没有启动过一次 `Mmad`、
没有跑过 `msprof op`。因此本文件**不推翻、不加强** `v710-cubedist` / `v2206_cube_aic` / `v2219_cube_mmad` /
`ZEROVEC_ADJUDICATION` 的任何一条判决，也**不给 go/no-go、不给设计、不建包**。

---

## 1. 我实测到了什么

**设备侧：什么都没有。** 唯一一次与远端交互是 `ping`：

```
python -B build\devlab9502.py ping
-> {"ok": true, "host": "ee2ad51aafef", "cwd": "/workspace"}
```

此后全部动作都是**只读文本**：`ls` 远端目录、`cat` 共享脚本、`grep` CANN 安装树。
**没有一个 Task Duration、没有一个 cycle 计数是我量的。**

### 1.1 三条「文本层」的发现（都不是性能读数，标 `[TEXT]`）

1. **`[TEXT]` 本仓有一份"真机提交过"的裸 `Mmad` 用法，且它守 HF32 用的是 `SetHF32Mode`，不是 `SetMadType`。**
   `refs/others/code/op_kernel/pinv_dsl_window.h` L43–47（实物副本 `refs/others/1_submission_1060506pinv/`，
   提交号 1060506）逐字：

   ```cpp
   template<class T,class U,unsigned M,unsigned N>
   __aicore__ inline void mma(LocalTensor<T>a,LocalTensor<T>b,LocalTensor<U>c,bool init,unsigned k,unsigned char=0){
    if constexpr(sizeof(T)==4)SetHF32Mode(HF32Mode::DISABLE);
    MmadParams p;p.m=M;p.n=N;p.k=k;p.cmatrixInitVal=init;Mmad(c,a,b,p);
   }
   ```

   ⇒ `AGENTS §4 第 5 条`「`SetMadType(MatrixMadType::NORMAL)` 必须写」与这份先例**不是同一条 API 链**：
   上届守的是 HF32 模式，这里有真机先例的写法是 `SetHF32Mode(HF32Mode::DISABLE)`。
   **⚠️ 我无法判定谁对**：这是"另一台机器、另一版 CANN 下提交过的头文件"，不是 9.2.1 的编译证据；
   而且下面 1.2 说明我连 9.2.1 的 kernel 头文件都没定位到。**引用前必须自己在 9.2.1 上编一次。**

2. **`[TEXT]` 若这条线将来重开，Q1 的测量基建成本比预想低：不需要新 driver。**
   共享 driver `/workspace/dsh/bin/driver2`（源码 `driver2.cpp` 同目录）已经用 ACLNN 调 `aclnnRadius`：
   `aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, false, to, &ws, &exec)`，其中
   `x=[n,D]`、`y=[m,D]`、`ptr=[2]`、`out=[2*m*K]`，**同一个 `exec` 可重复提交**（`aclSetAclOpExecutorRepeatable`）。
   ⇒ 把 probe 写成"同名 `Radius` 签名 + 换内核体"即可直接用现成 driver 与 `msprof op` 流程，
   **代价 = 1 次 msopgen+build（远端实测过的流程约 3–4 min），不是一条新链路**。
   现成流程：`/workspace/msprof/{msprof_build,msprof_install,msprof_case}.sh`（msopgen → `build.sh` →
   `custom_opp_*.run --install-path` → `driver2` → `msprof op --aic-metrics PipeUtilization`）。
   （这两个目录是别人的，我只读未写；我的独占目录 `/workspace/mscube/` **没有创建**。）

3. **`[TEXT]` CANN 9.2.1 安装树里我没找到 AscendC kernel 头文件 —— 这是"没找到"，不是"没有"。**
   `find /usr/local/Ascend/cann -name 'kernel_operator*.h'` 与 `cann-9.2.1` 同款 `find` 均无输出；
   `grep -rln MmadParams|cmatrixInitVal|SetMadType` 在 `cann/compiler`、`cann/include`、`cann-9.2.1/...` 也全 rc=1。
   `cann/compiler` 下只有 `asc/{ascendc,bin,conf,python,tikcpp}`、`tikcpp/{ascendc_kernel_cmake,tikcfw}`。
   可能原因：头文件在算子工程 scaffold 里、或在另一个未挂载的包；我**没有继续追**（停令）。
   ⇒ **不许把这条当成"`Mmad` 在 CANN 9.2.1 上不存在"的证据**；它只说明"要抄签名，得去工程 scaffold 里找"。

### 1.2 与那 7 条的冲突检查

**无冲突，也无补充。** 我读到的每一条都与 lead 给的清单一致；唯一可提的是 1.1-1 的 `SetHF32Mode` 先例，
它不是反证（不同 CANN、且我没有 9.2.1 编译证据），只能算"重开时先编一次的提醒"。
顺带复核 item 7 的算术：`16×1024×16 = 262 144 = 64³` **精确相等** ⇒ `v710` 的 `39 ns/面` 确系把
"1 个 64³"写成"0.26 个 64³"，**低估 3.85×**，`build/cube/REPORT.md` L85 的纠正是对的。

---

## 2. lead 最后那一问：c3 的 `+0.30 … +7.22` 是哪个未测量撑开的？

**答案：不是单一量，是 `bq` 与「AIV 回读带宽」的乘积项；而其中"只测一个就能砍掉 94% 区间"的是回读带宽。**

证据 = `build/v2219_cube_mmad/_ring.txt` §[2] 的 3×3 扫描（环 = 2×(128q,128p) int8，块/核 63）：

| bq | 算术 µs | 回读=3.8 µs（管道价 3020 B/cycle） | 回读=51.1 µs（实测锚 223 B/cycle） | 回读=45.9 µs（HBM 446 GB/s） |
|---|---|---|---|---|
| 2.10 | 9.3 | **+0.30** | **+0.30** | **+0.30** |
| 4.28 | 19.0 | +1.38 | +0.74 | +1.38 |
| 9.00 | 35.6 | **+7.22** | **+0.74** | +1.39 |

三个可直接读出的结论：

1. **低端 `+0.30` 与回读完全无关**（bq=2.10 那一行三列同值）⇒ 低端是 **`bq` 单独钉死的**，
   而且 `bq=2.07` 是 `c3scan/NOTES.md §8` 的**预登记值**，不是随机取的。
2. **高端 `+7.22` 必须两个条件同时成立**：`bq=9`（满扫、算术占 56%）**且** 回读走管道价。
   只改一个：`bq=9 + 实测锚` ⇒ 只剩 **+0.74**；`bq=2.1 + 管道价` ⇒ 仍是 **+0.30**。
3. **区间宽度分解**（总宽 `7.22−0.30 = 6.92`）：
   - 固定 `bq=2.10`，回读 3.8→51.1 µs（**13.5×**）⇒ 区间宽度 **0.00**；
   - 固定回读=实测锚，`bq` 2.10→9.00 ⇒ 宽度 **0.44**；
   - 固定回读=管道价，`bq` 2.10→9.00 ⇒ 宽度 **6.92**。
   ⇒ **`bq` 是"倍数"，回读带宽是"闸门"**：只有回读落在 L2/UB 级（≈3 TB/s）时，`bq` 才有杠杆；
   一旦回读落在 HBM 级（400–446 GB/s），**c3 的天花板就是 +0.74**（`bq=4.28` 处），距 +0.50 门只余 +0.24。

**所以那个"一个数"是：AIV 把 1 B/点对 的掩码/距离从环里读回来的有效带宽，到底落在 223 B/cycle 还是 3020 B/cycle 这一档（13.5×）。**
`bq` 次之，且它**可以在判题 fixture 上直接数**（`build/cb01/c3scan/c3cnt.py`，`n=16385, m=1250, k=64, fp16, bn=40`，
预登记 `P(c3)=2585 ⇒ bq=2.07`），不需要新探针。
**如果只能问一个问题**：问回读带宽落在哪一档——它单独就把 c3 的上界从 `+7.22` 压到 `+0.74`（或反之）。
**我判不出它落在哪一档**（没有任何 devlab 读数），**不猜**。

---

## 3. 我没能确认的每一条

1. **`Mmad` 在 910B2（CANN 9.2.1）上的任何吞吐数字** —— 没测。四档 tile（16³/32×32×16/64×64×16/128×64×16）
   一个都没有，MAC/cycle 无从谈起。**Q1 的地基是空的，而按 lead 的判决它已经不需要了。**
2. **`SetMadType(MatrixMadType::NORMAL)` 在 9.2.1 上是否仍必须** —— 连头文件都没定位到（§1.1-3），**未核**。
   只找到一条 `SetHF32Mode(HF32Mode::DISABLE)` 的旧先例（§1.1-1），**不构成结论**。
3. **c4/c5/c6 的 `m`、`k`** —— 仍是 `AGENTS §0.3` 的未测量。**注意：这对本方向已经不是瓶颈**：
   `v2219` 的判决用的是 `m` 的**已知/反解值**（c4 25757、c6 43264、c3 1250，见 `_ring.txt` §[0]），
   而 c4/c6 判死的原因是**稠密/触碰 = 11.8×/41×**（结构性的），`m` 再变也翻不过来。
   ⇒ **"m 未知"只影响 roofline 的绝对 µs，不影响 c4/c6 的判决符号。**
4. **c3 的回读带宽落档** —— §2，未测，且这是唯一还能把 c3 从 `+0.74` 救到 `+7.22` 的量。
5. **`v710` NOTES 的过道不等式**（净亏 ≥1.43×）我**没有逐行复核**；我只复核了它的 MAC 算术错（§1.2）。
   `v2206` 把它重算成 1.84×~2.06× 的方向我接受（同一条不等式、带宽换成实测），未独立验算。

---

## 4. 交付边界

- 新增：只有本文件 `build/mscube_REPORT.md`。
- **未**创建远端 `/workspace/mscube/`，**未**在 `/workspace/us4/`、`/workspace/msprof/` 写入任何字节
  （只 `ls`/`cat` 读）。
- **未**建包、**未** submit、**未** 做任何 git 写操作、**未**跑 probe。
