# v2282-c5-andmask —— `ignore_same_index` 的罚链从「距离域」搬进「掩码域」

- **血统**：`v2265-c5-postS-ign`（c5 = `postS + ignore_same_index` 的那个包）+ `v2266`/`v2276` 的 `segA=false` 回退。
- **sid**：**未发**（本包一次都没提交过平台；任何"已测/实测"字样都不属于它）。
- 交付 4 文件、`CRLF=0`、`workspace[0]=0`、无 `PRINTF`/`getenv`。

---

## 0. 一句话

c5 的 `195.234 µs` 里有 **≈32 %（34~39 µs）** 花在**为了清掉 1 个 bit 而做 5 条全宽向量 op** 上；
本包把那 5 条 op 换成 **1 次 `CompareScalar(NE)` + 1 次 `And<uint16_t>`**（`w` → `w + w/16` lane），
**其余一行不动**（`mskB` 仅 D=3 抬到 1024 作为第二个掩码面；D=2 布局逐字节不变）。

---

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，三个改动点，**都在同一个机制里**（抬 `mskB` 是它的内存前提，拆开就编译不过/越界）：

| # | 位置 | 改动 |
|---|---|---|
| ① | L2309 附近（`RadiusGlobalCSR` 内 `segA` 定义） | `segA = a.seg && bx>1 && by>0 && DD==2 && !FP16 && kk<64 && !gate322` → **`segA = false;  (void)gate322;`**。与 `v2266-c2-revert` / `v2276-us4-d3gm-c2rev`（L2309 `const bool segA = false;`）**同一决定**；本包多一句 `(void)gate322;` 只为消 `-Wunused-variable`（那行之后没有任何地方再用它）。这不是新机制：`v2136` 的 segA 在 `bx=2∧by=2∧k=32` 上返回 golden DIFF（3 例），而 34 例套件的 c2 用的是 `k=8` ⇒ 永久覆盖缺口。 |
| ② | L5202 起的 `else` 分支（`postS` 时 `ignore_same_index` 的 5-op 罚链） | 用 `if (DD == 3)` 分叉：D=3 走 `CompareScalar(u.msk2, tB, 0.0f, CMPMODE::NE, w)` 并置 `neMsk = true`；D=2 保留原 5 条 op（`Mul`/`Mins`/`Adds`/`Muls`/`Add`）**逐字不动**。 |
| ③ | 紧跟 `CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, w)` 之后 | `if (neMsk) { And(msk, msk, msk2, m16); }`，`m16 = (((w+15)>>4)+15) & ~15`（`w` bit ⇔ `w/16` 个 `uint16`，向上取到 16 的倍数 = 32 B）。 |
| ④ | `RadiusCsrUB` 的 `mskB` + `msk2` 面 | `mskB = (DD==2) ? 512 : 1024`；新增 `msk2 { (DD==2) ? oMK : (oMK+512), 512 }`。**D=2 的两个常量都没变**（`mskB=512`、`ubEnd=188928`），由包内既有的 `static_assert(RadiusCsrUB<2>::ubEnd == 188928)` 保护。 |

`segA` 与 ① 的关系：本包的主机制（②③④）只服务 D=3 的 c5，①是为了不让本包背上 c2 的已知缺陷（不被 ① 触碰的那条支本来就是本包要的比较基准）。

---

## 2. 为什么这不是已封方向

- 不是 `postS`：`postS` 是**已落地**的前提（`v2265` 就有），本包没改它；本包吃的是 `postS` 的**副作用**（池不再排序 ⇒ 二分屏蔽失效 ⇒ 只能走全宽罚链）。
- 不是 `workspace`：`pSX/pSY/pSZ/pSJ` 是从**输出张量** `a.o0/a.o1` 里切出来的（L4375-4389），`workspace[0]` 恒 0。
- 不是 `unsigned↔float` 强转：本包一个 `float` 转都没有，`And` 全是整数/掩码域。
- 不是 32 B 对齐的**违例**：`m16` 是按 32 B **向上**取整（`And` 的 dst 基址 `oMK=115744`、`oMK+512` 都是 32 B 对齐，见 §5 的真常量自检）。
- 不是「造表向量化 / blockDim / 屏障 / FMA / fp16 打包 / 块级 AABB / 一维 F2 / 标量 qgrid / `Gather` 12 B 跨步 / `DataCopyPad` 非对齐基址」中的任何一条。
- 也不是"再发一次 `segA`"：`segA` 在这里是**回退**（`v2276` 已经验证过同一行），本包的新东西只有 ②③④。

---

## 3. 预期增益（四步台账，全部 `[UNVERIFIED]`）

**lane 账**（每核，c5 = `n 61440` ⇒ 1536 点/核、`m 5120` ⇒ 128 查询/核、`al=832`、`w = nb*as = 3*832 = 2496`、43 格/核）：

