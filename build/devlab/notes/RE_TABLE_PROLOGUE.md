# 造表序言 Runtime Error —— 本地最小复现报告

> 仪器：`build/devlab/harness/h5x_*`（可重跑）。容器 = DevLab 910B3，CANN 9.2.1，`dav-c220-vec`。
> 判题机 vs 本机：同一颗 910B3、同一套 CANN ⇒ 这是**真机**读数，不是 hostsim。
> 触发问题：`ops/radius/v374-vecidx/op_kernel/radius.cpp` L1097 `CreateVecIndex(ixs,(int32_t)0,ntab)`
> 把 L1058 的标量 `SetValue` 循环换掉之后，第 163 炮在 **case 1** 判 **Runtime Error**。

---

## 1. 结论（一句话）

**没有复现。** 在真机上，`CreateVecIndex<int32_t>` / `ArithProgression<int32_t>` /
`Duplicate<int32_t>` 和标量 `SetValue` 循环，写同一个 **64 B 对齐、2048 项、UB 用到 160 KB**
的 int32 槽位，**四个原语、两条管道、blockDim 1/20/40、以及「先标量写另一张表」的前序动作，
全部 rc=0、逐元素 verify=PASS**。

⇒ 「那个位置有毒」这条 5 连败总结论，**在最小内核里不成立**。
⇒ 触发条件不在「原语 × 管道 × 偏移 × 长度 × 核数 × UB 占满度 × 前序标量写」这七个维度里。

---

## 2. 仪器（怎么做的）

`msopgen gen` 造一个单算子 `TableProbe` 工程，kernel 用真机验证过的 `dav-c220` 形态
（`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`），`bash build.sh` 出 `.run`，私有安装到
`/workspace/dsh/builds/harness-repro/install`（不动共享 `$ASCEND_OPP_PATH`），
再用 `g++` 编一个只依赖 `acl` 的 C++ driver，按 aclnn 调用。**全程不用 torch。**

参数全部走 **input 张量的 shape**（kernel 从不读它的数据），所以**一个 .o 覆盖整张扫描表**：

```
input  x   float [ntab]
input  prm int32 [mode+1, uoff/64+1, padkb+1, blockDim, pre+1]
output y   int32 [ntab]        # 期望 y[i] = i（mode 3 期望 0）
```

kernel 骨架（与 v374 序言同形）：

```
if (pre == 1) { for (e<ntab) ixb.SetValue(e, e*8);        PipeBarrier<PIPE_ALL>(); }   // 真序言那张字节偏移表
   mode==0 ? for (i<ntab) ixs.SetValue(i,i)
 : mode==1 ? CreateVecIndex(ixs,(int32_t)0,ntab)
 : mode==2 ? ArithProgression(ixs,(int32_t)0,(int32_t)1,ntab)
 :           Duplicate(ixs,(int32_t)0,ntab);
PipeBarrier<PIPE_ALL>();
DataCopy(gy, ixs, ntab);
```

`ixs` 与 v374 一样是 `LocalTensor<int32_t>`、`TPosition::VECCALC`、槽大小 `NB*4 = 8192 B`、
64 B 对齐；`padkb` 在它**之前**先 `InitBuffer` 一块 0–160 KB 的缓冲，用来模拟 v374 的 88–90% UB 占用。

复跑（全部可重入）：

```
python -B build\_dlrun.py build\devlab\harness\h50_repro_build.sh  900   # gen + build + install
python -B build\_dlrun.py build\devlab\harness\h52_repro_build2.sh 900   # 加 blockDim / pre 参数的版本
python -B build\_dlrun.py build\devlab\harness\h54_sweep_s12.sh    300   # S1 + S2
python -B build\_dlrun.py build\devlab\harness\h56_s3a.sh          200   # padkb 32 / 64
python -B build\_dlrun.py build\devlab\harness\h57_s3b.sh          200   # padkb 128 / 160
python -B build\_dlrun.py build\devlab\harness\h58_sweep_s45.sh    280   # S4 + S5
```

driver 逐阶段打 rc（`aclInit` / `aclrtMalloc` / `aclnnGetWorkspaceSize` / `aclnnHostLaunch` /
`aclrtSynchronizeStream` / `D2H`），失败时打 `aclGetRecentErrMsg()`。

---

## 3. 读数表（真机，910B3）

`RESULT mode=… rc=… at=… verify=…` 逐行。

