# v1942-cells-novs —— cells 臂「精确复核」的**零 V→S 单遍收尾快路**：`GatherMask` 压实 + 64 lane 浮点魔数造 `o0` 行，把每查询的标量回读链整段删掉

> **本包不改算法、不改路由、不改 tiling、不改 UB 布局（新增 0 B）。**
> 唯一变量：ms 四格里 `!SMALL_US` 分支的 **cells 臂收尾 flush**（`RadiusCellGroup` 的最后一次
> `RadiusCellExact` 调用）—— 从「`GatherMask` → `PIPE_ALL` → 标量回读 `selv/nh/last` → 逐槽 `SetValue`
> 写回」改成「`-1` 预填 + `GatherMask` 压实 + 64 lane 浮点魔数造 `o0` + 定长 `Cast` + `DataCopyPad`」。
> 其余 3 个文件与父包**逐字节相同**。
>
> **sid = 未发**（本包从未提交平台；台账里不许借别人的 sid）。

---

## 0. 一句话

`v1938-cells-l2sub` 把 c4/c5 的候选长度砍掉 61%~92%，实测却**慢了 +9% / +12%**（判题机）。这条负结果
把靶子钉死了：`RadiusCellExact` 的瓶颈**不是向量吞吐（`al` 的长度）**，而是**每查询的固定延迟** ——
`GatherMask` 的两个 `uint64_t&` 出参逼出两道 `PIPE_ALL`、`last = ids.GetValue(wr-1)` 是每查询一次
真 V→S、夹缝 `SetValue`、`counts` 每查询一读一写、组尾 `nq` 次 `counts.GetValue` 的补 `-1` 循环。

本包把这些**全部删掉**：既然 `v1930-us4-novs` 已在真机上证明「`GatherMask` 往 `-1` 预填的 UB 缓冲压实
**不会脏写尾部空槽**」（判题 8/8 Pass，sid `6b0ad07285ad43bbe05d75ff`），那就把同一套形态搬进 cells 臂：
空槽的 `-1` 由**预填**给出、`o0` 行由**浮点魔数**从压实后的 `o1` 行推出来，**一个标量回读都不需要**。

---

## 1. 血统、唯一变量、md5

| 项 | 值 |
|---|---|
| 血统包 | **`ops/radius/v1930-us4-novs`**（当前生效包，衍生分 35.78） |
| 父 `op_kernel/radius.cpp` | 155 077 B，md5 **`3CFA6FDA59B134D94F5640F612729DDC`** |
| 父 `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036A15004028CF2B3069319C56A7618` |
| 父 `op_kernel/tiling_key_radius.h` | 1 146 B，md5 `C34C69A6DDB6E9922249C51E8A2A1E88` |
| 父 `op_host/radius.cpp` | 13 440 B，md5 `C281F275527B9B83538CD82513BFC720` |
| 本包 `op_kernel/radius.cpp` | **164 483 B**，md5 **`AEBFF4AFF87D89833BF525425813BC1F`**，UTF-8，`\r\n == 0` |
| 本包其余 3 个上传文件 | **与父包逐字节相同**（md5 同上三行，`hygiene.py` §4 逐字节核对） |
| 差分 | `+138` 行（`_prefire_check.py` 报「新增/改动 138 行」），体积 `+9 406 B` |
| 源文件体积 | 164 KB ≪ **390 KB** 红线 |
| **UB 增量** | **0 B**（`RadiusCellUB` 一个成员都没加，快路复用已死的 `u.work` / `u.mask` / 五个 tie 缓冲） |
| **唯一变量（精确到行，行号以本包文件为准）** | ① `op_kernel/radius.cpp` **L1677–L1781** 新增函数 `RadiusCellExactFast<DD>`（含 L1677–L1723 的论证注释块）<br>② 同文件 **L1799–L1816** `RadiusCellGroup` 内新增的门（`fastOk` / `cleanSinglePass` / `writtenAll`）<br>③ 同文件 **L1850**（中途 flush 置 `cleanSinglePass = false`）、**L1887–L1904**（收尾 flush 分流 + 尾补 `-1` 循环加 `writtenAll` 条件） |
| `RadiusCellExact` | **L1561–L1675，与父包逐字节相同** ⇒ `ignSame == 1` 与「多轮 flush」的组**可证不变** |
| sid | **未发** |

