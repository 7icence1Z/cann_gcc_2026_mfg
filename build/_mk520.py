# -*- coding: utf-8 -*-
"""生成 v520-tab2x：把建表再算一遍写进**空槽 oIX**（无消费者）。

唯一变量 = 每核多一遍 `ntab/2` 次 64 位 SetValue。
语义零漂移（死槽），因此一定是 Pass ⇒ 用来给"建表在每核固定开销里值多少 µs"定价。
对 `NRC_GM_PLANE=1` 的实体化，整段被 #if 编掉 ⇒ 变异格上是精确 no-op（读数会直接显示）。
"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v520-tab2x")
KER = os.path.join(DST, "op_kernel", "radius.cpp")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

s = io.open(KER, encoding="utf-8").read()
n0 = len(s)

# ---- ① 死槽张量声明（与 ix64 同形，落在空槽 oIX 上，零布局变化） ----
old = ("    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));"
       "  // [v429] 同址 64 位视图：一次写两个相邻表项")
new = old + ("\n    // [v520-tab2x] 仪器死槽：同一张表再算一遍写进**空槽 oIX**（v427 之后已无消费者）\n"
             "    //   ⇒ 唯一变量 = 多一遍 ntab/2 次 64 位 SetValue，语义零漂移。\n"
             "    LocalTensor<int64_t>  ixd (TPosition::VECCALC, oIX,  (uint32_t)(NB / 2));")
assert s.count(old) == 1, "ix64 decl anchor"
s = s.replace(old, new, 1)

# ---- ② 第二遍建表（死槽），放在真建表之后 ----
old2 = """        if (e < ntab) { ix.SetValue(e, e * st); }
    }
#endif"""
new2 = """        if (e < ntab) { ix.SetValue(e, e * st); }
    }
    // ===== [v520-tab2x · 本包唯一变量] 第二遍建表，落点是**无消费者的空槽 oIX** =====
    //   与上面那一遍逐字同构（同 st、同 64 位并写、同奇偶处理），只是地址不同 ⇒
    //   编译器不能把两遍合并（落点不同），也不可能被优化掉（下面有一次读回）。
    {
        const uint32_t st2 = (uint32_t)(DD * 4);
        uint32_t e2 = 0;
        for (; e2 + 1u < ntab; e2 += 2u) {
            const uint64_t lo2 = (uint64_t)(e2 * st2);
            const uint64_t hi2 = (uint64_t)((e2 + 1u) * st2);
            ixd.SetValue(e2 >> 1, (int64_t)((hi2 << 32) | lo2));
        }
        if (e2 < ntab) {
            LocalTensor<uint32_t> ixd32(TPosition::VECCALC, oIX, (uint32_t)NB);
            ixd32.SetValue(e2, e2 * st2);
        }
        // 读回一次，阻止"死槽写"被整体删除；比较值恒不成立（表项 < 2^31）。
        if (ixd.GetValue(0) == (int64_t)0x7FFFFFFFFFFFFFFFLL) { return false; }
    }
#endif"""
assert s.count(old2) == 1, "table build tail anchor"
s = s.replace(old2, new2, 1)

io.open(KER, "w", encoding="utf-8", newline="").write(s)
print("kernel written: %d -> %d bytes" % (n0, len(s)))

io.open(os.path.join(DST, "README.md"), "w", encoding="utf-8", newline="").write(
    "# v520-tab2x —— 仪器：把建表再算一遍写进空槽，给「每核固定建表」定价\n\n"
    "血统 v511-f2cast。唯一变量 = 多一遍 ntab/2 次 64 位 SetValue（写到 v427 之后已无消费者的 oIX 空槽）。\n"
    "语义零漂移 ⇒ 必然 8/8 Pass;读数给出建表在 c1/c2/c7/c8 上值多少 µs。详见 NOTES.md。\n")

io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(
    """# v520-tab2x —— 给「每核固定建表」定价（仪器炮）

血统：`v511-f2cast`（纪录包，均分 **24.867**）。

## 1. 唯一变量

`RadiusGridScan` 的建表段（`#if !NRC_GM_PLANE`）在真表 `ix`（落在 `oIXB`）之后，**再跑一遍逐字同构的循环**，
落点换成 v427 之后**已无消费者**的空槽 `oIX`（NB*4 B = 8 KB，布局里本来就占着，不动任何偏移）：

| | 真表（既有） | 死表（本包新增） |
|---|---|---|
| 落点 | `oIXB` | `oIX`（空槽，无人读） |
| 遍数 | 1 | +1 |
| 每次写 | 64 位并写两个相邻项（v429） | 同 |
| 语义 | Gather / GatherMask 的字节偏移 | **无**（读完即弃） |

另加一次 `ixd.GetValue(0)` 与恒不成立的哨兵比较，防止编译器把死槽写整体消掉。

## 2. 为什么这么干

`ENTRY_DECOMP` 说 c1/c2/c7/c8 有一笔 **~15 µs 的每核固定开销**，已排除 `RadiusGridScan` 的
L947–L1041 与 `Process()` 的 L1430–L1578，只剩「核启动 + tiling DMA + 框架唤醒」。
但建表段**从来没被单独定价过**：v429 把 `2*ntab` 次降到 `ntab/2` 次的时间读数混在别的改动里，
按 4.9 ns/次 推出来的「~10 µs @ ntab=2048」是**推算，不是读数**（AGENTS 明令不许把这种推算当已知量）。

本包用**加倍 + 看 Δ** 直接定价（与 v518 同一手法）。这一手法在 v518 上已经证明了它的价值：
归并跑两遍 c4 纹丝不动 ⇒ 当场合乎预登记地关掉整条 F2 线。

## 3. 判据（发炮前登记）

- **Δ(c1) ≥ +4 µs**（且 c2/c7/c8 同向）⇒ 建表确实是每核固定开销的主项，量级 ≈ Δ。
  那么"把 `ntab` 再砍一半"就是 +1 均分级别的动作；但注意 v429 之后已经没有便宜的减法，
  这条只能靠**换算法**（比如块内只建 `valid` 项、或把表嫁给攒批缓冲复用）。
- **Δ(c1) ≤ +1 µs** ⇒ 建表在这个量级上几乎免费（4.9 ns/次 的模型作废）
  ⇒ 「每核固定标量活」这条线整体降级，µs 四格的 18 µs 只能来自框架侧，
  **停止在 µs 四格上花炮**，剩下的夜全部投给 c4/c5/c6 的字节/点。
- `NRC_GM_PLANE=1` 的实体化会被 `#if` 编掉 ⇒ 那些格读数是精确 no-op，可用来判定某格走的是哪条实体化。

## 4. 读数

sid `未发`。
""")
print("package written:", DST)
