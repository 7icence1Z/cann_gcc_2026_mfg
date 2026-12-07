# v2179-c6-bisect-s3 —— c6 的 507015 二分：阶段 1-3 vs 阶段 4

## 1. 血统与指纹

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2173-c6-bisect`（kernel md5 `4fdbbaff301f32d0e4f8e105ebc8af7f`，326 982 B，5 854 行） |
| 判读血统 | `v2175-c6-bisect-s6`（T56 `6b0f40b385ad43bbe04ff52e`，闸在 `sync#4` 之后：c6 仍 **RE**）→ `v2176-c6-bisect-s4`（T57 `6b0f47f585ad43bbe0628911`，闸在 `sync#3` 之后：c6 仍 **RE**）→ `v2178-c6-bisect-s2`（T58，闸在 `sync#2` 之后：c6 变 **WA `102.671 µs`**） |
| 本包 kernel | **327 701 B**，md5 **`c964a8eb38e868c154f5e2a6f6eb5c33`**，**5 863 行** |
| `op_host/radius.cpp` | `fb8dd3c10cf28c162c97ebcad409ef87`（逐字节同 v2173；`currentWorkspace[0] = 0;` 在 L282） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618`（同上） |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde`（同上） |
| 四文件合计 | **357 101 B**（< 390 000）；`\r`=0、控制字符=0、`PRINTF`/`getenv`=0、`(float)(<无符号>)`=0 |

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`：在父包 **L4586 `PipeBarrier<PIPE_ALL>();` 之后、L4588「阶段 4」头注释之前**
插入 **9 行**（8 行注释 + 1 行语句 + 1 空行），**不删、不改任何既有行**：

```cpp
    PipeBarrier<PIPE_ALL>();          // ← 父包 L4586（阶段 3 的最后一条语句）

    // ===== [v2179 · T59] 二分闸：阶段 1-3 之后、阶段 4 之前 =====
    //   ……（7 行血统/一致性/预期读数注释，见文件）
    if (kW) { return true; }          // ← 本包唯一新增语句（子包 L4595）

    // ================= 阶段 4：点重排 + 查询重排 → sync#3 =================   ← 父包 L4588