与父包**零交叉**的部分：`SMALL_US == true` 的 µs 四格（`v1770` 的 `if constexpr (!SMALL_US)` 已把整条
cells 臂编译期裁掉）、网格臂 / 分段臂 / 标量臂、`op_host` 的 tiling、三份 tiling 头 —— 全部一字未动。

---

## 2. 改了什么（逐段）

### 2.1 新增 `RadiusCellExactFast<DD>`（L1677–L1781）

逐查询只剩向量指令，**0 次 V→S、0 次 `PIPE_ALL`、0 次逐槽 `SetValue`、0 次 `counts` 读写**：

```cpp
for (int q0 = 0; q0 < nq; q0 += 8) {                 // 与父包 v1720 同：8 条查询一批
    const int rem = (nq - q0 < 8) ? (nq - q0) : 8;
    for (int qq = 0; qq < rem; ++qq) {
        const int q = q0 + qq;                       // ← **组内下标**，不是全局查询号
        const int64_t i = epoch + u.rows.GetValue(first+q);      // 唯一保留的标量读：行号（uint16）
        for (int d = 0; d < DD; ++d) {                // 点到查询的 d2：同父包 clamp 形式
            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al); PipeBarrier<PIPE_V>();
            Mul(v, v, v, al);                             PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist, u.dist, v, al); PipeBarrier<PIPE_V>(); }
        }
        CompareScalar(u.mask, u.dist, a.r2, CMPMODE::LE, al);   PipeBarrier<PIPE_V>();
        Duplicate(u.work, -1.0f, (uint32_t)kk);                 PipeBarrier<PIPE_V>();  // ① 空槽 -1 来源
        uint64_t selv = 0;                            // 只作 GatherMask 的引用左值，**永不读**
        GatherMask(u.work.ReinterpretCast<int32_t>(), u.packed(3).ReinterpretCast<int32_t>(),
                   u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used, {1,1,0,0}, selv);
        PipeBarrier<PIPE_V>();                        // ② 压实：命中→点号 j，空槽→-1
        Cast(u.i32tie[qq*kk], u.work, RoundMode::CAST_ROUND, kk);   // o1 行
        Mins(u.idtie[qq*kk], u.work, 0.0f, kk);       // ③ o0 行 = 64 lane 浮点魔数链：
        Adds(u.idtie[qq*kk], u.idtie[qq*kk], 1.0f, kk);          //    j≥0→0, j=-1→-1
        Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+1), kk);  // →1 / 0
        Adds(u.idtie[qq*kk], u.idtie[qq*kk], -1.0f, kk);         // →i+1 / 0  ⇒ →i / -1
        PipeBarrier<PIPE_V>();
    }
    const int tot = rem * kk;
    PipeBarrier<PIPE_ALL>();
    Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);   // 查询号 i：float → int32
    PipeBarrier<PIPE_V>();
    Cast(u.o0tie, u.cvtie, RoundMode::CAST_NONE, tot);    // o0 行：int32 → int64
    PipeBarrier<PIPE_V>();
    Cast(u.o1tie, u.i32tie, RoundMode::CAST_NONE, tot);   // o1 行：int32 → int64
    PipeBarrier<PIPE_ALL>();
    for (int qq = 0; qq < rem; ++qq) {                    // 与父包 L1667/L1668 **逐字同形**
        DataCopyPad(g0, u.o0tie[qq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
        DataCopyPad(g1, u.o1tie[qq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);   // 同父包 L1670/L1671
}
```

**魔数链为什么逐位精确**：`i + 1 ≤ 65537 < 2^24`（`m ≤ 65536` 由 `RadiusQueryCells` 的入口闸给出），
`j ≤ 16777215 < 2^24`（`n ≤ 0x1000000`）⇒ `Muls` 与 `Adds` 的每一步都落在 float 的**精确整数区**，
与 `Cast(..., CAST_ROUND)` 的整数化结果逐位一致。`Mins(t, work, 0)` 对 `j ≥ 0` 给 0、对预填的 `-1`
给 `-1`（`Mins` 是 `t = min(a, b)`，`contract` 由调用方给），整条链**不需要知道命中几个**。

### 2.2 `RadiusCellGroup` 的两道门（L1799–L1816）

```cpp
const int  kkG = (int)a.k;
const bool fastOk = (a.ignSame == 0) && kkG > 0 && kkG <= 64 && (kkG & 7) == 0
                    && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)
                    && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);
bool cleanSinglePass = true;      // 本组从未中途 flush 过
bool writtenAll = false;          // 收尾快路已把本组每条查询的 `0..k` 全部写满
int used=0;
```

