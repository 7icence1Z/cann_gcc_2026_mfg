# v466-tabvec —— 字节偏移表改成**向量造表**（`CreateVecIndex` + `Muls`，槽位搬到 `ubEnd` 之后）

> ⚠️ **别跑完 `build/mk466.py` 就忘了重写本文**：那个生成器会 `rmtree` + `copytree` 整个包
> ⇒ **本文件会被 v464 的 `NOTES.md` 覆盖**。脚本只生成 `radius.cpp`。
>
> 血统：`ops/radius/v464-burstgrid`（当前最好的一发，**均分 22.82**，8/8 Pass，内核 md5 `CF49929E86115BD354184C9C9BB9656B`，83 309 B）。
> 本包内核 md5 **`919E1E815C0D3B8EAD994A0D5AFC6C9D`**，**84 203 B**（+894 B）。
> 本地语义门：`python -X utf8 -B build\_suite_vec.py v466-tabvec` ⇒ **29/29 PASS**。

## §1 唯一变量

`RadiusGridScan` 里**字节偏移表 `ix[e] = e*(DD*4)`** 的造法：

| | v464（血统） | v466（本包） |
|---|---|---|
| 造表 | `ntab/2` 次标量 `ix64.SetValue(k, (hi<<32)\|lo)`（v429 的 64 位并写）| `CreateVecIndex(tw,0,nb8)` + `Muls(iw,tw,DD*4,nb8)` **两条向量指令** |
| 表槽 | `oIXB`（`ubEnd` 之前，`NB*4` B）| **`oIX2`（`wEnd` 之后新开 8 KB，64 B 对齐）**，旧槽 `oIXB` 保留但无消费者 |

## §2 为什么现在敢做（第 157/159/160 炮三次 RE 之后）

那三次 RE 的共同点是**位置**（`oIXB` 及其邻槽），不是原语。新证据：

- **第 219 炮（v465）在同一个模板函数 `RadiusGridScan` 里，用 `Muls(LocalTensor<int32_t>, LocalTensor<int32_t>, int32_t, int32_t)`
  写 `ubEnd` 之后的新槽，8/8 Pass**（c3 的 K=64 也走到那条路径）⇒ 原语与管道都对，**「位置有毒」是唯一还没被换掉的变量**（AGENTS §158 第 1 条的原话：*API 可用、位置有罪*）。
- `CreateVecIndex(dst, (int32_t)0, (int32_t)n)` 的真机 8/8 证据在 v344/v326 的向量臂（AGENTS 明确记载）。
- 本包把表**整体搬到 `ubEnd` 之后**（与 v465 预铺缓冲同一性质的位置），旧槽一个字节不动 ⇒ 其余槽地址逐字节不变。

## §3 账单（`[UNVERIFIED]`，按每核 `ntab/2` 次 `SetValue`、单次 5.3 ns 反解）

| 格 | `ntab = min(n,NB)` | 省掉的标量写 | 预期 Δµs | 逐格分增益 |
|---|---|---|---|---|
| c3 | 2048 | 1024 次 ≈ 5.4 µs | **−5** | 33.9 → 39.2（**+0.31 均分**）|
| c1 | 1024 | 512 次 ≈ 2.7 µs | **−2.7** | 27.8 → 31.0（+0.40 均分）|
| c7 | 1024 | 512 次 ≈ 2.7 µs | **−2.7** | 27.2 → 30.1（+0.36 均分）|
| c4/c5/c6 | 2048 | 1024 次 ≈ 5.4 µs | −5（ms 格上无意义）| ≈0 |
| c2/c8 | 不走 `RadiusGridScan` | — | 0 | 0 |

⇒ 预期均分 **+0.6 ~ +1.0**。反证条件：若 c3 < −2 µs 且 c1/c7 不动 ⇒ 造表本来就被扫描重叠掉了
（与 v465 的结论同源），这条线也关闭。

## §4 风险与失败模式

1. **RE（case 1 即崩）**：若「位置」不是真病、原语本身在 `RadiusGridScan` 里仍不可用 ⇒ 整炮作废、拿不到任何时间。
   概率评估 ≈ 30%（v465 的 8/8 Pass 把原语洗清了一半；剩下的是 `CreateVecIndex` 在这个位置）。
2. **`CreateVecIndex` 的计数类型**：`(int32_t)nb8`；`nb8` 是 `ntab` 向上取 8 的倍数（int32 的 32 B 对齐要求）。
   多造的尾项是更大的偏移，消费者只读下标 `< ntab` ⇒ 无影响。
3. **WA**：若表值算错（如 `DD*4` 与扫描用的 `st` 不一致）⇒ 立刻可判；本地 29 例已逐字节对拍（含 D=2/3、fp16、n=256..16385）。

## §5 发射与读数

**第 220 炮：Runtime Error，用例 1 即崩，其余 7 格 Skipped，零时间信息。**

⇒ **造表这条线第 4 次判负，正式关闭**（第 157 炮 int32 `Muls`、第 159 炮 `Cast`、第 160 炮 `ArithProgression`、
本炮 `CreateVecIndex`+`Muls` @ 新槽）。四次都是 case 1 即崩，位置换了（`oIXB` → `wEnd` 之后的新 64 B 对齐槽）仍然崩
⇒ **「位置有毒」这个解释被本炮否掉**；`RadiusGridScan` 里**大计数（≥1024）的 int32 向量原语**不可用，
而 v465 的 `Muls` 计数只有 `2*kk ≤ 128` ⇒ 更可能是**计数规模**或 `CreateVecIndex` 本身。

**没有第二次机会**：剩下的两个候选（只留 `Muls`、只留 `CreateVecIndex`）都需要一个 ramp 来源，
而 ramp 的所有已知来源（`CreateVecIndex`/`ArithProgression`/`Cast(float ramp)`/`GatherMask`）都已被 RE，
**无法再用一发把它们分开**；即便分开也没有替代路径可用。⇒ 表保持 v429 的 `ntab/2` 次 int64 并写。

**顺带（这条比本包值钱）**：`ubEnd`/`wEnd` 之后追加 16 KB 槽**不影响其它格**（本炮的 RE 发生在造表处，
其余 7 格根本没跑；v465 同样是"追加槽"但 8/8 Pass）⇒ 追加槽位本身是安全的，**不是**体积/布局问题。