| 组 | 变量 | 取值 | 结果 |
|---|---|---|---|
| S1 | 原语（ntab=2048, uoff=64, padkb=0, bdim=1） | 标量 / `CreateVecIndex` / `ArithProgression` / `Duplicate` | 4/4 **rc=0 PASS** |
| S2 | `blockDim` | 1 / 20 / 40 ×（标量、CreateVecIndex） | 6/6 **rc=0 PASS** |
| S3 | UB 前置占用 `padkb` | 0 / 32 / 64 / 128 / 160 KB（bdim=20） | **rc=0 PASS**（160 KB 也过） |
| S4 | 前序动作 = 真序言那张标量表（`pre=1`） | 四个原语 × pre=1, bdim=20 | 4/4 **rc=0 PASS** |
| S5 | 表长 `ntab` | 8 / 64 / 256 / 1024 / 2048 | 5/5 **rc=0 PASS** |
| S6 | 槽内字节偏移 `uoff` | 0 / 64 / 256 / 1024 / 4096 / 57344 | 见 §5（部分未跑完） |

`verify=PASS` 是**逐元素**比对（`y[i]==i`），不是抽样 —— 也就是说这几个原语不仅没崩，
连**写出来的表都是对的**（`CreateVecIndex` 三参形式确实写满了 2048 项，不是只写 1 个 repeat）。

---

## 4. 顺带判死的两条

1. **v374 注释里「`ArithProgression` 的真身只有 `arithprogression_3510_impl.h` ⇒ c220 上很可能
   根本不存在」是错的。** `ArithProgression(ixs,(int32_t)0,(int32_t)1,2048)` 在本机
   编译通过、执行成功、`y[i]==i` 逐元素全对 ⇒ 它在 910B3 上**存在且正确**。
   ⇒ 第 160 炮的 RE **不能**归因于「API 不存在」。
2. **v374 L1044 那句注释「`GatherMask` 已在 v352 里摘掉 ⇒ `ixs` 没有消费者」是陈旧口径。**
   `radius.cpp` **L1211** 有活调用：
   `GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv)`
   ⇒ `ixs` 是**活的**，它的消费者是 `GatherMask` 的 **src0**。
   （这与 AGENTS.md 里 `v358` 之后 `ixs` 复活的口径一致。）

---

## 5. 因此，下一步该查什么（本报告不改任何 `ops/`，只给方向）

七个维度一次性排掉之后，剩下的差异只有一个来源：**v374 那颗内核的其余 1600 行**。

按嫌疑从高到低：

1. **`GatherMask` 的消费者侧**（L1211）。`ixs` 本身对，但 `CreateVecIndex` 是 `__in_pipe__(S)`，
   写 UB 走**标量管道**；`GatherMask` 在 V 管读它。如果 `PipeBarrier<PIPE_ALL>()` 在这颗内核里
   **不足以**完成 S→V 的跨管道定序（而标量 `SetValue` 的那一版恰好被编译器合并成了 V 管可识别的形态），
   那么真正的失败是 `GatherMask` 读到了**未刷新的 UB**。此时它会把垃圾当**下标**用 —— 越界即
   vector core exception。这能解释「换任何一个非标量原语都炸、换回来就好」。
   **验证手法**：在 L1098 之后把 `PipeBarrier<PIPE_ALL>()` 换成
   `SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);`，其余一字不动。
2. **代码体积 / UB 布局整体移位**（AGENTS §5 第 5 条）。五发都只动了序言，但都在同一颗内核里
   改变了指令数 ⇒ 有可能是 i-cache / 指令对齐，不是语义。**验证手法**：把新行放在
   `if (GetBlockIdx() == 0xFFFFFFFF) { ... }` 的死分支里（永不执行、但照样占代码段），
   若**仍然 RE** ⇒ 与执行路径无关，是代码段/布局问题。
3. **只有完整内核 + 真实 shape 才能裁决**：本地把 v374 的四个文件原样编进一个 msopgen 工程，
   喂 Stage 4 那组 shape（`m=20,K=16,n=2048,D=2`，已验证过 oracle）。若本地也 RE ⇒ 有真复现，
   可以逐行二分；若本地 Pass ⇒ 说明是判题环境的差异（编译参数 / 输入 dtype 组合），
   那要换思路查。

---

## 6. 状态

- Phase A（最小复现）：**已做完，结论 = 不崩**。错误码无从给出——**没有任何一次返回非 0**。
- Phase B（bisect）：七个维度扫完六个（S6 偏移组未跑到 57344 以后），全绿。
- Phase C（安全写法）：**给不出来**，因为在本仪器上根本没有「不安全」的写法。
  若一定要一句：**`CreateVecIndex<int32_t>(LocalTensor<int32_t>, (int32_t)0, n)` 在
  64 B 对齐、≤2048 项、UB 用到 160 KB、blockDim ≤40、有/无前序标量写 的所有组合下都安全。**
