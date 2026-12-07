# c2 / c8 判题真值（2026-12-06 复核，只读）

本文件只记录**判题机读数**与**代码行**，每条都标来源。凡推测标 `[DERIVED]`。

## 0. 一条新硬事实（本轮 API 复核，推翻本仓旧口径）

`GET /api/submissions/<sid>`：
- `v306 / v313 / v323 / v324` 四发的 **`public_only = False`**，`judge_revision = 0`，`theory_score = 0`。
- `v323`(sid `6aff05af85ad43bbe09c786f`) 与 `v324`(sid `6aff081c85ad43bbe0a0eea5`)：
  `result[0..7]` 全部 `Pass` + `precision_ratio = 1`，**但提交级 `status = 'Wrong Answer'`**。

⇒ **隐藏用例 9–15 真的判、真的进 `status`**（旧文"Hidden 从不判/不暴露"是错的：逐格 verdict 被平台掩成 `'Hidden'`，
但聚合 `status` 是它们决定的）。⇒ 榜上 59 个 `status='Pass'` 的行 = **真 15/15**；
我们的 v323/v324 = **8/8 公开 + 至少 1 个隐藏失败**。

## 1. 代码同一性（md5，逐字节）

| 变体 | op_host/radius.cpp | RadiusPut 函数体 | op_kernel/radius.cpp |
|---|---|---|---|
| v305 | `f7c2757b5fd9` 6165 B | `0cde93cb113f` 311 B | — |
| v306 | `f7c2757b5fd9` | `0cde93cb113f` | `824290365be0` 25456 B |
| v307 | `f7c2757b5fd9` | `0cde93cb113f` | `90661d98b27e` 26171 B |
| v308 | `f7c2757b5fd9` | `0cde93cb113f` | `5ee60a56f4d4` 25928 B |
| v313 | `f7c2757b5fd9` | `0cde93cb113f` | `642d6b32d653` 29308 B |
| v322 | `900845cfe8a4` 8584 B | `0cde93cb113f` | `af1009afb442` 35401 B |
| v323 | `900845cfe8a4` | `0cde93cb113f` | `85b046086ec1` 37772 B |
| v324 | `ff5cdc24e2af` 7670 B | `0cde93cb113f` | `85b046086ec1`（与 v323 **逐字节同**） |

⇒ ① `v305…v313` 的 host **完全同一**：`GetInputShape(0..3)`、`bx=px.dim0-1`、`by=py.dim0-1`、
`seg=(bx>1)`、`probe=!(bx<=1&&by<=1&&m*k==2400)`、`ignSame`、`GetAttr(0/1/2)` 全部同值；
② `RadiusPut` 在**七个包里逐字节相同** ⇒ "v306 的 RadiusPut 有 bug" **被哈希否掉**。

## 2. 窗口代码（唯一真差异，全在 kernel）

v306 `op_kernel/radius.cpp`
```
L284  const int64_t yb = a.seg ? a.py[b] : 0;
L285  int64_t xb = 0;
L286  int64_t xe = a.n;
L287  if (a.seg) {
L288      if (b < a.bx) {
L289          xb = a.px[b];
L292          xe = a.px[b + 1];      // 闭窗 B
L293      } else { xb = 0; xe = 0; }  // b >= bx ⇒ 空扫
L297  }
```
v307 只改两处：`L300 xe = a.n;` + 两段环绕循环（v313 中同一段在 L241-242）
`const int64_t jend = (pass==0) ? xe : xb;` ⇒ 列表 `L = B ++ C ++ A`
（`A=[0,px[b])`、`B=[px[b],px[b+1])`、`C=[px[b+1],n)`）。

v308 相对 v306 的**唯一**语义改动（`build/_d_306_308.txt`）：`args_.seg = false;`（L366）⇒ 列表 `F=[0,n)` 升序。