| | 每格 lane | 每核 lane（43 格） | cycle @0.156/lane | µs @1.8 GHz |
|---|---|---|---|---|
| 旧：`5×w` | 12 480 | 536 640 | 83 716 | 46.5 |
| 新：`w + w/16`（`2496 + 160`） | 2 656 | 114 208 | 17 817 | 9.9 |
| **差** | **9 824** | **422 432** | **65 899** | **≈ 36.6** |

顺带省掉 5 道 `PipeBarrier<PIPE_V>`（≈1.04 cycle/道）与 5 次 op 发射的固定开销 ⇒ 报 **−34 ~ −39 µs**。

**µs → 均分（必须四步走完）**：`tbest(c5) = 63.281`，现 `t = 195.234`。

| 预测 t | `t/tbest` | score(c5) | 本格 Δ | ÷8 均分 |
|---|---|---|---|---|
| 195.234（现） | 3.085 | 26.465 | — | — |
| **158.6（中值）** | **2.506** | **30.618** | **+4.153** | **+0.519** |
| 162（悲观） | 2.560 | 30.135 | +3.670 | +0.459 |
| 156（乐观） | 2.465 | 31.005 | +4.540 | +0.568 |

⇒ **预期均分 +0.52（区间 +0.46 ~ +0.57）**。⚠️ 我此前口头报过的 "+0.9" 是错的：那是把 34~39 µs 的 **cycle 账**当成了 µs 差再套 ln，**四步走完只有 +0.52**。

**它不解决哪几格**：`c1/c2/c7/c8`（D=2，二进制逐字节不变 ⇒ 理论 Δ = 0）、`c3/c4/c6`（不走 `spOK && ignSame` 这条支，或 D=2 ⇒ Δ = 0）。**本包只动 c5 一格**，且只在 `ignore_same_index = true` 的用例上兑现。

---

## 4. 预登记判据（发炮前写死，事后不许改）

1. **必须 8/8 Pass**；`c5` 的 golden 必须逐字节 OK（`ignSame=true` 的用例一旦语义错 ⇒ 必定 WA，这是本包最硬的自检）。
2. **机制兑现**：`c5 ≤ 175 µs`（−10 %）。区间预测 156~162；落到 170 以上算**机制没兑现**（先怀疑 `And<uint16_t>` 是真机慢指令，而不是"窗口不好"）。
3. **反证条件**：`c5 ≥ 180 µs` ⇒ 判负、回滚；`c1/c2/c7/c8` 任一格偏移 > ±0.5 µs 而代码未动 ⇒ 记窗口漂移，**不许**当成本包的收益/损失（AGENTS §0.1：c2 同码可漂 +18 %）。
4. **不许**用本包解释 ms 三格（c3/c4/c6 的代码路径不经过 ②③）。

---

## 5. 本地证据（**只证语义与布局，不是性能**）

门禁：`python -B build/us4_sub5/suite_and.py`（新脚本；复用了 `build/v2202_suite/run_suite.py` 的整文件 g++ 编译 + **朴素全量扫 golden 逐字节对拍** + **40 核伪并发**）。
冻结文件**零改动**：`And` 的桩是**在内存里的 TU 文本尾部追加**的（`build/research/2dtile/shim2dt.h`、`build/v2202_suite/shim_sort.h` 一个字节没动）。

```
用例 34/34 PASS
RESULT: PASS
v2282-c5-n60k-m5120-ign1-r2.0     PASS  csr=40 nek=2323  ncore=40 andw=2323  old=0
v2282-c5-n60k-m5120-ign1-r0.126   PASS  csr=40 nek=2323  ncore=40 andw=2323  old=0
v2282-c5-n60k-m5120-ign0-r2.0     PASS  csr=40 nek=0     ncore=0   andw=0     old=0
v2282-c5-n60k-m5120-ign0-r0.126   PASS  csr=40 nek=0     ncore=0   andw=0     old=0
v2282-d2-ign-old-chain (D=2)      PASS  csr=40 nek=0     ncore=0   andw=0     old=123
UB 布局自检（内核真常量）: D=3 mskB=1024 oMK=115744 align(msk)=0 align(msk2)=0 ubEnd=185888 m16(w=2560)=160
                          | D=2 ubEnd=188928 mskB=512
```