- `fastOk` 全是 **fail-closed** 的结构条件，与格号 / 形状无关：
  `ignSame == 0`（见 §5）、`0 < k ≤ 64`（五个 tie 缓冲各 512 lane，`8×64 = 512` 恰好装满）、
  `k & 7 == 0`（`kk*8` 字节是 32 B 的整数倍，且行偏移 `i*k*8` 必是 64 B 倍数）、
  `o0/o1` 基址 32 B 对齐（`DataCopyPad` 目的基址要求，与 `v1032`/`v1930` 同一道闸）。
- `cleanSinglePass`：中途 flush 一次就永远 false（L1850）。

### 2.3 收尾 flush 分流 + 尾补 `-1` 循环加条件（L1887–L1904）

```cpp
if (used && st+len==a.n) {                       // 本组最后一次 flush
    if (fastOk && cleanSinglePass) {
        RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);
        writtenAll = true;   used = 0;
    } else {
        if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }   // 父包原路，一字未改
        used = 0;
    }
}
...
if (!writtenAll) {                               // 父包原路时逐字等于父包
    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
}
```

**三条改动为什么不能拆**（AGENTS「一个变体只改一件事」的例外论证）：
① 删掉门直接把快路无条件接上 ⇒ 中途 flush 过的组里 `u.counts` 已非全 0，快路「每条查询都从 0 开始
写」的前提不成立 ⇒ 语义错；② 留着尾补 `-1` 循环不影响正确性，但 `writtenAll` 是「快路真的把整行写满」
的唯一凭证，拆掉它就没有任何东西保证「跳循环」合法；③ 函数体与门共享同一个前提（`fastOk` 的形状
条件同时是缓冲容量条件）。⇒ 三者是同一机制的「函数体 / 门 / 收尾」三面，拆开任何一条都不成立。

### 2.4 容量与边界（逐条核过，全部 32 B 对齐）

| 缓冲 | 偏移 / 容量（字节） | 快路的用法 | 上界 |
|---|---|---|---|
| `u.work` / `u.hits` | 139264，4096 float | `Duplicate(..., -1, kk)`、`GatherMask` 目标 | `kk ≤ 64` ⇒ 只用 64 lane；`used ≤ u.capacity = 4096` |
| `u.mask` | 155648，`cap/8` | `CompareScalar(al)` | `al = (used+63)&~63 ≤ 4096` |
| `u.packed(0..3)` | 40960 / 57344 / 73728 / 90112，各 4096 float | 读（`Adds` / `GatherMask` 源） | 只读 |
| `u.idtie` | 182272，512 float | `Mins`/`Adds`/`Muls`/`Adds`，下标 `qq*kk` | `tot = rem*kk ≤ 8×64 = 512` **恰好装满** |
| `u.cvtie` | 186368，512 int32 | `Cast` 目标（float→int32） | 512 ✓ |
| `u.i32tie` | 184320，512 int32 | `Cast` 目标（压实 j） | 512 ✓ |
| `u.o0tie` / `u.o1tie` | 24576 / 28672，各 512 int64 | `Cast(int64←int32)` 目标 | 512 ✓（`qq*kk*8` 字节偏移，64 B 对齐） |
| UB 末端 | 188416 ≤ 192512 | —— | **新增 0 B** |

---

## 3. 为什么不是已封方向（逐条对照 `AGENTS.md`）

| 已封条目 | 本包为什么不撞 |
|---|---|
| §0.7 第 9 条 (d)：「`D1+D2`（预填 `-1` + 常量长度 `DataCopyPad`）已判负 `+8.4 µs`（`v838`）」 | `v838` 判负的形态是**逐命中跨行重排 `(i, id)` 对**。本包**不跨行重排**：每查询的 `(i, id)` 只落在它自己的 `kk` 槽里，向量只做「同一行内的压实 + 填空」。这正是 `v626-vecfill` 能成、`v838` 不能成的区别 |
| §0.5 第 5 条：「`Cast` + bulk `Copy` 取出」已闭 | 关的是**逐命中**取出；本包把逐命中取出整段删掉（`v1930` 已用同一形态在 `RadiusSmallDirect` 上判题 8/8） |
| §0.1 末段：「逐命中取出 ≈0.7 µs 是当前实现的性质，要把它降到每批一次」 | 本包就是那件事在 **cells 臂**上的同构实现（`v1930` 在 µs 臂上先做到） |
| §0.5 第 3 条：屏障 / 流水 | 本包**减**两道 `PIPE_ALL`（快路里 `GatherMask → Cast` 之间是 `PIPE_V`），不是换原语、不是加屏障 |
| §0.5 第 4 条：写端攒批 | 落盘形态与父包 L1667/L1668 **逐字相同**，没有新的攒批窗口 |
| §0.5 第 1 条：造表向量化 | 一个字节没碰 |
| §5 第 3 条：「不许预测 Δ<2% 的收益」 | §6 的预期增益标 `[UNVERIFIED]`，并写明**判据是逐格 µs 双向对比**，不是分数 |

