# -*- coding: utf-8 -*-
"""v2537-c6opablate 生成器 —— c6 的算术剖分炮。

## 为什么要有这一发

`v2534-c6nopre`（前缀档跳过）与 `v2535-c6pipe2`（两路流水 + 6→5 道屏障）先后证明：
  · 前缀档不是成本（c6 纹丝不动）；
  · `PipeBarrier<PIPE_V>` 的停等不是成本（c6 +4.1%，在窗口内）。
`v836` 的判题实测也早就写死「一道屏障 ≈ 1.04 cycle」。
⇒ 三条证据同向：**c6 的 6 837 cycle/趟不在屏障、不在压实调用次数。**

剩下唯一站着的账（纯算术，无任何假设）：
    每趟 4 组 × 7 op × 4096 lane = 114 688 lane-op，实测 6 837 cycle
    ⇒ 0.0596 cycle/lane-op ⇒ 16.8 lane-op/cycle ⇒ 26% of 64-lane 峰值
本仓紧凑循环实测价 = 0.035（45% 峰值，`FACTS.md` §17.1/§23）
冠军 = 0.0149（105% 峰值）

**本发问的是：这 5 条算术 op 在我们这条路径上到底值多少 cycle。**
它把「单价贵 1.7×」与「算术根本不是大头」这两种可能切成两半。

## 唯一变量（语义必然 WA，只读时间）

`RadiusUbDirect` 的 T4（`if (alN >= 2048u)`）组内，把

    for t: Adds(d2b[t*2048], c0, -yA[t], 2048u)     // op1
    for t: Adds(ttb[t*2048], c1, -yB[t], 2048u)     // op3
    Mul(d2b, d2b, d2b, tl)                          // op2
    Mul(ttb, ttb, ttb, tl)                          // op4
    Add(d2b, d2b, ttb, tl)                          // op5

换成

    for t: Duplicate(d2b[t*2048], 1.0e30f, 2048u)   // 1 条 op 代替 5 条

`CompareScalar`（op6）、`GatherMask`（op7）、`Adds(rowJ,...)`、`low[]/lowh[]` 全部保留。

## 为什么控制流与今天逐条一致（这一条不成立，读数就没意义）

`1.0e30f <= a.r2` 必假（`r2 < 1.0e29f` 由 L2969 的门保证）⇒ 掩码全 0
⇒ `GatherMask` 返回 `sv[t] = 0 < kk32` ⇒ **走 `else` 分支**，与今天 `h ≈ 1.31 < kk32` 时**完全同一条分支**：
同样写 `rowJ`（内容变成 UB 里的脏数据，无所谓）、同样 `low[nlow] = (4<<16)|q`、同样 `++nlow`、
同样的兜底循环（`nm0 = 4 == nu` ⇒ 依旧一次不跑）。
⇒ **除了 4 个 op 槽，执行路径的指令条数不变。** 这是本次读数可归因的全部依据。

## 预登记

| 分支 | 条件 | 结论 |
|---|---|---|
| 无效 | 不是 WA（说明掩码没全 0，控制流变了） | 作废 |
| A | c6 ≤ 100 µs | 算术价线性 ⇒ 0.0596 是真单价，**c6 唯一的杠杆是降 op 数**（7 → 3~5），别再找 overhead |
| B | 100 < c6 < 150 | 算术占大头但非线性，需再剖一刀（只删 c1 链 / 只删 c0 链） |
| C | c6 ≥ 170 µs | **这 5 条 op 几乎免费 ⇒ 价格在 `CompareScalar`/`GatherMask`/`Adds(rowJ)`/写回**，下一发改剖那边 |

预期（线性假设）：184.5 × (1 − 5/7 × 0.97) ≈ 58 µs。
若读数落在 58~100 之间，都算 A：算术线性，0.0596 cycle/lane-op 是真单价。

## 血统

`ops/radius/v2523-c4dbl`（sid `6b133bf285ad43bbe04e80a5`，均分 38.02，c6 184.527；
kernel 349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37`）。
**不用 v2534 / v2535 当基** —— 它们已证明是零效果的两个改动，叠上来只会多一个变量。

不发炮，只造包。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2537-c6opabl"

A = b"""                for (int32_t t = 0; t < mm; ++t) { Adds(d2b[t * 2048u], c0, -yA[t], 2048u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, tl);
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < mm; ++t) { Adds(ttb[t * 2048u], c1, -yB[t], 2048u); }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, tl);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, tl);
                PipeBarrier<PIPE_V>();