- **`ncore=40 / nek=2323 / andw=2323`** ⇒ AGENTS §9 ⑳ 要求的"插入执行计数"：判题真形状（`n=60000, m=5120, D=3, fp16, k=64`, `bn=40`）下，**40 个核全部**进了新掩码域路径，`And` 桩真被调用 **2323 次**（= 43 格 × ~54 批，与"每格 1 批 × 43 格/核 × 54 次外层"量级一致）。
- `ignSame=false` 两例 `nek=0` ⇒ 整段 `if (spOK && a.ignSame)` 不进，新路径**不该**跑，实测没跑（这正是"掩码面不会被野数据"的那种自证的反面）。
- **D=2 回退面**：`n=16385, m=512, D=2, fp32, k=64, ign=1, bn=40` ⇒ `old=123 ∧ nek=0` ⇒ 旧 5-op 链仍在跑、新路径一次没进（`msk2` 在 D=2 只是 `msk` 的别名，永不使用）。
- **UB 常量取自内核本身**（不是手抄镜像）：D=3 `ubEnd = 185888 ≤ 192512`（188 KB 预算内，余 6 624 B）；`oMK` 与 `oMK+512` 都 32 B 对齐；`m16(w=2560,max) = 160`（320 B ≤ msk2 的 512 B）；**D=2 `ubEnd = 188928`、`mskB = 512` 与改动前逐字相同**。
- 语义等价性（`NOTES` 层面的证明）：`t = ppj - qi` 两端都是 `|·| ≤ 65536` 的整数 ⇒ fp32 精确 ⇒ `t == 0 ⟺ ppj == qi`；
  旧链 `t² → Mins(·,1) → -1 → ×(-1e30) → +dB` 的净效果恰好是"`ppj == qi` 的 lane 加上 `1e30`"，新链是"把这些 lane 的掩码位清掉"。
  两者都让该 lane `> r2` 落选；**毒化 lane（`ppj = -1`）在两条链里都是 `t ≠ 0` ⇒ 保留**（`-1 ≠ qi ≥ 0`）。
  `tB[ts*as + al, (ts+1)*as)` 是上一批残留，但 `GatherMask` 每条只读 `< al` 位 ⇒ 与野 bit 无关（与包内既有 `CompareScalar(…, LE, w)` 同一前提）。

---

## 6. `[UNVERIFIED]` 清单（本地无法验证、只能平台回答）

| # | 断言 | 依据 | 反证条件 |
|---|---|---|---|
| 1 | **`AscendC::And` 在 Atlas A2 上可用，且只吃 `uint16_t`/`int16_t`** | 官方 SIMD-API「逻辑计算 / And」页（lead 已逐字核对，`template<typename T> void And(dst, src0, src1, const int32_t& count)`，A2 支持类型 `uint16_t/int16_t`） | 编译报 `no matching function for call to 'And'` 或"数据类型不支持" ⇒ 本包全 8 格 Compile Error |
| 2 | `CompareScalar` 的 `CMPMODE::NE` 在真机可用 | 桩的枚举 `{LT,LE,GT,GE,EQ,NE}` 是照官方 `CMPMODE` 抄的；包内既有代码只用过 `LE` | 若报 NE 不支持 ⇒ **备胎**：`Abs(tB, tB, w)` + `CompareScalar(msk2, tB, 0.5f, CMPMODE::GT, w)`（`Abs` 在 `refs/**/pinv_cube_residual.h:84` 有真机先例；只多 1 条 op，仍省 4 条） |
| 3 | `And` 允许 `dst == src0`（原地相与） | 逐元素按位运算的常规约定；**且本文件自己就有真机在跑的同类原地 op**：L5169 `Add(dB, dB, tgt, w)`、`Mul(tB, tB, tB, w)`、`Mins(tB, tB, 1.0f, w)` 全是 `dst == src0` | 若报冲突 ⇒ 改成 `And(msk2, msk, msk2)` 并让后面的 `GatherMask` 改读 `msk2`（第 2 个 `GatherMask` 调用点也要跟着改） |
| 4 | `m16` 个 `uint16`（而不是 `w/32` 个 `uint32`）是对的 | 掩码是**位压缩**的：`GatherMask(…, u.msk.ReinterpretCast<uint32_t>()[(tq*as)/32], …)` ⇒ 1 bit/lane、LSB-first（`v653-bitscan` 已证）。按位与与"16 个一组还是 32 个一组"无关，只要两个面同布局 | 若真机 `And` 的 count 语义是"元素数"而 `uint16` 元素 = 2 B ⇒ 我给的 160 元素 = 320 B，正好覆盖 2496 bit 的 312 B ⇒ 仍对 |
| 5 | 每核 lane 账（`0.156 cycle/lane`、`al=832`、`w=2496`、43 格/核） | `build/us4_sub5/C5_BREAKDOWN.md` §3（模型账，无一处实测） | `c5` 读数掉到 175 µs 以上 |
| 6 | `tbest(c5)=63.281`、现 `195.234` | lead 供给 | `tbest` 是跑步机 ⇒ 报账必须用**同一时刻**的 `_read_shot.py` 读数重算 |

---

## 7. 交付面自检

- 4 文件：`op_kernel/radius.cpp` / `op_host/radius.cpp` / `op_kernel/radius_tiling.h` / `op_kernel/tiling_key_radius.h`。
- 源码总量与逐文件 md5 见 §8。
- `CRLF = 0`（全部 LF，写入时 `newline='\n'`）。
- `workspace[0] = 0`（host 未改，`GetWorkspaceSizes(1)[0]` 仍是 0）。
- 无 `PRINTF` / `getenv` / 读环境变量。
- 新脚本只有两个：`build/us4_sub5/make_v2282.py`（生成器，供复现）、`build/us4_sub5/suite_and.py`（门禁，含 `And` 桩注入与活性计数）。

## 8. 文件指纹

见 `build/us4_sub5/v2282_fingerprint.txt`（生成于本包完成后，含 4 文件字节数/md5 与总量）。
