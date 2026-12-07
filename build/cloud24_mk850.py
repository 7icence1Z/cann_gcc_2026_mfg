# -*- coding: utf-8 -*-
"""v850-cells-pair：把刚在 c6 上兑现 −7.8% 的同一套手法（行基址外提 + int64 成对取出）
搬到 **cells 臂**的 `RadiusCellExact` 写回兜底循环。

依据（静态 + 判题读数，都不是模型）：
  · `v784-utable32` 的 `RadiusCellExact` 写回循环里**本来就有**这两个手法：
    ```cpp
    const int64_t base = i * a.k;                     // 每行算一次
    auto ids2 = u.hits.ReinterpretCast<int64_t>();
    for (; j+1 < nhi && count+1 < a.k; j += 2) {
        const int64_t pr = ids2.GetValue((uint32_t)(j>>1));   // 一次 V→S 拿两个 id
        ...
    ```
  · `v799-dry` 重写 cells 臂时把它换成了 v810 现在的样子（L1582-1588）：
    每次命中 `ids.GetValue(j)` 单独取、且每次命中重算 `i*a.k`（一次 int64 乘）。
    **同一个丢失在 grid 臂上已被 `v847` 实测兑现 −33.0 µs（c6 −7.8%）**（sid `6b05de9d85ad43bbe0ad6611`）。
  · 为什么这条兜底循环在 c4/c5 上是热的：它只在 `count>0 || nh<k || k>256` 时走
    （上面那条「整行 DMA」快路要求 `count==0 && nh>=k`）。单 packet 时 `count` 每行从 0 起，
    所以 **只有「本格候选数 ≥ k」的行才走快路**；`v842` 已实测 c5 每格候选密度 <12.5% ⇒ 大量行 `nh<k` ⇒ 走兜底。

血统 `v848-clamp-gridpair`（= clamp + gridpair 的合包），本包只加这一处机制 ⇒ 读数与 v848 的 c4/c5
逐格相减就是本机制的价值。

等价性：`u.hits` 是 int32 存位、`u.hits.ReinterpretCast<int64_t>()` 读相邻两个 int32（`u.hits` 在 136 KB，
8 B 对齐）；`RadiusBitsToFloat(低32/高32)` 与 `ids.GetValue(j)` 的位模式完全相同（`v784` 真机 8/8 跑过这一版）。
`base = i*a.k` 只是把同一个表达式提出循环。
"""
import hashlib
import pathlib
import shutil

NAME = "v850-cells-pair"
SRC = "v848-clamp-gridpair"

OLD = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }"""

NEW = """        // ===== [v850 · 本包唯一机制变量] 兜底写回改成 v784 的写法：行基址外提 + int64 成对取出 =====
        //   原写法每次命中重算 `i*a.k`（一次 int64 乘）、每次 `ids.GetValue(j)` 只取一个 id。
        //   同一处丢失在 grid 臂上由 `v847` 实测兑现 c6 −33.0 µs（−7.8%）。
        //   等价性：`u.hits` 是 int32 存位；按 int64 读相邻两个、再用 `RadiusBitsToFloat` 还原，
        //   位模式与 `ids.GetValue(j)` 完全相同（v784 真机跑过同一版，8/8 Pass）。
        const int64_t cbase = i * a.k;
        auto ids2 = u.hits.ReinterpretCast<int64_t>();
        const int nhi = (int)nh;
        int j = 0;
        for (; j + 1 < nhi && count + 1 < a.k; j += 2) {
            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));
            int id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));
            if (!(id < 0) && !(a.ignSame && id == i)) {
                a.o0[cbase+count] = i; a.o1[cbase+count] = id; ++count;
            }
            id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr >> 32));
            if (!(id < 0) && !(a.ignSame && id == i)) {
                a.o0[cbase+count] = i; a.o1[cbase+count] = id; ++count;
            }
        }
        for (; j < nhi && count < a.k; ++j) {
            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));
            int id = (j & 1) ? (int)RadiusBitsToFloat((uint32_t)(((uint64_t)pr) >> 32))
                             : (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));
            if (id < 0 || (a.ignSame && id == i)) { continue; }
            a.o0[cbase+count] = i;
            a.o1[cbase+count] = id;
            ++count;
        }"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**把 c6 上刚兑现 −7.8% 的同一手法搬到 cells 臂的写回兜底循环：行基址外提 + int64 成对取出。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk850.py`

## 唯一变量

`RadiusCellExact` 的**写回兜底循环**（v810 L1582-1588）：每次命中 `ids.GetValue(j)` 单独取 → 改成
`u.hits.ReinterpretCast<int64_t>()` 一次取两个（`RadiusBitsToFloat` 拆高低 32 位）；并把
`i*a.k` 提成 `const int64_t cbase`。

## 为什么不是已封方向

1. 不是「写回族」（`v378/v604/v606/v649/v650/v743/v799/v814/v817/v835/v838` 那 12 连负/中性）。
   那些改的是**落盘方式**（批量 DMA、预填、去干跑）。本包**一行落盘代码都没动**（还是逐槽 `a.o0[...] = i`），
   只改**取值方式**（V→S 次数减半 + 去掉每次命中的 int64 乘）。
2. **同一处丢失在 grid 臂上已被实测兑现**：`v847-gridpair`（sid `6b05de9d85ad43bbe0ad6611`）
   恢复的正是这两件事，读数是 **c6 423.958 → 390.925（−33.0 µs，−7.8%）**，8/8 Pass、prec 全 1。
   本包是把它搬到另一条臂上——**不是新猜想，是已验证机制的跨路径搬运**。
3. 静态证据：`v784-utable32` 的 `RadiusCellExact` 本来就有这两行，`v799-dry` 重写时丢的（逐字对照见上）。

## 为什么这条兜底循环在 c4/c5 上是热的

写回有两条路：上面的「整行两次 DMA」快路要求 `count==0 && (int)nh >= (int)a.k && a.k<=256`。
单 packet 时 `count` 每行从 0 起 ⇒ **只有「本格候选数 ≥ k」的行才走快路**。
`v842` 已实测 **c5 每格候选命中密度 < 12.5%** ⇒ 大量行 `nh < k` ⇒ 走兜底 ⇒ 本包打在热点上。

## 预期与预登记判据（`[UNVERIFIED]`）

- 预期：c4 / c5 各 **−1%~−4%**（同一手法在 grid 臂值 −7.8%，但那边每查询命中 ~32 个且无快路，
  这里一半以上的行有快路 ⇒ 摊薄）；c6 不受影响（走 grid 臂，本包相对 v848 一字未动）。
- **兑现**：`c4 ≤ v848 − 8 µs` ∧ `c5 ≤ v848 − 4 µs` ∧ 8/8 Pass、prec 全 1。
- **作废**：c4/c5 任一 ≥ v848 + 5 µs（说明兜底循环不是热点，cells 臂到此彻底到底）。
- 预期均分增益仅 **+0.05~+0.15**（低于 `AGENTS.md` §0.6 的 +0.5 闸门，本次是**按用户「30 min 一发」的过夜令照发**，
  记在这里以备复核）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS（纯等价改写：同序、同值、同哨兵处理）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
