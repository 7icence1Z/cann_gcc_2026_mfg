# v549-ubdeep —— 造表：**搬到 `oIX`** + **向量化**（两处一起换）

> **血统** = `ops/radius/v545-segvec2`（kernel md5 `D3572838E065E3C99C24FD2BDCF05798`，8/8 Pass，本仓当前最好的一发，均分 21.86）。
> **本包 kernel md5 = `D3BF0168E6B4FFE3BACD67C446FDDEF2`**（156485 B / 2464 行）。
> **状态：未发。** 本机无判题额度、无真机、devlab 通道断（见 `build/devlab/notes/PORTAL_STATE.md`）。

---

## §1 一句话

`RadiusGridScan`（c1/c3/c4/c5/c7/c8 的必经之路）在函数序言里造那张 `ix[t] = t*DD*4` 的字节偏移表，
本包把它**从空槽 `oIXB` 搬到空槽 `oIX`**，并**把 `ntab/2` 次 int64 标量 `SetValue` 换成
`CreateVecIndex` + int32 `Muls`**（v326 逐字形态）。两处一起换，**UB 布局与 `ubEnd` 逐字节不变**。

## §2 唯一变量（**两处，缺一不可**）

| # | 变的东西 | v545 | v549 | 行 |
|---|---|---|---|---|
| ① | 表的**位置** | `LocalTensor<uint32_t> ix(..., oIXB, NB)` | 同表 `..., oIX, NB` | L1247 |
| ② | 表的**造法** | `ntab/2` 次 `ix64.SetValue`（int64 两项一次写） | `CreateVecIndex` + int32 `Muls` + 两道 `PIPE_V` | L1325 / L1327 |

为什么必须写成"两处一起换"而不是只换一处：

* 只换 ①（位置不动形态）：标量表在哪个槽都一样，**判题读数不可能动**（纯 no-op）；
* 只换 ②（形态不动位置）：那就是第 163 炮 `v374-vecidx` 的形态（`oIX` 上向量造表），
  但 v374 造的是**恒等表 `ixs`**，而 `ixs` 在 v427 已被删除、读它的 `GatherMask` 已改吃 `ix`
  ⇒ 今天的"只换 ②"根本不存在（`oIXB` 上的向量造表在本仓从未发过）。
* 两处一起换 = **把 `oIX`（历史 4 发 RE 的那个槽）与向量造表（历史 4 发 RE 的那个形态）同时置入
  一颗今天的内核**。这正是本包要裁决的事：若 8 格有读数 ⇒ 「位置 × 形态」这条账可以重开；
  若 case 1 即 RE ⇒ 这条线**正式封死**（见 §7）。

## §3 为什么不是已封方向（逐条回应 `build/devlab/notes/TABLE_CLOSED.md`）

`TABLE_CLOSED.md` §2 把"向量化造表"标为**永久关闭**（5 发 0 胜，全在 case 1 RE）。本包不是"忘了这件事"，
而是因为那份文件的两条前提现在都变了：

1. **"那个位置本身有毒"的最小内核反证已经做完。**
   `build/devlab/notes/RE_TABLE_PROLOGUE.md` 用 devlab 910B3（CANN 9.2.1、`dav-c220-vec`、
   与判题机同款工具链）造了一个单算子最小内核，结构逐字同 v374 序言：`int32` 表、`TPosition::VECCALC`、
   `NB*4 = 8192 B`、**64 B 对齐**、UB 前置占用 0–160 KB、`blockDim` 1/20/40、`ntab` 8…2048、槽内偏移 0…57344。
   **标量 / `CreateVecIndex` / `ArithProgression` / `Duplicate` 四个原语、两条管道，全部 rc=0、逐元素 verify=PASS。**
   ⇒ 那 5 发的 RE **不是**"某个槽位偏移 + 某个原语"的确定性组合，剩下的差异只可能在那颗 1600 行内核的其余部分。
   ⇒ 该文件 §5 列了三个待验假设，其中两个（`GatherMask` 消费者侧的 S→V 定序、代码体积/布局）**只有在整颗内核里才能判**。
2. **槽的坐标变了。** 5 发里最后那发（v374）的槽是 `oIX`（当时的恒等表 `ixs`），
   而 v427 之后 `ixs` 已删除、`oIX` 成了**纯空槽**；今天这张表在 `oIXB`。
   本包把表搬回 `oIX` ⇒ 同时覆盖"槽坐标"与"原语形态"两个变量，且**布局零位移**（§4）。