---

## 4. 验证矩阵（本机全部跑过，逐条给命令与结论）

| # | 门 | 命令 | 结论 |
|---|---|---|---|
| 1 | 语义主门（29 用例） | `python -X utf8 -B build\_suite_vec.py v1942-cells-novs` | **PASS 0/29 不一致** |
| 2 | cells 臂套件（8 用例） | `python -X utf8 -B build\_suite_cells.py v1942-cells-novs` | **PASS 0/8** |
| 3 | 分段臂套件（13 用例） | `python -X utf8 -B build\_suite_seg.py v1942-cells-novs` | **PASS 0/13** |
| 4 | cells 臂 · 判题拓扑 `bn=40` | `python -X utf8 -B build\v1032_pc.py v1942-cells-novs 40` | **PASS 0/8** |
| 5 | **本包专用 `bn=40` 机制门（新建）** | `python -X utf8 -B build\v1942_cellsnovs\test_v1942.py` | **PASS 0/8**（明细见 §4.1） |
| 6 | 出包体检 / 差分 | `python -X utf8 -B build\_prefire_check.py ops\radius\v1942-cells-novs --parent=ops\radius\v1930-us4-novs` | **PASS（可发）** 0 err / 2 warn |
| 7 | 编码 / 换行 / 违禁强转 / 体积 | `python -X utf8 -B build\v1942_cellsnovs\hygiene.py` | **PASS**（见 §4.2） |

### 4.1 `test_v1942.py`：`bn=40` 的机制覆盖（AGENTS §9 ⑳ 要求的证据）

三列：`REF`（纯标量链，不定义 `RADIUS_HAVE_VEC`）/ `B`（本包）/ `NEG`（把快路两处常量改坏：
`Muls(... (i+1) ...)` → `(i+2)`、`Duplicate(..., -1.0f, kk)` → `-2.0f`）。
`NEG` 列的作用是**证明快路真的被执行了** —— 若某用例 `NEG == REF`，说明快路一次没跑，该用例对快路的
覆盖为零（这正是第一版测试被骗过的地方，见 §4.3）。

| 用例 | n / m / D / k / r / 格点 half | B==REF | NEG≠REF | fast | grp | fastok | clean | orig | mid | Σnq | cores |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c4-sparse | 20000 / 16000 / 2 / 64 / 0.1 / 400 | ✓ | ✓ | 80 | 80 | 80 | 80 | 0 | 0 | **16000 = m** | **40** |
| c4-medium | 20000 / 16000 / 2 / 64 / 5.0 / 400 | ✓ | ✓ | 80 | 80 | 80 | 80 | 0 | 0 | **16000 = m** | **40** |
| c4-dense | 20000 / 16000 / 2 / 64 / 2.0 / **4** | ✓ | ✓（应当不变） | 0 | 0 | 0 | 0 | 0 | **72** | 0 | 0 |
| c5-sparse | 60000 / 4000 / 3 / 64 / 0.1 / 400 | ✓ | ✓ | 40 | 40 | 40 | 40 | 0 | 0 | **4000 = m** | **40** |
| c5-medium | 60000 / 4000 / 3 / 64 / 21.0 / 400 | ✓ | ✓ | 40 | 40 | 40 | 40 | 0 | 0 | **4000 = m** | **40** |
| c5-dense | 60000 / 4000 / 3 / 64 / 2.0 / **4** | ✓ | ✓（应当不变） | 0 | 0 | 0 | 0 | 0 | **40** | 0 | 0 |
| c4-ignsame | 16384 / 16384 / 2 / 64 / 6.0 / 400（`ign=1`） | ✓ | ✓（应当不变） | 0 | 80 | **0** | 80 | **80** | 0 | 0 | 0 |
| c5-ignsame | 16384 / 16384 / 3 / 64 / 6.0 / 400（`ign=1`） | ✓ | ✓（应当不变） | 0 | 80 | **0** | 80 | **80** | 0 | 0 | 0 |

