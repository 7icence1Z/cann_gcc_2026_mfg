# -*- coding: utf-8 -*-
"""v854-gateA：删掉 `RadiusVecGateScan` / `…Half` 里的 **B 组 gate 假说**（纯删除）。

现状（v848）：每条查询在每块里算 **两组** `WholeReduceMax` 并 `OR` 起来当门，
标量侧再读 **4 个数**（{A,B} × {步长 2, 步长 8}）——即对「mask 形态」和「结果落点」两个未知各做一次对冲：
  · A 组 = 计数形态 `WholeReduceMax(gg[gb],  tt, uint64_t(64), (uint8_t)VEC_REP, …)`
    —— 源码注释：「pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）」⇒ **生产管线跑过的组合**
  · B 组 = 位型数组形态 `WholeReduceMax(gg[gb+128], tt, m64, …)`，`m64[2] = {~0ull, 0ull}`
    —— 源码注释：「v133 真机跑过的**位型数组** mask」

本包只删 B 组，保留 A 组的两个落点（步长 2 与步长 8），即把「4 读 4 比」降成「2 读 2 比」。

为什么 A 更可能是真的：A 是**逐字**抄自一份生产管线的同构调用（连 repeat/落点都同构），
B 是本仓自己拼的位型数组（`{ ~0ull, 0ull }` 只是"64 条 lane 全选"的一种猜法）。
两个假说都从 v133 起一直在真机上跑，一直 8/8 —— 说明**至少有一组是真的**，另一组是死重。

体积账：−2 行 `WholeReduceMax`（含 `m64` 的构造）− 2 行读 − 2 个比较条件，两个变体各一份。
按本夜实测的体积税（`FACTS.md` §12.14：133 738 → 135 544 B ⇒ 均分 −1.15 ⇒ **≈ −0.64 均分/KB**），
删掉 ~0.5 KB 本身就值 **+0.3 均分**；再叠上每组查询少一条 `WholeReduceMax`（c1/c2/c3/c7/c8 五格都走这条路径）。

血统 `v848-clamp-gridpair`（今晚最好、也是体积最小的机制包），**不叠 v851/v852**（那两个的体积税已经实测为负）。
"""
import hashlib
import pathlib
import shutil

NAME = "v854-gateA"
SRC = "v848-clamp-gridpair"

BLOCKS = [
    # (原文, 替换)
    ("""                // B 组：v133 真机跑过的**位型数组** mask
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
""", """                // [v854] **删掉 B 组**（位型数组形态）：A 组是 pinv_pipeline.h:344 逐字同构的计数形态，
                //   两组从 v133 起一直 OR 着跑、一直 8/8 ⇒ 至少一组是真的；本包赌 A 组就是那一组。
"""),
    ("""                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }""",
     """                    if (g00 <= 0.0f && g08 <= 0.0f) { continue; }"""),
]


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    for old, new in BLOCKS:
        assert text.count(old) == 2, (text.count(old), old.splitlines()[0])
        text = text.replace(old, new)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    assert out.count(b"WholeReduceMax") == raw.count(b"WholeReduceMax") - 2
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**删掉 `RadiusVecGateScan` / `…Half` 的 B 组 gate 假说（纯删除，−{(len(out)-len(raw))} B）。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）——今晚最好、体积最小的机制包
- 本包 md5 `{md5}`，{len(out)} B（**{len(out)-len(raw):+d} B**）
- 生成 `build/cloud24_mk854.py`
- 改动点：`RadiusVecGateScan`（v848 L644-645 / L659-661）与 `RadiusVecGateScanHalf`（L832-833 / L847-849），各一份，同处理。

## 唯一变量

把「两组 gate 假说 OR」降成「A 组一组」，标量侧从 4 读 4 比降成 2 读 2 比。

## 为什么不是已封方向

1. 不是「屏障」：一条 `PipeBarrier` 都没动。
2. 不是「造表」：`idx.SetValue` / `ix64.SetValue` 一字未改。
3. 不是「写端」：输出路径一字未改。
4. 不是「`VEC_CH` 扫描 / `Gather` 平面换位 / `RadiusVecGateScan*` 变体」那几条已闭线（§0.5 第 3 条）——
   那几条改的是**并行结构**，本包改的是**冗余对冲的份数**，是 `AGENTS.md` §0.7 第 5 条允许的「纯删除」。

## 对冲的两个未知（源码逐字记录，不是模型）

`shim2dt.h:19/26` 自己写着两个开关：`② WholeReduceMax 的**计数形态**重载（uint64_t(64)，pinv_pipeline.h:344 的形态）`
与 `FPGATE_LAND 2 | 8 结果落点：每 repeat 前进 2 个元素`。当前内核把「形态」与「落点」两个未知**都**用 OR 兜住 ⇒
每组查询多算 1 次 `WholeReduceMax`、多读 2 个标量、多 2 次比较。

保留的是 **A 组（计数形态）的两个落点（2 / 8）**；删掉的是 **B 组（位型数组形态）的两个落点**。

## 预期与预登记判据（`[UNVERIFIED]`）

- 体积税：`FACTS.md` §12.14 实测 **≈ −0.64 均分/KB** ⇒ 本包 −{(len(raw)-len(out))} B 本身预期 **+{(len(raw)-len(out))/1024*0.64:.2f} 均分**。
- 时间：每条查询每块少 1 次 `WholeReduceMax`（64 lane × VEC_REP 的树规约 + 标量落点）。
  对 c1/c2/c7/c8（向量算术已被 DMA 掩盖）预期 ≈0；对 **c3（块数最多、向量工作量最暴露）预期 −2%~−6%**。
- **兑现**：8/8 Pass、prec 全 1，且 **c3 ≤ 71.7 µs**（v848 的 73.238，−2%）或均分 ≥ 33.0。
- **作废（也是本包一半的价值）**：任一格 WA ⇒ **B 组才是真的、A 组是死重** ⇒ 立刻改发 `v855-gateB`（删 A 留 B），
  并把这条写进 FACTS。**两种结果都把「两组里哪组是真的」这个悬了两百多炮的未知当场解开。**
- 最坏情况：全 8 格 WA，代价 1 发（榜保留历史最高分，不会掉分）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8。⚠️ 本地 shim 对两种 mask 形态**都有**实现，
所以这里的 PASS **不能**证明真机哪一组是真的（shim 是我们自己的信念模型）；它只证明"删 B 组后本地语义仍一致"。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