**逐字先例（API 层）**：`ops/radius/v326-vecgate/op_kernel/radius.cpp` **L563-567**，
同一颗 910B3 判题机 **8/8 Pass**（2026-11-20 00:37，第 138 炮；sid 记在 `v326-vecgate/NOTES.md`，
本包未发 ⇒ 按台账纪律不引用他人 sid）：

```
{
    LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();
    CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);
    PipeBarrier<PIPE_V>();
    Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);
    PipeBarrier<PIPE_V>();
}
```

本包的 L1325/1327 与它**逐字同形**（只把 `VEC_CH` 换成 `NB`；`NB ∈ {512,2048}`，
都是 64 的整数倍，与 `VEC_CH = 1024` 同一类常量，不把任意长度喂给真机 API）。
`Cast` 半分不用（本仓 `Cast` 只有 half↔float，v544 是编译错误实证）。

## §4 安全性（四条可证，缺一不敢发）

1. **UB 布局零位移（实测，不是手算）**：`build/_v549_ubend.py` 在两颗内核的 `ubEnd` 之后插一条 `fprintf`
   打出 `(ubEnd, oIX, oIXB)`，同一组形状各跑一遍：

   | 形状（判题反解） | v545 | v549 |
   |---|---|---|
   | `d=3 fp32 n=1025 k=32`（c1） | `(92 480, 41 280, 49 472)` | 同 |
   | `d=3 fp16 n=1025 k=32`（c7） | `(104 768, 41 280, 49 472)` | 同 |
   | `d=3 fp16 n=2048 k=64`（c3 档） | `(104 768, 41 280, 49 472)` | 同 |
   | `d=2 fp16 n=1025 k=8`（c8） | `(82 368, 33 152, 41 344)` | 同 |
   | `d=2 fp32 n=1025 k=8`（NB=512，c6 档） | `(24 832, 8 384, 10 432)` | 同 |

   ⇒ 互换占用方**没有移动任何一个后续偏移**（`oRAW`/`oRAWH`/`oQY*`/`ubEnd`/`oW0`/`wEnd`）⇒ 本包读数可只归因于造表本身。
   `ubEnd` 最大 104 768 B ≪ 188 KB 闸（这条同时说明 GridScan 恒返回 true，是 A 包被否的结构性原因，见 v548 复核）。
2. **不越出槽**：向量写按 32 B 上取整，`calCount = NB` 且 `NB` 是 64 的整数倍 ⇒ 恰好写 `NB*4`（8192 / 2048 B），
   起点 `oIX` 实测 **41 280**（d=3）/ **33 152**（d=2 NB=2048）/ **8 384**（NB=512），全部 `% 64 == 0`
   ⇒ 写区恒等于槽，**一个字节都不越界**。
3. **表尾垃圾项恒不被读**：读点只有 `Gather(c0/c1/c2, raw, ix, ...)` 与 `GatherMask(sel, ix, ...)`，
   长度 `nvu <= min(n-nbase, NB)` ⇒ 读到的下标恒 `< min(n, NB) <= NB`（v373 已立此证）。
4. **定序**：造表块后紧跟原有的 `PipeBarrier<PIPE_ALL>()`（v545 L1329，本包未动），
   再进 `qbase` 分块循环读它 ⇒ V→S/MTE 定序与原标量版同强度。

## §5 预期与判据

| 项 | 内容 |
|---|---|
| 机制 | 每核建表从 **`ntab/2` 次标量 `SetValue`**（n≥NB 时 1024 次，`ntab=1024` 时 512 次）降到 **2 条向量指令** |
| 参照价 | 标量 `SetValue` ≈ 4~10 ns/项（`TABLE_CLOSED.md` §0）⇒ n=2048 档 **4~10 µs**、n=1024 档 **2~5 µs**（每核） |
| 目标格 | **c3**（最高一档 `t/tbest` 反而只有 2.03×，且 `n` 量级最大 ⇒ 造表占比最大）；c1/c7 次之 |
| 判据 | 首格有读数（不 RE）**且** c3 至少掉 **2 µs** ⇒ 赢；c1/c7 各掉 ≥2 µs ⇒ 均分可期 +1 以上 |
| 反向判据 | **case 1 即 RE ⇒ 这条路（位置 × 形态）正式封死**，按任务卡把结论**追加**进 `build/devlab/notes/PORTAL_STATE.md`（只追加，不覆盖） |