读法与结论：

1. **`ignSame == 0` 的判题档形状：`fast == grp == fastok == clean`，`Σnq == m`，`cores == 40`。**
   c4 形状 80 组 / 40 核 = 每核 2 组（ticket 步长 200、核窗 400），c5 形状 40 组 / 40 核 = 每核 1 组
   —— 与 §6.1 的 ticket 算术完全对上，**没有任何一个核回退、没有任何一条查询漏写或被写两次**。
2. **`mid == 0`**：判题档密度下中途 flush 的探针一次都没触发 ⇒ `cleanSinglePass` 从未变 false。
   佐证：格内候选数 ≈ `n/nc`（c4 = 20000/80 = **250**，c5 = 60000/40 = **1500**），都小于
   `u.packet = 2048`，连探测都不进；更远小于 `u.capacity = 4096`。
3. **超稠密档（`half = 4`，`h ≫ k`）走了另一条路**：`mid > 0`（c4 72 次 / c5 40 次）⇒ `cleanSinglePass
   = false` ⇒ 整组回落 `RadiusCellExact(..., isLast=false)` ⇒ **`fast == 0`**，输出仍逐字节等于 `REF`。
   这是 `cleanSinglePass` 门的第一现场，也是本包唯一一次「收益为 0 但不产生风险」的实证。
4. **`ignSame == 1`：`fastOk == 0`（80 组全部被门拒绝）⇒ `fast == 0`、`orig == 80`**，输出逐字节等于
   父包路径。契约要求这条路的 `j == i` 剔除在父包里是逐查询二分，本包一个字没动。
5. **`NEG` 分辨力**：判题档 4 个用例全部 `NEG ≠ REF`（改坏魔数链 / 改坏 `-1` 预填 ⇒ 必现差异），
   而超稠密档与 `ignSame` 档全部 `NEG == REF`（快路没跑）⇒ **`NEG` 列把「快路真的执行」与「快路
   静默没跑」区分开了**，没有一条断言是空断言。

### 4.2 `hygiene.py` 体检结论

```
文件清单：NOTES.md / op_host/radius.cpp / op_kernel/radius.cpp /
          op_kernel/radius_tiling.h / op_kernel/tiling_key_radius.h   （仅 4 个上传文件 + NOTES）
op_kernel/radius.cpp = 164 483 B  OK（< 390 KB）
5 个文件全部 utf8-OK，CRLF=0，裸 CR=0
AICore 禁 unsigned↔浮点 强转：可疑行 = 0（`(float)(int32_t)(i+1)` 是合规中转）
违禁 API（PRINTF / getenv / printf / TODO / FIXME）：0
与父包逐字节比对：op_host/radius.cpp、radius_tiling.h、tiling_key_radius.h 三份**相同**，
                  op_kernel/radius.cpp 已改（`3CFA6FDA…` → `AEBFF4AF…`）
```

### 4.3 `_prefire_check.py` 的 2 条 WARN 是**逐行比对的假阳性**（已核）

```
W B2 L1778: 新增 flag MTE3_V(0) —— 父包里没有，确认编号不冲突
W B2 L1779: 新增 flag MTE3_V(0) —— 父包里没有，确认编号不冲突
```

父包 `RadiusCellExact` 在 **L1670/L1671** 就是同一对 `SetFlag/WaitFlag<HardEvent::MTE3_V>(0)`，本包快路
照抄同一 idiom；`grep HardEvent` 全表里 `MTE3_V` 的另一处是 L2209/L2210（`RadiusSmallDirect` 之外的
整核收尾）。全部都是 **Set 紧跟 Wait、同一作用域内成对消费**，没有跨区复用的悬挂 flag ⇒ 编号 0 安全。

---

## 5. `ignSame` 的处理与风险（**这是本包最需要复核的一条**）

**决定：`a.ignSame != 0` 一律走父包原路。** 用户明确允许（「如 `ignSame == 1` 走原路也行」），同时硬性
要求「`ignSame == 0` 和 `ignSame == 1` 都 100% 正确」——本包按后者办：**不拿没真机验过的 API 去赌**。