```

审计结果（`build/v2179_verify.py` §2，逐行 `difflib`）：**差异块 = 1 个 `insert`**，位置 = 父包 L4588，
插入 9 行；`DataCopyPad(` / `RPAD(` / `PipeBarrier<PIPE_ALL>()` / `syncAll(` / `RadiusCsrPrefixVec<DD>(`
相对父包的计数 **全部 ±0** ⇒ 既有语句一条没动。

## 3. 为什么不是已封方向

T56 排除阶段 6、T57 排除阶段 5 ⇒ 507015 严格落在 `sync#3` 之前；
T58 证明阶段 1-2 干净（提前返回是 WA 而不是 RE）⇒ 严格落在 **L4408–L4703**。
本包把这一段对半切开：`{阶段 3}` vs `{阶段 4}`。

## 4. 预登记判据

| c6 读数（T59） | 结论 | 下一步只查 |
|---|---|---|
| 仍 `Runtime Error (ACL error 507015)` | 507015 在**阶段 3**（L4408–L4586）：`shHist` 40 行转置归约的两处 2D `DataCopyPad`、`RadiusCsrPrefixVec`（`Gather` 字节坡道 / `Add(B[s],A[s],A[0],c8-s)` / `Cast`）、`v2173` 里 c6 唯一没被 c3/c4/c5 覆盖的几何 = `C=576`（`sLen∈{8,16}`）或 `hInO1=true`（H 组落 o1） | `c0/c1/sLen/sB/gapB`、`u.hblk[(40+r)*sLen]`、`offT.SetValue(C)`、`gPH/gQH` 的 64 B 基址 |
| 变 `WA`（输出面未写）或 Pass | 507015 在**阶段 4**（L4588–L4703）：`pSX/pSY/pSJ`、`pQX/pQY/pQJ` 的 scatter（`dst` 来自 40 核前缀表），以及 **`myf==false` 的浮点游标**（L4651–4653 / L4692–4694）——**这是 c6 在全 8 格里独占的一段代码**（见 §5.3） | `dst` 上界、`u.cMy/u.qMy` 的值、`cid` 来源 |

**预登记预测（本子代理的静态结论，允许被推翻）：c6 在 T59 应当变 `WA`。**
理由：§5 用算术 + T58 的 `102.671 µs` 把 c6 的几何钉成 `C=1024 / hInO1=false / useHalo=false / cidCache=true`，
这与 **c4 的阶段 3 逐句同形**（c4 8/8 Pass）⇒ 阶段 3 不可能单独在 c6 上炸；剩下的唯一 c6 独占代码就是阶段 4 的浮点游标。

**辅助判据（读数有效性）**：`!kW` 档（c1-c5）必须全 Pass 且落在 T58 窗口
（c1 `7.097±0.05` / c4 `419.035±2` / c5 `194.157±2` µs，取自 v2178 同夜读数）；`!kW` 路径逐字节未变 ⇒ 任何退化都算窗口漂移。

## 5. 本包的静态算据（本轮 forensics 的结论，供 T59 之后省时间）

### 5.1 c6 的阶段 3 分支是 `shHist == true`，不是 `C∈{144,64}`

- `kW ⇒ !kAny`（L4005-4006 的 `kAny` 要求 `n ≤ 8192 ∧ m ≤ 163840`，与 `csr_legacy` 门互斥）
  ⇒ 入口门 L4019-4026 把 c6 钉成 `k∈[9,31] ∧ n∈[4096,8192] ∧ m≤131072`。
- 布局搜索 L4132-4158：`cp ∈ {1024,576,256,144,64}`（L4134），`hB = 1280 + 320·cp`（L4135），
  `qsMin = nqA`（L4146）⇒ `qs ≡ 4` 恒成立 ⇒ `a0 = 4·qStep + 3·pStep + (hi==0 ? hB : 0)`，
  `a1 = (hi==0 ? 0 : hB)`（L4150-4151）；取**第一个**装得下的 `(ci, hi)`。
- `hB(1024) = 328 960`；`G=32/hi=0` 的装得下条件（含 `roundup32` 余量）≈
  `m·(8k−16) ≥ 12n + 329 209`。kW 档 `m·k ≥ 65536` 时左边最坏（k=9）也有 `524 288 − 1 048 576/k ≥ 407 780`，
  而右边（n=8192）只有 `427 297` ⇒ **k=9 时 m ≥ 7 652 就必然落在 `C=1024 / hInO1=false`**；k≥11 时恒成立。
- T58 的 `102.671 µs` 反过来证实 m 很大：按「每查询 ≈52 cycle（5 次 UB 标量访问 ×7.4 + ALU）、
  40 块发射 ≈14.5 µs、阶段 1 ≈3 µs」估，`nq/核 ≈ 2.4–2.9e3` ⇒ **m ≈ 1.0e5**（最保守的读法也不低于 ~5e4）
  ⇒ 远大于 7 652 ⇒ **`C=1024, hInO1=false, hStg8` 分支，与 c4 的阶段 3 逐句同形**。
- `shHist = (!useHalo) && (C ≥ 256) && ((C&7)==0)`（L4408）；`useHalo ≡ haloG ≡ false`（L4076、L4313）
  ⇒ `C=1024/576/256/1728` 全为 **true**。`C∈{144,64}` 需要 `m·k ≲ 2.8e4`（n=8192）+ `o1A==false`，
  与 T58 的 102.671 µs 直接矛盾 ⇒ **`shHist==false` 分支（L4478-4582）在本轮 4 发里一次都没执行**
  （它是**未测死码**，做结论时不许当嫌疑，也不许当"已验证"）。

### 5.2 c6 的 `cidCache` 恒为 true，阶段 4 的 fail-open 死码不执行

`cidCache = (npt + nq ≤ pcap − cidBase)`（L4325，`pcap=4096`，`cidBase=0`）。
`npt ≤ ⌈8192/40⌉ = 205`；`nq ≤ nqMax = ⌈m/40⌉+qa−1 ≤ 3 280`（L4058 已把 `nqMax > 4096` 的 shape 判 false）
⇒ **`npt+nq ≤ 3 485 < 4 096` 对任何进得来的 kW shape 恒成立** ⇒ 阶段 4 的 `!cidCache`
（L4610-4613 / L4673-4676 重新用 `RadiusCsrCidPlanesF` 算 cid）是死码，`cidP` 的读下标恰是阶段 2 写过的那些。
⚠️ 反过来说也成立：**c6 能在 `sync#3` 之前 RE，就已经证明它 `m ≤ 131072`、`n ≤ 8192`、`cidCache==true`**。

### 5.3 `myf == false` 是 c6 独占的一段代码

`c4f = (DD==2) && !FP16 && !kW`（L4334）；`myf = (c4f || DD==3 || (DD==2&&FP16)) && !useHalo && !kW`（L4346）。
⇒ 任何 `!kW` 且 `DD==2` 的 fp32 形都会落进 `c4f==true ⇒ myf==true`；`DD==3`/fp16 形（c3/c5）也 `myf==true`。
**`myf==false` 只可能出现在 `kW` 档 ⇒ 8 个判题格里只有 c6 执行 L4651-4653 / L4692-4694 的浮点游标**
（`u.cAcc` 当 float 计数、`u.cMy` 当 int32 起点）。这是"c6 独占"的唯一一段阶段 3/4 代码。

### 5.4 已在阶段 3/4 内逐项排除的嫌疑

| 嫌疑 | 结论 |
|---|---|
| `u.hblk` 容量 | `80·sLen ≤ 80·32 = 2 560` float ≪ 8 192（`hblk` 与 `ppx..ppj` 别名，窗口 8 192 float）；阶段 3 读完 `hblk` 后由 `PipeBarrier<PIPE_ALL>` 收口 |
| 2D `DataCopyPad` 对齐 | `c0 % 8 == 0` ⇒ GM 基址 32 B 对齐；`sB = sLen·4` 与 `gapB = (C−sLen)·4` 都是 32 B 倍数；`dstStride=0` 打包写 UB（`oPX=46 080` 也是 32 B 倍数） |
| `RadiusCsrPrefixVec` 越界 | `Duplicate(A,0,n8+8)` ≤ 1 032 ≤ `pcap 4 096`；`iA` 坡道只在 `ppj`（1 024 float）内；`Gather` 的最后一个哨兵下标 `c8·4` 落在 `ppx` 区内；`offT.SetValue(C)` 需 `ccap > C`（1 280 > 1 024/576）✓ |
| `u.dd`/`cidP` 别名 | `u.dd` = `[111 616, 128 000)`，阶段 3 只写 `hblk`(46 080..78 848)、`cAcc/qAcc`(30 720/35 840)、`ppx/ppy/ppz/ppj/tmp`，**不碰 `u.dd`**；`u.tmp`(128 000) 与 `cidPX` 同址但 `cidCache==true` ⇒ 阶段 4 不再读 `cidPX` |
| `o1` 平面预算 | `qInO0 ≡ 4`（L4146）⇒ `qx/qy/qj/cnInO1` 四个开关全假；只有 `hInO1` 可能落 o1，且 `a1+32 ≤ gO` 通过；§5.1 已算出 c6 的 `hInO1==false` |
| 阶段 4 写地址 | `dst = cMy[cid] + slot < n ≤ 8192`（点）/ `< m`（查询），`pSX/pSY/pSJ` 各 `⌈4n⌉₃₂` B、`pQX/pQY/pQJ` 各 `⌈4m⌉₃₂` B ⇒ 三张面都装得下；`cid ∈ [0, gx·gy) ⊆ [0, C)`（`RadiusCsrCid` L3757-3766 与 `RadiusCsrCidPlanesF` 都夹紧到 `[0, gn−1]`） |
| `syncAll` 一致性 | 阶段 3 的 `sync#2b`（L4460）在 `if (sLen>0)` 之外、`shHist` 在 40 核上同真/同假（只由 `C` 决定）⇒ 不破坏核间一致；阶段 4 的 `sync#3`（L4703）在 40 核上都执行 |

⇒ **阶段 3 找不到任何 c6 独占的越界/对齐/别名路径；阶段 4 的浮点游标是唯一"只有 c6 走"的代码。**

## 6. 本地验证（`python -X utf8 -B build/v2179_verify.py`）

门禁脚本（本包新建，**不是**常设门禁）：`build/v2179_verify.py`（复用 `build/v2166_verify.py` 的
hostsim + `SORT_STUB`，即 "A = 出厂标量链 / B = 本包向量臂" 那套 A/B 对拍）。

1. **静态（A）**：4 文件 **357 101 B** < 390 000；CRLF=0、控制字符=0；`currentWorkspace[0] = 0;` 保留；
   禁用 API 0；`(float)(<无符号>)` 0；`if (kW) { return true; }` 恰好 1 处。
2. **唯一变量（B）**：1 个 `insert` 块（9 行，父包 L4588 处）；既有语句计数 5 项全 ±0；
   行序 `sync#2`(L4401) < 闸(L4595) < 阶段 4 头(L4597)。
3. **语义（C，`bn=40` 判题拓扑，21 个形）**：
   - 编译 A（标量链）/ B（本包）/ **M（变异体：`if (kW)` → `if (true)`）** 三个可执行体，全 OK；
   - `!kW` 6 形（k=8/32/64 × n=4096/8192）：**A 与 B 输出逐字节相同**、`unwritten=(0,0)`、`ok=40`、`Σnq==m`、`viol=0`、`@ALN32` 0；
   - `kW` 12 形（k=3/7/11/12/31/63 × n=4096/8192 + `m=52 028/8 000/2 115` 三个大 m 形）：
     **B 与 M 输出逐字节相同**（⇒ 闸恰好在 `kW` 上生效、生效点在阶段 2 之后 / 阶段 4 之前）、
     `unwritten ≠ (0,0)` 且与 M 逐位一致、`ok=40`、`Σnq==m`（⇒ 阶段 1-2 完整跑完才返回）、`viol=0`。
   - 结果：**RESULT: PASS**（`kW` 闸生效、`!kW` 逐字节未变）。
4. 输出文件：`build/v2179_verify_out/`。

## 7. 预期增益

**0**（判定性探针；`kW` 档变快/变慢都不算速度数据点 ⇒ 不许记台账）。

## 8. 本地门禁盲点（本机无 NPU/CANN）

- **不能编译真机、不能实测**：本包语义网格只证"闸在哪里、有没有动别的代码"；
- hostsim **不建模** flag 语义、32 B 写粒度、UB 越界、真机 507015/507035 ⇒ **本地全绿 ≠ 真机不炸**；
- `tiling_key_*.h` 内容本地零校验（变参宏吞掉一切），本例未改它。

## 9. 提交状态

**未发**（本子代理按指令不碰平台；发炮由 lead 决定）。
