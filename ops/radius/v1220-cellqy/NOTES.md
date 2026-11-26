# v1220-cellqy —— cells 臂"查询坐标一次读"（前导 GM 标量读归零）

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v940-c2vec`（内核 md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B） |
| 本包内核 | `op_host/radius.cpp` / `op_kernel/radius.cpp` 见下；内核 md5 `2430004EF32B60DAE4F6C9470F09516C`，135 920 B |
| 唯一变量 | `op_kernel/radius.cpp` 两处（下面 §1 逐行给出），只动 **cells 臂**的"查询坐标从哪来" |
| sid | **未发** |
| 差分 | `+26 / −3` 行（`build\_prefire_check.py` 口径：新增/改动 26 行） |

---

## 0. 一句话

`RadiusCellRows` **已经**把这个格里的查询点用 `DataCopy`+`Cast`+`Gather` 搬进 UB 了；
而 `RadiusCellGroup` 的前导**又把同一批点用 `RadiusLoadPoint` 逐查询回 GM 标量读一遍**（D=3 时 3 次/查询）。
本包在分类时把坐标顺手留在 `u.ys` 里，前导直接读 UB ⇒ 每核少 `3 × size` 次 GM 标量读。

## 1. 唯一变量（具体到文件与行）

### 1.1 写入侧：`RadiusCellRows` 分类循环（v940 L1521）

```cpp
// v940
for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }

// v1220
for (int j=0; j<(int)count; ++j) {
    int jj = (int)(u.hits.GetValue(j)/(4*DD));
    if (found < 512) {
        for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+found, u.plane(d).GetValue(jj)); }
    }
    u.rows.SetValue(found++, st + jj);
}
```

### 1.2 读取侧：`RadiusCellGroup` 前导（v940 L1621–1623）

```cpp
// v940
float p[3];
RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);

// v1220
float p[3]={};
if (first) {
    RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
} else {
    for (int d=0; d<DD; ++d) { p[d] = u.ys.GetValue(d*512+q); }
}
```

`u.ys.SetValue(d*512+q,p[d])`、`lo/hi` 计算、`u.counts.SetValue(q,0)` **一字未动**
（`first==0` 时那 3 个 `u.ys.SetValue` 是写入同一个值 ⇒ 幂等）。

**UB 零新增**：`u.ys` 是 v730 就有的 `LocalTensor<float>(VECCALC, 170*1024, 3*512)`，
`static_assert(170*1024+6144+512*4 <= 192512)` 不动，UB 末端一字节不变。

## 2. 为什么等价（不是"应该等价"）

三条，都可逐条查：

1. **值逐位相同。** `u.plane(d)[jj]` 是 `RadiusCellLoad` 对 `a.y[epoch+st+jj]` 的 `d` 坐标：
   - fp32：`DataCopy` 整段 → `Gather(u.plane(d),u.raw,u.stride,4d,bulk)` 是**纯搬运**；`j>=bulk` 的尾巴走
     `RadiusLoadPoint`+`SetValue` ⇒ 与 `RadiusLoadPoint` 直读**同一个 GM 的同一个 float**。
   - fp16：`DataCopy`+`Cast(CAST_NONE)` vs `RadiusHalf2Float`（L103–104 自注：已对 `0x0000~0xFFFF`
     全部 65536 个输入与 numpy `float16→float32` 逐位对拍一致）。fp16→fp32 本身无舍入。
   - 非有限值（inf/NaN）：两条路都进 `lo/hi` 的 `?:0.0f` 分支（判据 `>=-3.4e38f && <=3.4e38f` 对 NaN 为假）；
     `u.ys` 里存的 NaN 载荷纵有差别，`Adds` 后仍是 NaN ⇒ `NaN <= r2` 为假 ⇒ 不入候选池 ⇒ 输出不变。
2. **索引对得上。** 分类循环与 `u.rows` 用的是**同一个计数器** `found`；`RadiusCellGroup` 的
   `first==0` 块里 `q` 从 0 起、`nq = min(512,size)`（L1760–1762 的 `for (first=0; first<size; first+=512)`）
   ⇒ `u.ys[d*512+q]` 正好是 `u.rows[0+q]` 那条查询。
3. **fail-closed。** `u.ys` 只有 512 个槽：写入侧 `found < 512`，读取侧只在 `first == 0` 生效。
   只要某格查询数 `size > 512`，第 2 块起（`first=512,1024,…`）**原样走 GM 老路**。
   ⇒ 新路**只可能少读 GM，不可能读错点**；最坏情形 = 与 v940 完全相同。

## 3. 为什么不是已封方向

- **不是"写回"**（`FACTS.md` §12.8.3 关闭的是标量 GM **存**：v835 −2.7% = 窗口）。本包一个 GM 存都没动。
- **不是"造表向量化"**（§0.5 第 1 条）。`stridePairs` / `serial` / `Adds` 全未动。
- **不是"尾槽回填"**（那是 `v1260-celltaildma` 的活，L1682–1685）。本包一个字没碰。
- **不是"屏障/流水"**（§0.5 第 3 条）：一条 `PipeBarrier` 都没加、没删。
- 本包动的是 `FACTS.md` §12.11(4) 点名的**唯一没被量过的那一项**——"每格前导的查询点标量 GM 读
  （c4 约 650 次/核，估 8~17%）"。那里只**估**过，**从没有人拆过**。

## 4. 预期增益（[UNVERIFIED]，本机无 NPU）

`[ARITH]` 每核 c5（m=5148、nc=40 ⇒ 1 格/核、`size≈129`）：

| 项 | 式 | cycle/核 |
|---|---|---|
| 省掉 | `129 × DD(3) × 280`（GM 标量读，`FACTS.md` §22.2） | −108 360 |
| 省掉 | `129 × 1 × 8.5`（顺带省掉 `u.rows.GetValue`） | −1 097 |
| 加上 | `129 × 3 × 8.5`（`u.plane(d).GetValue`） | +3 290 |
| **净** | | **≈ −106 000（−22.1%）** |

⇒ 266.638 µs → **≈ 208 µs**（`t/tbest` 3.96× → 3.09×，单格 22.76 → 26.4 分，均分 **+0.46**）。
若每核 GM 标量读的真实单价是 150 而不是 280（§12.11(4) 的 8~17% 估法反推出的就是 70~154）⇒
净 ≈ −55 000（−11.5%）⇒ ≈ 236 µs，均分 +0.22。

**符号不依赖单价大小**：只要"GM 标量读 > UB 标量读"（280 vs 8.5，甚至 20 vs 8.5），本包就不会更慢。

## 5. 预登记判据（发炮后照这个读，不许事后改）

| 读数 | 判定 |
|---|---|
| c5 ≤ 245 µs | 机制**成立**（≥ −8%，超出窗口噪声，且只有一条解释） |
| 245 < c5 ≤ 258 µs | 成立但单价按 150 档 ⇒ 记 −4%~−8%，本包价值减半，仍**不撤** |
| c5 > 258 µs | **证伪**（−3% 以内）：说明前导 GM 读不是成本项 ⇒ §12.11(4) 那一行必须从"8~17%"改成"≈0"，本线关闭 |
| c4 > 660 µs（v940 读 655.4） | 反向税：`RadiusCellRows` 多出的 `plane.GetValue` 对 nc=80 是 2 倍次数 ⇒ 若 c4 变慢，说明"UB 标量读"单价被我低估 |
| c1/c2/c7/c8 任一超噪声（c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05） | 反向税（代码体积/寄存器）⇒ 本包不许发，先查 `prefire` 的 26 行是否可以缩 |

## 6. 本地 7 门（**只证语义，不证性能**）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -B build\_suite_vec.py v1220-cellqy` | **RESULT: PASS**（29/29） |
| 2 | `python -B build\_suite_cells.py v1220-cellqy` | **RESULT: PASS**（8/8） |
| 3 | `python -B build\_suite_seg.py v1220-cellqy` | **RESULT: PASS**（13/13） |
| 4 | `python -X utf8 -B build\_golden_cmp.py v940-c2vec v1220-cellqy` | **RESULT: PASS**（8/8 **逐字节相同**，含 `cells-c5like-f16-k64` 1 978 188 B） |
| 5 | `python -X utf8 -B build\_prefire_check.py --parent=ops\radius\v940-c2vec ops\radius\v1220-cellqy` | **PASS（可发）** 0 err / 0 warn |
| 6 | `python -X utf8 -B build\hostwin\host_syntax_check.py ops\radius\v1220-cellqy` | **HOST SYNTAX PASS**（3 条 warning 与父包逐字相同；"B 态检查跳过"父包同样跳过） |
| 7 | `python -X utf8 -B build\v1032_pc.py v1220-cellqy 40` | **RESULT: PASS**（bn=40，8/8） |