理由：要剔除自身 `j == i`，只有两条路 ——
① 掩码 `And`/`Select`（`CompareScalar(..., CMPMODE::NE)` on `packed(3)` + `And<uint8_t>` 位掩码）：
   本仓**没有任何真机证据**这两个 API 在这台机器上可用；猜错 = 判题 WA，代价远大于一格收益；
② 按压实后的位置删一个 lane：必须先回读 `selv` 才能定 `calCount` ⇒ 又回到 V→S，等于白做。

⇒ **c4/c5 若命中 `ignSame == 1`，本包在这两格的收益恒等于 0**（本地 `c4-ignsame` / `c5-ignsame`
两个用例就是这条的实证：`fast == 0`、`orig == 80`）。但**正确性不受影响**：那两格走的是与父包
逐字节相同的 `RadiusCellExact`。

**已知/未知**：
- c5 的 `n ∈ [57344, 65536)` 远大于 `m ≈ 5.1e3` ⇒ 点集与查询集不可能是同一份 ⇒ `ignSame` 只能是 0
  或"被忽略"，**c5 收益大概率兑现**。
- c4 的 `m` 至今未测（AGENTS §0.3），`ignSame` 是否 1 **完全未知** ⇒ c4 收益在 **0 与预期值之间**。
  `build/research/specialize/REPORT.md` L207 只说了 case 2 的 `ignore_same_index` 未证，不许当"已证 0"。

---

## 6. 预期增益（全部 `[UNVERIFIED]`）与预登记判据

### 6.1 收益来源的算术（不是读数）

判题拓扑 `bn = 40`，c4：`nc = 80`、`ticket = cell*m/nc` 步长 200、每核窗 400 ⇒ **每核 2 组**；
c5：`nc = 40`、步长 100、窗 100 ⇒ **每核 1 组**。每组一条查询付一次 `RadiusCellExact` 的固定延迟。

本包按**每查询**删掉的串行操作（对照 §2.1 父包那 6 条）：

| 删掉的 | 单价（`AGENTS` §0.7 第 5 条的现行口径） | 数量 |
|---|---|---|
| `GatherMask` 出参 `selv/nh` 逼出的 2 道 `PIPE_ALL` | ≈1.04 cycle/道 | 2 / 查询 |
| `float last = ids.GetValue(wr-1)`（真 V→S，要排空向量管） | 量级最大的一项 | 1 / 查询 |
| 夹缝 `[wr, wr8)` 的 `SetValue` | UB 标量写 | ≤7 / 查询 |
| `u.counts` 的一读一写 | UB 标量（≈7.4 cycle/次） | 2 / 查询 |
| 组尾 `counts.GetValue` 的补 `-1` 循环 | UB 标量读 | `nq` / 组 |

**换来**的：每查询 4 条 64 lane 向量 op（`Mins`/`Adds`/`Muls`/`Adds`，`kk = 64` ⇒ 1 lane-op 的 1/64）
+ 每 8 条查询 3 条宽 `Cast`（≤512 lane）+ 2 次 `DataCopyPad`（与父包同形，不算新增）。

⇒ 方向明确（V→S 换向量），**量级无法在本机估**：`v1938` 的负结果证明这条链的瓶颈是"每查询固定延迟"
而不是 lane 数，所以删 V→S 是对的；但 `v1930` 在 µs 臂上做到同样的事只换来**可测但不大**的收益，
本包预期**同量级，不是数量级**。

### 6.2 预登记判据（**发炮前就写死，不许事后改**）

**硬门（任何一条不满足即判负、立刻回滚本包）**
1. 判题 **8/8 Pass**（任何 WA / RE / Compile Error 都不谈收益）。
2. 其余 6 格不许退化：c1/c7/c8 在 ±0.05 µs、c2 在 ±0.18 µs、c3/c6 在 ±1% 以内；
   **任何一个 ms 格退化 > 1% 即判负**（本包放在 ms 格的公共函数里，`v1938` 已演示过「臂内改动反噬臂外」）。