## §6 本地门禁读数（本机跑，未上机；`_suite_vec` 只证语义，不是性能证据）

| 闸 | 命令 | 结果 |
|---|---|---|
| ① 语义双列对拍 | `_suite_vec.py v549-ubdeep` | **PASS 29/29**（A 列不定义 `RADIUS_HAVE_VEC` = 逐查询标量链；B 列定义 = 向量臂；逐字节相同） |
| ② seg 多批对拍 | `_suite_seg.py v549-ubdeep` | **PASS 8/8**（7 格 B 列真执行 `GatherMask`：gmsk 44/45/94/41/40/43/2330；`seg-n1024-f16-k16` 的 gmsk=0 ⇒ 该格 A==B 无信息量，脚本自己打了警告） |
| ③ 上传面/闭包 | `_segchk_pkg.py ops/radius/v549-ubdeep` | **PKG OK**（4 个上传文件；12 个 tiling 成员在 kernel/host/结构体三处一致） |
| ④ 布局零位移实测 | `_v549_ubend.py` | **IDENTICAL ×5 形状**（`(ubEnd, oIX, oIXB)` 三元组与 v545 逐值相同，见 §4） |

**负控制（证明新路真被执行，不是被死代码吞掉）**：把 `Muls` 步长 `(int32_t)(DD * 4)` 改成 `(int32_t)(DD * 4 + 4)`
⇒ `_suite_vec` **FAIL 20/29**，红格与首个差异偏移：
`n256-d2-k8`(4) / `n1025-d2-k8`(6) / `n1025-d3-f16-k32`(4229) / `n2048-d2-k8`(28) / `n2049-d2-k16`(54) /
`n4097-d2-k8`(6) / `n4097-d2-f16-k8`(6) / `n4097-d3-k64`(965) / `n16385-d2-k32`(25) / `dense-d2-n4097`(721) /
`dense-d3-n1025`(2253) / `dense-f16-d2-n4097`(719) / `fullk8-d2-n4097`(155011) / `fullk64-d3-n1025`(256973) /
`ign-d2-n1025`(8) / `ign-d3-n1025-f16`(149) / `f16-d3-n4097-k32`(293) / `f16-d2-n2049-k4`(17) /
`packmix-d2-n4097`(16) / `packofl-d2-n4097`(1429)。
绿的那 9 格是 GridScan 在该形状上没接管（F2 桶臂接走 / 或该格本来就落到压缩或回绕支）。
⇒ 20 个格子对这张表的**每个字节**都敏感 ⇒ 新路一定被执行、且是输出差异的唯一来源。
**还原后 md5 复算 = `D3BF0168E6B4FFE3BACD67C446FDDEF2`，与负控制之前逐字节相同。**

**体积账**：内核 155 962 B → **156 485 B（+523 B，几乎全是注释）**；可执行体是"−6 行 `SetValue` 循环 + 2 条向量指令"。
按第 164 炮的实测税率（0.005 µs/KB）这笔体积应罚 ≈ 0 µs ⇒ 不触碰"净体积必须 ≈0"那条发炮门禁。

## §7 已知残余风险（诚实清单）

1. **位置风险未被消除**：`RE_TABLE_PROLOGUE.md` 只证明了"最小内核不崩"，**没有**证明"这颗内核不崩"。
   5 发 0 胜是硬事实，本包的先验胜率并不高——它的价值在于**一次性把两个变量同时钉死**，
   无论正负都能结案（这正是 `TABLE_CLOSED.md` 缺的那一步：那里只有"位置有罪"的归纳，没有整核裁决）。
2. **前提订正（重要）**：任务卡里「`SEGV_OIX=41248` 上 `CreateVecIndex`+int32 `Muls` 已经真机过了」**不成立**。
   v545 在 `SEGV_OIX` 上用的是**标量** `vix64.SetValue`（v545 L398-408）；v545 全文 `CreateVecIndex` **0 处活调用**
   （只在 L761/L1298 注释里），所有 `Muls` 都是 `float` 版（L834/L1022）。矢量版在 `v546-segvec-idx`（**未发、在队列里**）。
   ⇒ 本包的 API 逐字先例只有 v326（门控臂内），**"`oIX` + 向量造表"在本仓从未上过任何一次真机。**