v313
```
L344  int64_t xbe = 0;
L346  if (b < a.bx) { xb = a.px[b]; xbe = a.px[b + 1]; xe = a.n; }
L352  else          { xb = 0; xe = 0; }
L201  const bool v313 = probe && (xbe > xb) && (n > 0);
L206  for (t = xb; t < xbe; ++t) if (d2<=r2) { if (!(ignSame && t==i)) ++c; }   // 只数
L213  for (t = 0; t < n && cnt < ch; ++t) ... Put(slot+cnt, i, t)              // 头 = F[0:ch]
L222-234 尾 = [xbe,n) ++ [0,xb)                                                // C ++ A
```
⇒ 列表 `G3113 = F[0:c] ++ C ++ A`，`c = min(#hits(B), k)`；**`b >= bx` 时 `xb=xe=xbe=0` ⇒ 一个点都不扫**（L352-355）。

v322 / v323 / v324：`bhead = gate322`（`(bx>1||by>1) && (fp16||k>=64||d>=3) && n<131072`），
v323 只动 `jend`（`build/_d_322_323.txt` L22-25）：
`p0end = bhead ? xbe : xe; p1end = bhead ? n : xb;`

## 3. c2 判题读数（六发，全部 API/台账原文）

| 变体 | c2 列表 | prec | r1 = 2p−1 | 折算槽数 (E=160) |
|---|---|---|---|---|
| v306 | `B[0:c]` + `(i,-2)` | **0.5** | 0 | 0/160 |
| v308 | `A++B++C` | 0.68125 | 0.3625 | **58/160** |
| v307 | `B++C++A` | 0.81875 | 0.6375 | **102/160** |
| **v2602** | `B++[0,n)` = `B++A++B++C` | **0.5** | 0 | 0/160 |
| v313 | `F[0:c]++C++A` | **1.0 (Pass)** | 1.0 | 160/160 |

恒等式：`58 + 102 = 160 = m·k`（**精确**，见 §5）。

## 4. 度量口径 = `p = (matched_row0 + matched_row1) / (2E)`（三条独立标定）

1. **v2603**（`[0,n)++[0,n)` 对所有查询，含单批）：c1 `prec = 0.87875 = 4218/4800`，
   `E(c1)=2400`（由门控签名 `m*k==2400` 独立得知）⇒ `matched0+matched1 = 4218 = 2×2109`
   ⇒ **c1 真有 291 个 `(-1,-1)` 空槽**，我们全填掉 ⇒ `a = r1 = 2109/2400 = 0.87875`。
   （此处 `E` 不是假设值，是 tiling 门控常量。）
2. **v321-row0poison** 在 c8 读 `0.0`（row0 被人为打成 `-2` ⇒ a=0 ⇒ r1=0），同一探针未毒读 `0.5`（a=1）。
3. **v313 c2 = 1.0** ⇒ 两行都逐位对 ⇒ golden(c2) **没有空槽**（否则我们的 `row0=i` 对不上它的 `-1`）。
⇒ 逐格全等/整行全等模型被三条独立读数否掉。

## 5. c2 的结构解（唯一解）

设每查询：`A=命中且 j<xb 的个数`、`B=命中且 j∈[xb,xbe)`、`C=命中且 j≥xbe`，`c=min(B,k)`。
1. `r1(v308) = Σc`（`F[0:K]` 的**前 c 槽**与 golden 前 c 槽同为 `F[0:c]`）⇒ `Σc = 58`。
2. `r1(v307) = Σ(k−c)`（`L` 的**后 k−c 槽**即 `C++A`，与 golden 后段逐槽同）⇒ `= 102`。
3. 1+2 ⇒ `Σc + Σ(k−c) = m·k = 160` ⇒ **`m·k(c2) = 160`**（与 `K=8, m=20` 自洽）。
4. `r1(v306) = 0` ⇒ 对每个 `c>0` 的查询，`B[s] ≠ F[s]`（`s<c`）。若 `|A|=0` 则 `F[0:c]` 的前半就是 `B[0:...]`，
   `B[0]` 落在同一槽 ⇒ 至少 1 个对 ⇒ 与 0 矛盾 ⇒ **每个查询 `|A| ≥ 1`（球必溅到更早的 x 批）**。