**收益判据（与**同夜重交**的 `v1930-us4-novs` 逐格比 µs，不比分数、不抄旧台账）**
3. c4 与 c5 **同时** ≥ 2% 改善（`t(c4) ≤ 0.98×` 且 `t(c5) ≤ 0.98×`）⇒ 机制兑现，可叠进下一发。
4. 只有一格 ≥ 2%、另一格在 ±1% 内 ⇒ 需**再发一次同码**确认（窗口漂移见 AGENTS §0.6 第 6 条：
   c2 同码可漂 18%）⇒ **不许单发判胜**。
5. 两格都在 ±1% 内 ⇒ 机制判**无收益**（不是"错"），按 §5 第 3 条记为负结果，不许再在 cells 臂
   花额度做同类改造。

**反证条件（出现即说明我的机制模型错了，必须在 `NOTES.md` 里改写结论）**
6. 若 c4 退化而 c5 改善：先怀疑 `ignSame`（§5）⇒ 用 `build/research/` 的办法去测 c4 的 `ignSame`；
7. 若两格都退化 > 1%：说明「每查询固定延迟」不是 `RadiusCellExact` 的实际瓶颈（`v1938` 的解读也
   要推翻），本包与 `v1938` 一起作废；
8. 若 c3/c6 退化：说明 cells 臂的公共函数被我的改动拖累 ⇒ 立即回滚（本包没碰 c6 的入口闸，c6 的
   `n < 8192` 让它根本不进 cells 臂，所以这条若成立说明还有别的耦合）。

### 6.3 `[UNVERIFIED]` 清单（本机没有 NPU，一条都不许写成"实测"）

| # | 未证事项 | 依据 | 反证条件 |
|---|---|---|---|
| 1 | **两格的秒数** | 本机无 NPU / CANN，`_devlab.py ping` 恒坏 | 真机读数一旦到手，以真机为准，本文所有 `[UNVERIFIED]` 段落一并改写 |
| 2 | 64 lane **浮点魔数链**（`Mins`→`Adds`→`Muls`→`Adds`）在 A2 上逐位精确 | 每一步都落在 float 精确整数区（`i+1 ≤ 65537 < 2^24`、`j ≤ 16777215 < 2^24`）；`Mins/Muls/Adds/Maxs` 在本文件里都有真机使用记录 | 若判题出现个别 `o0` 槽等于 `i±1` 或 `-1` 而 `o1` 有值 ⇒ 魔数链在真机上不是逐元素语义 |
| 3 | `Mins`/`Muls` 的 `contract` 参数语义与本地 shim 一致 | 本地 shim（`build/research/2dtile/shim2dt.h` L168–183）**逐元素**循环 `i < count`，无 32 B 圆整；父包在真机上用过 `Mins`（`RadiusCellGroup` 的 clamp 形式，`v839` 起 8/8） | 真机出现尾部 lane 脏写 ⇒ shim 与硬件语义有差 |
| 4 | `GatherMask` 的 `selv` 只作左值、永不读 | `v1930-us4-novs` 判题 **8/8 Pass**（sid `6b0ad07285ad43bbe05d75ff`），同一 idiom；本包与它唯一差别是 `calCount = used`（cells 臂）vs `nvu`（µs 臂） | 若真机出现空槽被写成点号 ⇒ `GatherMask` 会写满 `al` 个 lane，`Duplicate` 的 `-1` 预填被覆盖 |
| 5 | 行偏移 `hi*k*8` 在 `k % 8 == 0` 下必是 64 B 倍数 | 纯算术：`k = 8t ⇒ hi*8t*8 = 64*hi*t` 字节；`a.o0`/`a.o1` 的**基址** 32 B 对齐由 `fastOk` 检查 | 真机 `507035` vector core exception ⇒ 对齐模型理解错 |
| 6 | 判题 c4 的 `ignSame` 是否为 0 | **未知**（AGENTS §0.3：c4 的 `m` 都没测出来） | 若 c4 `ignSame == 1` ⇒ c4 收益恒 0，c5 收益不变 |
| 7 | 判题 c4/c5 的候选密度不会触发中途 flush | 格内候选 ≈ `n/nc`（c4 250 / c5 300~1638）< `u.packet = 2048`；且 `v1765` 的探针本身要求 `used > 2048` | 若真机 c4/c5 收益恰为 0 而无其他解释 ⇒ 先测 `mid`（本包 §4.1 的插桩就是为此准备的） |
| 8 | 本包「不加税」 | 新增 138 行全在 `!SMALL_US` 分支内，µs 四格由 `if constexpr` 编译期裁掉；`RadiusCellExact` 逐字节未动 | 若 c1/c2/c7/c8 出现 > 噪声的漂移 ⇒ 体积税/UB 移位（AGENTS §5 第 5 条） |