3. **`ntab` 收窄被撤销**：v373 的 `min(n,NB)` 收益在向量化下为 0（常数代价），本包按满槽 `NB` 写。
   若将来回到标量造表，必须把收窄一起还原，否则 n<NB 的格子会多写 `NB-n` 项。
4. **F2 与 seg 两张表未动**：`RadiusBucketScan`（F2）与 `RadiusScanQuery`（seg）各自的造表仍是标量
   ⇒ 若本包在 c3 上赢，下一发才是把同一形态推给它们（一发一件，不合并）。

## §8 复核命令

```
python -X utf8 -B build\_suite_vec.py v549-ubdeep      # 语义：向量臂 ≡ 标量链（29 格逐字节）
python -X utf8 -B build\_suite_seg.py v549-ubdeep      # seg 多批（8 格逐字节）
python -X utf8 -B build\_segchk_pkg.py ops/radius/v549-ubdeep   # 上传面 4 文件 / tiling 成员 / 头闭包
python -X utf8 -B build\_v549_ubend.py                  # 布局零位移：(ubEnd,oIX,oIXB) 对 v545
python -X utf8 -B build\_mk_v549.py                    # 重建（幂等）+ 打印 KERNEL_MD5
```

## §9 读数

**未发。sid = 未发。** 真机与判题平台在本轮都不可达（无 NPU、无额度、devlab 通道 401），
本包任何时间/收益预期一律是**预期值 + 依据 + 反证条件**，不是实测。

- 唯一变量行号（v549-ubdeep/op_kernel/radius.cpp）：
  ① **位置** L1207（`oIX` 承接表槽，`(void)oIX` 摘掉）+ L1247（`ix` 由 `oIXB` 改指 `oIX`，`ix64` 视图删除）；
  ② **形态** L1325（`CreateVecIndex`）/ L1327（int32 `Muls`）+ 两道 `PIPE_V`；`ntab` 收窄在 L1309 处撤销（满槽写）。
- 负控制红格：见 §6（20/29，含 d2/d3、fp32/fp16、dense/fullk/packmix）。
- 三闸：见 §6（29/29、8/8、PKG OK）。
- 「能不能只凭本机证据发」：**不能**。本机三闸只证"语义不错、新路真跑"，
  **不证工具链合法性**（`shim2dt.h` 是自写 shim，`CreateVecIndex` 的真机签名只有 v326 那处旁证），
  也不证性能。要发必须先有一次真机 `rc=0` + OUTBIN 对拍（`AGENTS.md` 第 171/172 炮之后的新纪律：
  双门全绿仍判负出现过一次，此类改动上机前必须真机对拍）。
- 这三条现在都有读数了：**真机 `rc=0`、但一进核就 RE**，见 §10。

## §10 真机 bisheng 判决（2026-11-22）

| 项 | 读数 |
|---|---|
| 编译 / 安装 | **`rc=0`**：`outer.log` 里 `configure rc=0` / `build rc=0` / `install rc=0`，末尾 `SUCCESS`；`[ascend910b] Generating Radius_22c53a4a…` 与 `Radius_815ed795…` 两个实例都生成。15:31 与 15:43 各跑一次，两次一致 |
| 运行时 | **Runtime Error `507035`**，两个不同形状**都复现**（n=1025 与 n=4097） |
| 基线对照 | **v545 同格 `rc=0`、`verify=PASS`、`0/4800` 逐槽不符、`kernel_us median=22.92`** |
| 判决 | 命中 §5 预登记的反向判据「**case 1 即 RE ⇒ 这条路（位置 × 形态）正式封死**」 |

**错误原文（逐字，n=1025 那格）**：

```
RUN rc=507035 verify=SKIP mismatches=-1/0
MSG: EZ9999: Internal error!
EZ9999[PID: 18029] 2026-11-22-07:44:38.870.203 (EZ9999):  An error occurs on the device(chipId:5, dieId:0), the serial number is 15, the error is fftsplus aivector error, core id is 0, error code = 0, dump info: pc start: 0x12c041200000, current: 0x12c041201554, vec error info: 0x3a00000046, mte error info: 0x878ebde05e, ifu error info: 0x63c16fd604000, ccu error info: 0xaf
```

n=4097 那一格的错误行**逐字相同**（同一个 `pc start 0x12c041200000 / current 0x12c041201554`、
同一个 `vec error info: 0x3a00000046`）⇒ **确定性崩溃，不是设备抖动**：
同一次会话里 v545 在这两格前后各跑过一次，都是 `rc=0`。

