# -*- coding: utf-8 -*-
"""v2534-c6nopre 生成器。

唯一变量：`RadiusUbDirect` 里，当 `alN == 2048` 时**跳过两级前缀档**
（T1 的 8x512 预扫 L3153、T2 的 4x512 预扫 L3185、以及 4x1024 档 L3236），
让所有查询直接落到 L3286 的 2048 档。

## 为什么这不可能 WA（语义论证，不是估计）

逐档读源码（基线 `ops/radius/v2523-c4dbl`，L3147-3286）：

  L3148  `Adds(rowI, tmpl, qg, gn*kpad)`            —— 本组每一行的 `rowI`（点下标）**先一次填满**
  L3153  T1：每组 8 条查询，各扫 `[0,512)`（`Adds(d2b[t*512], c0, -y0v[t], 512u)`），
         `GatherMask(..., 512u, ...)` 把压好的点下标直接落进 `rowJ[q*kpad]`；
         `selvV[t] >= kk32` ⇒ 该查询置 `fastMask` 位 ⇒ 后面几档跳过它。
  L3185  T2：剩下的按 4 条一组，同样只扫 `[0,512)`。
  L3216 注释（逐字）：「T2 = 4x1024、T3 = 2x2048」
  L3225 注释（逐字）：「**未凑满则整行留给下一档覆盖**，最终由原逐条全扫（下方保留原码）兜底」
         ⇒ 各档**都从 0 重扫**，后档**覆盖**前档写出的 `rowJ`，不是追加、不是拼接。
  L3236  4x1024 档：窗口 `[0,1024)`，未凑满则 `stillh[t] = sv[t]`，把该查询交给下一档。
  L3286  2x2048 档：窗口 `[0,2048)`（`Adds(d2b[t*2048], c0, -yA[t], 2048u)`）。

于是：
  · `alN == 2048` ⇒ 点集对齐后恰为一个 2048 窗口 ⇒ **L3286 的 2048 档覆盖全部 `n` 个点**。
  · 前档扫描的 `[0,512)` / `[0,1024)` 都是 `[0,2048)` 的**前缀子集**。
  · 题面 first-K 是**扫描序取前 K**（`data/statements.md` L271）⇒ 若某查询在前缀里已有 `>= K` 个命中，
    那么它在全窗口里的前 K 个命中**就是**前缀里的前 K 个 ⇒ 后档重扫得到**逐位相同**的答案。
  · 因此：跳过前档 ⇒ 该查询从前档的"已完成"变成"进入 2048 档" ⇒ **答案不变**。
  · 前档唯一的产物是 `fastMask`（一个提前退出标记）与 `still/stillh`（交给下一档的中间态）。
    跳过前档后 `fastMask = 0`、`still` 走 L3280-3282 的 `else` 分支由 `bad` 全量填充、`stillh = 0`
    ⇒ 2048 档对**所有**查询各扫一遍全窗口 ⇒ 与"前档全不命中"时逐位等价。

⇒ **本改动是无条件语义安全的**：它只删掉一个加速机会，不改变任何输出。最坏结果是某格变慢。

## 为什么 c6 上这个"机会"恒不命中

c6 形状：`n = 1960`、`m = 15232`、`k in {17,31}`、`bn = 40`（`m` 由 `ops/radius/v2337-shape-ruler-m`
的尺子表给出，八格单价恒 4.76 ns/迭代 ⇒ 表精确）。
判题数据稀疏（`h ≈ 1.31` 命中/查询，`build/ubcost/REPORT.md` §3；与 `FACTS.md` §23 ③「命中率 10~20%」
方向一致但更稀）。`h = 1.31 < kk32 ∈ {17,31}` ⇒ 一条查询在 `[0,512)` 里最多命中个位数，
`selvV[t] >= kk32` **恒假** ⇒ `fastMask` 恒 0 ⇒ 前档每一次扫描都是纯浪费。

## 成本账（`build/ubcost/REPORT.md`，闭合 6844/6837 = 100.1%）

每趟（8 查询批量）实测 6 837 cycle 的构成：
  T3 2048 档          2 879 (42.1%)
  4x1024 档           1 439 (21.0%)
  `GatherMask` 计数 V→S 1 100 (16.1%，25 次/趟 x 44)
  其余（骨架/DMA/屏障）  1 419
被删掉的是 512 预扫两级 + 1024 档 ⇒ `ubcost` 估 **3 127 cycle/趟 = 45.7%**。

预登记判据（发前写下）：
  · 8/8 Pass 且 precision_ratio 全 1 ⇒ 成立。**任何 WA ⇒ 本包作废，并推翻上面的语义论证，
    必须回头查是不是有 third 通路在写 `rowI`/`rowJ`（我漏读的）。**
  · A1 c6 <= 110 µs（省 >= 70 µs，>35%）⇒ 兑现，接着按 `ubcost` 的第 3 项继续（`GatherMask` V→S 1 100）。
  · A2 110 < c6 < 165（省 8%~35%）⇒ 部分兑现，需重新分摊每趟。
  · B  |Δc6| < 15 µs ⇒ 闭线「UbDirect 的前缀档在我们这条路径上不是那 45.7%」，
           `ubcost` 的 0.0251 cycle/lane 单价作废。
  · 其余七格必须全部落窗（µs 四格 ±0.31、c3 ±11%、c4 ±2%、c5 ±3%）；任一格出窗 ⇒ 不可归因。

## 血统

`ops/radius/v2523-c4dbl`（sid `6b133bf285ad43bbe04e80a5`，均分 38.02；
c1 6.887 / c2 7.000 / c3 66.439 / c4 415.463 / c5 196.578 / c6 184.527 / c7 7.300 / c8 7.240；
kernel 349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37`）。

不发炮，只造包。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2534-c6nopre"

# 三处锚点，逐字取自 v2523-c4dbl
A1 = b"        for (; qb + 8 <= gn; qb += 8) {\n"
R1 = b"        for (; alN != 2048u && qb + 8 <= gn; qb += 8) {\n"
A2 = b"        for (; qb + 4 <= gn; qb += 4) {\n"
R2 = b"        for (; alN != 2048u && qb + 4 <= gn; qb += 4) {\n"
A3 = b"        if (alN >= 1024u) {\n"
R3 = b"        if (alN >= 1024u && alN != 2048u) {\n"
CMT = (
    "        //   ===== [v2534 \u00b7 \u552f\u4e00\u53d8\u91cf] `alN == 2048` \u65f6\u8df3\u8fc7\u4e24\u7ea7\u524d\u7f00\u6863 =====\n"
    "        //   \u4f9d\u636e\uff1aL3225 \u9010\u5b57\u300c\u672a\u51d1\u6ee1\u5219\u6574\u884c\u7559\u7ed9\u4e0b\u4e00\u6863\u8986\u76d6\u300d\u21d2 \u5404\u6863\u90fd\u4ece 0 \u91cd\u626b\u3001"
    "\u540e\u6863\u8986\u76d6\u524d\u6863\uff1b\n"
    "        //   `alN == 2048` \u65f6 L3286 \u7684 2048 \u6863\u8986\u76d6\u5168\u90e8 `n` \u4e2a\u70b9\uff0c\u524d\u6863\u626b\u7684 `[0,512)`/`[0,1024)` \u662f\u5b83\u7684\u524d\u7f00\u5b50\u96c6\uff0c\n"
    "        //   \u800c\u9898\u9762 first-K \u662f\u626b\u63cf\u5e8f\u53d6\u524d K\uff08`data/statements.md` L271\uff09\u21d2 \u7b54\u6848\u9010\u4f4d\u76f8\u540c\uff0c"
    "\u672c\u6539\u52a8**\u4e0d\u53ef\u80fd WA**\u3002\n"
).encode("utf-8")


def md5b(b):
    return hashlib.md5(b).hexdigest()


def main():
    if DST.exists():
        print("FAIL: %s already exists" % DST)
        return 1
    shutil.copytree(SRC, DST)
    kp = DST / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    if md5b(raw) != "4fa010aeff5dc90dec3d899bebf56e37":
        print("FAIL: base md5 = %s" % md5b(raw))
        return 1
    text = raw.replace(b"\r\n", b"\n")
    if b"\r" in text:
        print("FAIL: bare CR in base")
        return 1
    for i, (a, r) in enumerate(((A1, R1), (A2, R2), (A3, R3)), 1):
        c = text.count(a)
        if c != 1:
            print("FAIL: anchor %d hit %d times" % (i, c))
            return 1
    out = text
    for a, r in ((A1, R1), (A2, R2), (A3, R3)):
        out = out.replace(a, r)
    # 注释插在 L3150 的 `uint32_t fastMask = 0u;` 之前
    pre = b"        uint32_t fastMask = 0u;\n"
    if out.count(pre) != 1:
        print("FAIL: fastMask anchor hit %d times" % out.count(pre))
        return 1
    out = out.replace(pre, CMT + pre)
    for name in (b"RadiusUbDirect<", b"RadiusTile4Scan<", b"RadiusGridScan<",
                 b"RadiusQueryCells<", b"RadiusSmallDirect<"):
        if out.count(name) < 1:
            print("FAIL: %r vanished" % name)
            return 1
    if b"\r" in out or b"\xef\xbb\xbf" in out:
        print("FAIL: CR or BOM")
        return 1
    bad = [c for c in out if c < 0x20 and c not in (0x0A, 0x09)]
    if bad:
        print("FAIL: ctrl %r" % bad[:5])
        return 1
    if "\ufffd" in out.decode("utf-8"):
        print("FAIL: U+FFFD")
        return 1
    kp.write_bytes(out)

    npth = DST / "NOTES.md"
    old = npth.read_text(encoding="utf-8")
    body = "\n".join(old.split("\n")[1:])
    head = (
        "# v2534-c6nopre\n"
        "\n"
        "**\u8840\u7edf**\uff1a`ops/radius/v2523-c4dbl`\uff08sid `6b133bf285ad43bbe04e80a5`\u3001\u5747\u5206 38.02\u3001"
        "kernel 349\u00a0317 B / 6\u00a0215 \u884c / md5 `4fa010aeff5dc90dec3d899bebf56e37`\uff09\u3002\n"
        "\n"
        "**\u552f\u4e00\u53d8\u91cf**\uff1a`op_kernel/radius.cpp` \u7684 `RadiusUbDirect`\uff08L2961\uff09\u91cc\u4e09\u5904\u6761\u4ef6\u5404\u52a0"
        "`alN != 2048u`\uff08L3153 \u7684 8x512 \u9884\u626b\u3001L3185 \u7684 4x512 \u9884\u626b\u3001L3236 \u7684 4x1024 \u6863\uff09\n"
        "\u21d2 `alN == 2048` \u65f6\u8df3\u8fc7\u4e24\u7ea7\u524d\u7f00\u6863\uff0c\u6240\u6709\u67e5\u8be2\u76f4\u63a5\u843d\u5230 L3286 \u7684 2048 \u6863\u3002"
        "\u4e0d\u52a8 host\u3001\u4e0d\u52a8 tiling\u3001\u4e0d\u52a8\u4efb\u4f55\u5176\u4ed6\u81c2\u3002\n"
        "\n"
        "**\u4e3a\u4ec0\u4e48\u4e0d\u53ef\u80fd WA**\uff1aL3225 \u9010\u5b57\u300c\u672a\u51d1\u6ee1\u5219\u6574\u884c\u7559\u7ed9\u4e0b\u4e00\u6863\u8986\u76d6\u300d"
        "\u21d2 \u5404\u6863\u90fd\u4ece 0 \u91cd\u626b\u3001\u540e\u6863\u8986\u76d6\u524d\u6863\u3002`alN == 2048` \u65f6 2048 \u6863\u8986\u76d6\u5168\u90e8 `n` \u4e2a\u70b9\uff0c"
        "\u524d\u6863\u626b\u7684 `[0,512)`/`[0,1024)` \u662f\u5b83\u7684\u524d\u7f00\u5b50\u96c6\uff0c\u800c first-K \u662f\u626b\u63cf\u5e8f\u53d6\u524d K"
        "\uff08`data/statements.md` L271\uff09\u21d2 \u7b54\u6848\u9010\u4f4d\u76f8\u540c\u3002\u524d\u6863\u552f\u4e00\u4ea7\u7269 `fastMask` \u7f6e 0\u3001"
        "`still` \u8d70 L3280-3282 \u7684 `else` \u5206\u652f\u5168\u91cf\u586b\u5145 \u21d2 \u4e0e\u300c\u524d\u6863\u5168\u4e0d\u547d\u4e2d\u300d\u65f6\u9010\u4f4d\u7b49\u4ef7\u3002\n"
        "\n"
        "**\u4e3a\u4ec0\u4e48 c6 \u4e0a\u8fd9\u4e2a\u673a\u4f1a\u6052\u4e0d\u547d\u4e2d**\uff1ac6 `n = 1960`\u3001`m = 15232`\u3001"
        "`k \u2208 {17,31}`\u3001`h \u2248 1.31` \u547d\u4e2d/\u67e5\u8be2 \u21d2 `h < k` \u21d2 `selvV[t] >= kk32` \u6052\u5047 \u21d2 `fastMask` \u6052 0\u3002\n"
        "\n"
        "**\u9884\u767b\u8bb0**\uff1a\n"
        "\n"
        "| \u5206\u652f | \u6761\u4ef6 | \u7ed3\u8bba |\n"
        "|---|---|---|\n"
        "| \u65e0\u6548 | \u4efb\u4f55 WA | \u672c\u5305\u4f5c\u5e9f\uff0c\u5e76\u63a8\u7ffb\u4e0a\u9762\u7684\u8bed\u4e49\u8bba\u8bc1 |\n"
        "| A1 | 8/8 Pass \u4e14 c6 \u2264 110 \u00b5s | \u5151\u73b0\uff08>35%\uff09\uff0c\u63a5\u7740\u653b `GatherMask` V\u2192S \u90a3 1\u00a0100 cycle |\n"
        "| A2 | 110 < c6 < 165 | \u90e8\u5206\u5151\u73b0\uff0c\u9700\u91cd\u65b0\u5206\u644a |\n"
        "| B  | |\u0394c6| < 15 | \u95ed\u7ebf\uff1a\u524d\u7f00\u6863\u4e0d\u662f\u90a3 45.7%\uff0c`ubcost` \u7684 0.0251 cycle/lane \u4f5c\u5e9f |\n"
        "\n"
        "**\u5176\u4f59\u4e03\u683c\u5fc5\u987b\u5168\u90e8\u843d\u7a97**\uff08\u00b5s \u56db\u683c \u00b10.31\u3001c3 \u00b111%\u3001c4 \u00b12%\u3001c5 \u00b13%\uff09\uff0c"
        "\u4efb\u4e00\u683c\u51fa\u7a97 \u21d2 \u4e0d\u53ef\u5f52\u56e0\u3002\n"
        "\n"
        "**\u6210\u672c\u8d26**\uff1a`build/ubcost/REPORT.md`\uff08\u95ed\u5408 6844/6837 = 100.1%\uff09\u3002\n"
        "\n"
        "---\n\n"
    )
    npth.write_text(head + body, encoding="utf-8", newline="\n")

    raw2 = kp.read_bytes()
    total = sum(p.stat().st_size for p in DST.rglob("*")
                if p.is_file() and p.suffix in (".cpp", ".h"))
    print("new kernel %d B / %d lines  md5 %s"
          % (len(raw2), raw2.count(b"\n") + 1, md5b(raw2)))
    print("NOTES %d B  md5 %s" % (npth.stat().st_size, md5b(npth.read_bytes())))
    print("source total %d B  headroom %d B" % (total, 390000 - total))
    print("CRLF %d  bare CR %d  ctrl %d" % (raw2.count(b"\r\n"), raw2.count(b"\r"), len(bad)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