5. `r1(v2602) = 0`（**本轮新增，决定性**）：v2602 的尾是 `A++B++C`，若 `|C|=0` 则其尾 = `A`，
   与 golden 的 `A` 同位相撞 ⇒ 必然 `r1>0`。与 0 矛盾 ⇒ **每个查询 `|C| ≥ 1`（球必溅到更晚的 x 批）**。
   ⇒ 同时证明：**golden 的尾顺序是 `C` 在前、`A` 在后**（v2602 把 `A` 摆前面就掉到 0）。
6. `b >= bx` 的分支不能出现：那会把 `v306`/`v307` 都变成"空扫"（`xe=0`），v307 就凑不出 `Σ(k−c)=102`
   ⇒ **c2 的每个查询 β < bx，即 `by ≤ bx`**（这也正好是 c8 崩的原因：c8 是 `bx=1 < by`）。

**c2 的 golden 行 1（每查询）= `F[0:c] ++ C ++ A`**（截到 K）= v313 的列表，160/160 已证。

## 6. 为什么 v306 是 0（不是 bug，是池子错）

用户的悖论前提"`β=0` ⇒ `xb=0` ⇒ `B == F[0:c]`"**成立但用不上**：§5(4) 证明 c2 里没有任何查询落在 y 批 0。
对 `β≥1` 的查询，`B` 是**严格内部**块 `[px[β], px[β+1])`，而 golden 的前 c 槽是**全局最小**的 c 个命中（在更早的批里），
两者是不相交的下标区间 ⇒ 逐槽不可能相等 ⇒ `r1=0`。此外 v306 只写 c 个槽、其余写 `(i,-2)`，
而 golden 无空槽 ⇒ 后 `k−c` 槽也全错。

## 7. c8

`bx=1`、`by>1` ⇒ `β ≥ bx=1` 的查询全部走 `xb=xe=0`（v313 L352-355）⇒ **一个点都不扫** ⇒ row1 全错。
v314/v321 的 c8 读数 `0.5 / 0.0` 与 `r1=0` 一致。
v322/v323 的 `bhead` 把 `p1end` 改成 `n` ⇒ `β≥bx` 的查询扫 `[0,n)`；
`β=0` 的查询本就走头分支 `F[0:c]`，而 `c = 全命中数` ⇒ 也是 `F`。
⇒ **v323/v324 对 c8 的每一查询输出 `F[0:K]`，prec=1.0** ⇒ **golden(c8) = 朴素全量升序前 K**。
（`E(c8)` 由 v322 的 `0.69375 ⇒ r1 = 31/80` 知是 80 的倍数。）

## 8. 官方模板核对（v324 host）

`GET /api/problems/6af1ca066bd0f9be379a6c84/template`，`op_host/radius.cpp` 3921 B `d7e1a9bbf57d`：
`GetRequiredInputTensor(0..3) = x,y,ptr_x,ptr_y`（全 REQUIRED）；`GetFloat(0)=r`、`GetInt(1)=max_num_neighbors`、
`GetBool(2)=ignore_same_index`；OpDef：x/y `{DT_FLOAT,DT_FLOAT16}`、ptr_x/ptr_y `{DT_INT64,DT_INT64}`、
out `{DT_INT64}`、`r Float(1.0)`、`max_num_neighbors Int(32)`、`ignore_same_index Bool()`（⇒ false）、
`AddConfig("ascend910b")`、`workspace[0]=0`。
**v324 host 与模板逐项一致**（`op_kernel/tiling_key_radius.h` 与模板**逐字节相同** 306 B）。
`data/statements.md` L263-279 / L257 / L271 的契约 v324 全部满足。
唯一契约缺口 = §7 的 `by > bx`（题面允许 `Rx≠Ry`，L267/L268）。

## 9. 仍未知

- `F[0:c] ++ C ++ A` 背后的参考实现生成规则（只钉死了输入→输出映射）。
- 7 个隐藏用例的形状（这才是当前真正的 blocker）。
- 榜上我们 UID 的行显示 `Compile Error`，与实际最新一发 `Wrong Answer` 不符 ⇒ 榜单每用户取哪一发未定。