"""
R = (
    "                //   ===== [v2537 \u00b7 \u5256\u5206\u70ae] 5 \u6761\u7b97\u672f op \u2192 1 \u6761 `Duplicate` =====\n"
    "                //   `1.0e30f <= a.r2` \u5fc5\u5047\uff08L2969 \u7684\u95e8\u4fdd\u8bc1 `r2 < 1.0e29f`\uff09"
    "\u21d2 \u63a9\u7801\u5168 0 \u21d2 `sv[t] = 0 < kk32` \u21d2 \u8d70 `else` \u5206\u652f\uff0c\n"
    "                //   \u4e0e\u4eca\u5929 `h \u2248 1.31 < kk32` \u65f6**\u540c\u4e00\u6761\u5206\u652f**"
    " \u21d2 \u6307\u4ee4\u6761\u6570\u4e0d\u53d8\uff0c\u53ea\u5c11 4 \u4e2a op \u69fd\u3002\n"
    "                for (int32_t t = 0; t < mm; ++t) { Duplicate(d2b[t * 2048u], 1.0e30f, 2048u); }\n"
    "                PipeBarrier<PIPE_V>();\n"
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
        shutil.rmtree(DST)
        return 1
    text = raw.replace(b"\r\n", b"\n")
    if b"\r" in text:
        print("FAIL: bare CR in base")
        shutil.rmtree(DST)
        return 1
    c = text.count(A)
    if c != 1:
        print("FAIL: anchor hit %d times" % c)
        shutil.rmtree(DST)
        return 1
    out = text.replace(A, R)
    for name in (b"RadiusUbDirect<", b"RadiusTile4Scan<", b"RadiusGridScan<",
                 b"RadiusQueryCells<", b"RadiusSmallDirect<"):
        if out.count(name) < 1:
            print("FAIL: %r vanished" % name)
            shutil.rmtree(DST)
            return 1
    if b"\r" in out or b"\xef\xbb\xbf" in out:
        print("FAIL: CR or BOM")
        shutil.rmtree(DST)
        return 1
    bad = [ch for ch in out if ch < 0x20 and ch not in (0x0A, 0x09)]
    if bad:
        print("FAIL: ctrl %r" % bad[:5])
        shutil.rmtree(DST)
        return 1
    if "\ufffd" in out.decode("utf-8"):
        print("FAIL: U+FFFD")
        shutil.rmtree(DST)
        return 1
    kp.write_bytes(out)

    npth = DST / "NOTES.md"
    old = npth.read_text(encoding="utf-8")
    body = "\n".join(old.split("\n")[1:])
    doc = __doc__.replace("\ufffd", "")
    head = "# v2537-c6opabl\n\n```\n" + doc.split('"""')[0] if False else (
        "# v2537-c6opabl\n\n"
        "**\u8840\u7edf**\uff1a`ops/radius/v2523-c4dbl`\uff08sid `6b133bf285ad43bbe04e80a5`\u3001\u5747\u5206 38.02\u3001c6 184.527\u3001"
        "kernel md5 `4fa010aeff5dc90dec3d899bebf56e37`\uff09\u3002\n\n"
        "**\u5b83\u662f\u4e00\u53d1\u80d6\u5206\u70ae\uff08\u9884\u671f WA\uff0c\u53ea\u8bfb c6 \u7684 \u00b5s\uff09**\uff1a\u628a `RadiusUbDirect` \u7684 T4\uff08`if (alN >= 2048u)`\uff09"
        "\u7ec4\u5185 5 \u6761\u7b97\u672f op \u6362\u6210 1 \u6761 `Duplicate(d2b[t*2048], 1.0e30f, 2048)`\u3002\n\n"
        "**\u4e3a\u4ec0\u4e48\u63a7\u5236\u6d41\u4e0d\u53d8**\uff1a`1.0e30f <= a.r2` \u5fc5\u5047\uff08L2969 \u4fdd\u8bc1 `r2 < 1.0e29f`\uff09\u21d2 \u63a9\u7801\u5168 0 "
        "\u21d2 `sv[t] = 0 < kk32` \u21d2 \u8d70 `else` \u5206\u652f\uff0c\u4e0e\u4eca\u5929 `h \u2248 1.31 < kk32` \u65f6\u540c\u4e00\u6761\u5206\u652f\u3002\n\n"
        "**\u80cc\u666f**\uff1a`v2534`\uff08\u524d\u7f00\u6863\u8df3\u8fc7\uff09\u4e0e `v2535`\uff08\u4e24\u8def\u6d41\u6c34\u30016\u21925 \u9053\u5c4f\u969c\uff09\u53cc\u53cc\u96f6\u6548\u679c \u21d2 "
        "\u5c4f\u969c\u505c\u7b49\u4e0e `GatherMask` \u8c03\u7528\u6b21\u6570\u90fd\u4e0d\u662f c6 \u7684 \u00b7 \u5269\u4e0b\u552f\u4e00\u7ad9\u7740\u7684\u8d26\u662f\u7b97\u672f\u5355\u4ef7"
        "\uff080.0596 cycle/lane-op vs \u672c\u4ed3\u7d27\u51d1\u5faa\u73af 0.035 vs \u519b\u519b 0.0149\uff09\u3002\n\n"
        "**\u9884\u767b\u8bb0**\n\n"
        "| \u5206\u652f | \u6761\u4ef6 | \u7ed3\u8bba |\n"
        "|---|---|---|\n"
        "| \u65e0\u6548 | \u4e0d\u662f WA | \u63a9\u7801\u6ca1\u5168 0\uff0c\u63a7\u5236\u6d41\u53d8\u4e86\uff0c\u4f5c\u5e9f |\n"
        "| A | c6 \u2264 100 \u00b5s | \u7b97\u672f\u4ef7\u7ebf\u6027 \u21d2 0.0596 \u662f\u771f\u5355\u4ef7\uff0c**c6 \u552f\u4e00\u6760\u6746\u662f\u964d op \u6570** |\n"
        "| B | 100 < c6 < 150 | \u7b97\u672f\u5360\u5927\u5934\u4f46\u975e\u7ebf\u6027\uff0c\u9700\u518d\u5256\u4e00\u5200 |\n"
        "| C | c6 \u2265 170 \u00b5s | 5 \u6761 op \u51e0\u4e4e\u514d\u8d39 \u21d2 \u4ef7\u683c\u5728 `CompareScalar`/`GatherMask`/`Adds(rowJ)`/\u5199\u56de |\n\n"
        "\u7ebf\u6027\u9884\u671f\uff1a`184.5 \u00d7 (1 \u2212 5/7 \u00d7 0.97) \u2248 58 \u00b5s`\u300258~100 \u90fd\u7b97 A\u3002\n\n"
        "---\n\n")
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