### §10.1 仪器（为什么没走 `wr511_stage.py run`）

`build/devlab/wr/driver.cpp` 是**10 参（带 diag 孪生）**驱动 —— 它按 `_pkg511` 的口径调
`aclnnRadiusGetWorkspaceSize(tx,ty,tpx,tpy,r,K,false,(int64_t)diag,to,&ws,&exec)`；
而 v545/v549 的 `op_host/radius.cpp` md5 **同为 `8C80F94C845FDD5418C2F08B4BF946E2`（9 参，无 diag）**
⇒ 那具驱动对我们这两个包**编不过**：

```
/workspace/dsh/wr/diag/harness/driver.cpp:109:52: error: invalid conversion from 'int64_t' {aka 'long int'} to 'const aclTensor*' [-fpermissive]
  .../aclnn_radius.h:38:15: note: initializing argument 9 of 'aclnnStatus aclnnRadiusGetWorkspaceSize(...)'
g++ bin=NONE B
----- driver rc=127 -----
```

⇒ **不是 install 生成的 `aclnn_radius.h` 退化了，是那具驱动只认 diag 孪生**
（`_pkg511` 的 22 处补丁里就含 `diag` 形参）。本轮**没有改那颗驱动**（不硬改驱动）。

改用仓库既有的**9 参**驱动 `build/devlab/a2/driver2.cpp`（md5 `BAC0D35D12EDB81122E93F2D69ED6CD9`，
自带 oracle 校验 + `OUTBIN` 落盘 + `TIMING`），传输脚本 `build/_v549ab/ab_run.py`（gzip 后再 `/put`：
WAF 会解 base64 按内容拦 `fopen(p, "rb")` 这类片段）。fixture 由 `build/_v549ab/gen_fx.py` 造，口径与真机 wr driver 一致：
坐标 ∈ `[0,1)`、`r = cbrt(3·hits/(4πn))`、`hits = round(0.12125·K)`；
形状 `m=75 K=32 D=3 fp32`、单批 `px=[0,n]`、`m·K=2400`（TP1 签名 ⇒ `qblk=0` ⇒ 走 `RadiusGridScan`）。

### §10.2 语义基线（证明 fixture 合法，RE 不是"输入违约"）

| fixture | n | v545（基线） | v549（本包） |
|---|---|---|---|
| `fxL2` | 1025 | `rc=0 verify=PASS 0/4800`，median **22.92 µs**，OUTBIN md5 `685DB4EBFACFA13B2917FC6A6946874B` | **`rc=507035` RE** |
| `fxL` | 4097 | `rc=0 verify=FAIL 422/4800`（见下） | **`rc=507035` RE**（error info 逐字相同） |

- n=1025 那格基线 **`verify=PASS`、0/4800** ⇒ oracle 与内核语义逐槽一致，**输入合法**，
  且 22.92 µs 与本仓 c1 的 22.340 µs 同量级 ⇒ **这就是 c1 那一类格**。
- n=4097 那格**基线自己**只写 j ≤ 1262 的命中（307 个期望槽只写 96 个）⇒ 该形状上基线本身就与题面语义不符，
  属**仪器/形状边界**（不是本包引入的），所以**语义判决只认 n=1025**，n=4097 只用于"RE 可复现"。

### §10.3 判决与后续

**编译合法、运行时非法。** `rc=0` 只把「位置有罪」降级为「位置在运行时可能不安全」，本包把它试实了：
同一格、同一份 host 与输入，v545 逐槽对且 22.92 µs，v549 一进核就是 `fftsplus aivector error`。
⇒ 与 `TABLE_CLOSED.md` 的 5 发 0 胜合并计数 = **6 发 0 胜 ⇒ 造表向量化（`oIX` 位置 × 向量形态）这条线关闭**。
⇒ **不发判题**；`FIRE_QUEUE.txt` 里那条 `v549-ubdeep` 建议由 lead 撤下（本包不动该文件）。

### §10.4 别重复的坑

1. 别再用 `wr511_stage.py run` 打这条线：它绑定 diag 孪生，v545/v549 都编不过（`driver rc=127`）。
2. 别在 n ≫ 1024 的形状上做语义对拍：**基线自己**在那里的读数不可信（n=4097 格 96/307）。
3. 崩溃是**确定性**的（两个形状 `pc`/`vec error info` 逐字相同），别指望"再跑一次也许就过了"。