---

## 7. 陷阱备忘（给下一个接手的人）

1. **⚠️ `build/v1032_pc.py` 的 `cells-c4like-dense64` 用例名实不符**（AGENTS §4(d-2)）：它注释写
   "reproduce h=37"，实际 `half=4` 把 2 万点塞进 0.005 格点 ⇒ **`h ≫ k` 超稠密档**，而判题 c4/c5 是
   `h = 37 / k = 64`（稀疏），落在**相反区域**。本包已实测该用例 `mid > 0`（中途 flush）⇒ 它**根本不
   进快路**。**别拿它当"判题密度"的证据**；本包的 `test_v1942.py` 因此把 `half ∈ {400, 4}` 两档分开断言。
2. **`half` 不是"半径"，是格点生成器的半宽**（`ab2dt.cloud`：`rng.integers(-half, half+1) * 0.5`）
   ⇒ `half=400` 是 801³ 格点里的 2 万点（稀疏），`half=4` 是 17³ 格点里的 2 万点（超稠密，约 69 点/格位）。
3. **本地 shim 没有对齐规则、没有 kernel 类型语义、不实现"AICore 禁 unsigned↔浮点"**
   （`AGENTS` §4 第 7 条）⇒ 本地绿 ≠ 真机不炸。本包已用 `hygiene.py` 的第 3 项专门扫这条。
4. **逗号/下标笔误的代价**：第一版 `RadiusCellExactFast` 把 tie 缓冲下标写成全局 `q*kk`（可达
   `199*64 = 12736` ⇒ UB 越界写），本地直接 3 个核 `0xC0000005` 崩；改成组内 `qq*kk` 才对。
   ⇒ cells 臂的组内下标必须永远是 `qq`，不是 `q`。
5. **`o0` 与 `o1` 极容易写反**：本包的命名是 `u.i32tie` 存 **j**（→ `o1` 行）、`u.idtie` 存 **i**
   （→ `o0` 行），与父包 `RadiusCellExact` 的命名**相反**，靠组尾 3 条 `Cast` 补偿。
   ⇒ 改这里之前先看两端 `DataCopyPad` 的目的张量。

---

## 8. 复现命令（全部只读，不提交平台）

```powershell
cd D:\cann_gcc_2026_mfg
python -X utf8 -B build\_suite_vec.py        v1942-cells-novs          # 29 用例语义门
python -X utf8 -B build\_suite_cells.py      v1942-cells-novs          # 8 用例 cells 臂
python -X utf8 -B build\_suite_seg.py        v1942-cells-novs          # 13 用例分段臂
python -X utf8 -B build\v1032_pc.py          v1942-cells-novs 40       # cells 臂 · 判题拓扑
python -X utf8 -B build\v1942_cellsnovs\test_v1942.py                  # 本包 bn=40 机制门（插桩）
python -X utf8 -B build\v1942_cellsnovs\hygiene.py                     # 编码/换行/强转/体积
python -X utf8 -B build\_prefire_check.py ops\radius\v1942-cells-novs --parent=ops\radius\v1930-us4-novs
```

辅助脚本（诊断用，不是门禁）：`build/v1942_cellsnovs/diag.py`（单跑 `_suite_cells` 8 用例并逐列比对）、
`cmp_diag.py`（比对 `_diag/*.A.txt` 与 `.B.txt`）、`probe_why.py`（拆 `RadiusQueryCells` 的入口闸、
数 `RadiusCellRows`/`RadiusCellGroup` 的进入次数 —— §4.1 的 `mid` 结论就是它查出来的）、
`stat_out.py`（统计输出行的命中分布）。

---

## 9. 一句话结论

**这不是"又一发微优化"，而是把 `v1938` 那条负结果翻译成了动作**：`v1938` 证明了瓶颈在**每查询固定
延迟**，本包就把那串固定延迟（V→S ×1、`PIPE_ALL` ×2、`SetValue` ≤7、`counts` 读写、尾补循环）
**整段删掉**，换成 `v1930` 已在真机上验过的零 V→S 形态。收益量级 `[UNVERIFIED]`，正确性有 7 道门 +
`NEG` 变异列 + `bn=40` 插桩兜底；`ignSame == 1` 与超稠密档**明确回落**、收益为 0、风险为 0。