文件体检：`CRLF=0`、控制字符 `0`、内核 135 920 B（< 390 KB）、包内 4 个源文件 + 本 NOTES。

## 7. 覆盖率（AGENTS §9 红线 ⑳：五门全跑 `bn=1`，对"每核"类分支零覆盖）

自建脚本 `build/cb01/c5x/cov_bn40.py`（**不是常设门禁，不进台账**），
用 numpy 独立复刻 `RadiusQueryCells` 的分区（32 样本 → lo/hi → cuts → `freq/peak` → `bin` → `ticket`/`qs`），
不编译内核：

- 本地 8 个 cells 用例**全部**进 cells 臂（`armWorth` 全 > 0），`Σsize == m` **8/8 OK**；
- **`bn=40` 每核 `ok=1` 计数：8/8 用例都是 40/40**（`ok=1` ⟺ 该核负责的每格 `size<=512`）；
- **前导缓存行占比：8/8 用例都是 100.0%**（如 `cells-c5like-f16-k64`：nc=40、`bn=40` ⇒ **1 格/核**，
  `size ∈ [94,165]`，全部 ≤ 512）。
- nc=80 的 c4 档是 **2 格/核**（`size` 各 ~50~190）⇒ 本包对 c4 的收益是**同样 100% 覆盖**，但 GM 读总数只省 1 倍
  （因为 c4 的前导本来就只读 1 遍，D=2 ⇒ 每次 2 个读）。

⚠️ 判题机 c5 的真实 `m ≈ 5148` ⇒ `m/nc = 128.7`，`size` 应落在 120~140，**远小于 512** ⇒ 新分支必跑。
唯一会让它退回的点是"判题数据的 y 分布比本地 fixture 更歪（某格 > 512 条查询）"——按 §12.11 的
c4 `~650 rows/core` 与 nc=80 反推，判题数据的分格是均衡的，不预期发生。

## 8. 不解决哪几格（诚实边界）

- **c4（nc=80 档）**：同代码同收益方向，但 `size` 只有 ~75、D=2 ⇒ 每核省 `2×150` 次 GM 读，
  约为 c5 的 1/4 绝对值 ⇒ 对 c4 的 µs 影响远小于 1%，**不可能**把它从 6.85× 拉到 2.5×。
- **c6 / c1 / c2 / c3 / c7 / c8**：不进 cells 臂（`armWorth` / `m<512` / `m>65536` / 多批）⇒ **一点不改**。
- 本包**不碰**精确复核段（占 45%~55%）与格内 slab 循环（31%~41%）。
  那两段要动只能靠 `build/cb01/c5x/REPORT.md` §4 说的机制，不是本包。
