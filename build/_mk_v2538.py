# -*- coding: utf-8 -*-
"""v2538-c3cells 生成器。

## 唯一变量

`op_kernel/radius.cpp` L3512-3513 里 `armWorth` 的一个系数：

    改前:  - (float)a.n * 128.0f / (float)a.m) > 0.0f;
    改后:  - (float)a.n *   8.0f / (float)a.m) > 0.0f;

即把「cells 臂每格全点扫描的成本系数」从 128 降到 8。**它是既存公式里的一个常数，
不是给 c3 开后门** —— 没有 `n == 17515`、`m == 346` 之类的形状硬编码。

## 为什么

`armWorth` 代数上约等于「`m > 1173` 才进 cells 臂」（`0.109125 > 128/m`）。c3 的
`m = 346`、`nc = 80` ⇒ 每格只服务 4.3 条查询，被挡在 cells 外，走 `RadiusGridScan`
（`armroute` 已证 c3 = `RadiusGridScan`）。

但把两臂的块访问账写出来就矛盾了：
  · GridScan：每条查询各全扫一遍 = 9 块 × 1 317 cycle = **11 853 cycle/查询**
  · cells  ：每格全扫一遍 ÷ 4.3 条查询 = 11 853 / 4.325 = **2 740 cycle/查询**
⇒ **即使每格只摊 4.3 条查询，cells 仍少做 4.3× 的全点扫描。**
而 `128·n/m = 6 478` 比真实的 2 740 大 2.4× —— 是这个系数把 c3 挡住的。

## 全格代入核验（`n×0.109125 − 1400 − k·n/m`）

| 格 | n | m | k=128（原） | k=8（改后） | 结局 |
|---|---|---|---|---|---|
| c3 | 17 515 | 346 | −5 966 | **+106.6** | **进 cells ← 唯一变化** |
| c4 | 24 025 | 7 585 | +816 | +2 958 | 已在 cells，不变 |
| c5 | 61 440 | 1 515 | +114 | +6 299 | 已在 cells，不变 |
| c6 | 1 960 | 15 232 | −1 203 | −1 187 | 仍为负，仍走 `RadiusUbDirect` |
| c1/c7 | — | — | — | — | `SMALL_US` 分支，根本不到这一行 |
| c2/c8 | — | — | — | — | `bx>1`/`by>1`，`a.bx==1 && a.by==1` 为假 |

⇒ **只有 c3 的归宿改变。**

## 安全性

- c3 是单批（§0.3 `单批（!seg）` = 1）⇒ `a.bx == 1 && a.by == 1` 成立。
- `RadiusQueryCells<DD,FP16>` 的 `DD=2, FP16=true` 实例：c5 已在跑 `<3,true>`，模板可实例化。
- 若 `RadiusQueryCells` 对 c3 的 shape 返回 `false`，控制流原样落到 `RadiusUbDirect`
  （它对 c3 一直是拒绝的，否则 c3 不会在 `RadiusGridScan` 上）⇒ 再到 `RadiusGridScan<DD,true>`。
  **即：拒绝时行为与今天逐字节相同。**
- 两道门禁 + `--bns=40` 必须全绿；`Σnq == m` 必须成立。

## 预登记

| 分支 | 条件 | 结论 |
|---|---|---|
| 无效 | c3 不是 `Pass` / 精度非 1 / c3 > 70 µs | 系数 128 是对的，**cells 臂对 c3 永久关闭** |
| A | c3 ≤ 45 µs | 4.3× 少做的全点扫描兑现 ⇒ 把同一系数复验到其余格 |
| B | 45 < c3 < 60 µs | 部分兑现，需拆 cells 臂自己的固定开销 |
| C | 60 ≤ c3 < 66 µs | 噪声级 |

c3 现在 65.041（`v2535` 那一发的窗口；最佳读数 60.930 属 `v2474`）。
四步公式：比值 → ÷0.405465 → +1 → 100÷。
  · c3 → 45 µs：r = 1.4728 ⇒ 单格 51.09（现 34.92）⇒ 单格 +16.2 ⇒ **均分 +2.02**
  · c3 → 33 µs：r = 1.0799 ⇒ 单格 87.25 ⇒ 单格 +52.3 ⇒ **均分 +6.54**

## 血统

`ops/radius/v2523-c4dbl`（sid `6b133bf285ad43bbe04e80a5`、均分 38.02、c4 415.463 全场最佳；
kernel 349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37`）。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2538-c3cells"

A = (b"        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
     b"                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
R = ("        //  [v2538] `armWorth` 的每格全点扫描成本系数 128 \u2192 8\u3002\n"
     "        //  \u4ee3\u6570\u4e0a\u7b49\u4ef7\u4e8e\u300cm > 1173 \u624d\u8fdb cells\u300d\uff080.109125 > 128/m\uff09\u3002\n"
     "        //  c3 \u7684 m=346\u3001nc=80 \u21d2 \u6bcf\u683c\u53ea\u6709 4.3 \u6761\u67e5\u8be2\uff0c\u4f46\u5373\u4f7f\u53ea\u644a 4.3 \u6761\uff0c\n"
     "        //  cells \u4ecd\u5c11\u505a 4.3\u00d7 \u5168\u70b9\u626b\u63cf\uff0811853 vs 2740 cycle/\u67e5\u8be2\uff09\u3002\n"
     "        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
     "                         - (float)a.n * 8.0f / (float)a.m) > 0.0f;\n").encode("utf-8")

EXPECT = {
    "c3": 1911.6 - 1400.0 - 17515.0 * 8.0 / 346.0,
    "c4": 24025.0 * 0.109125 - 1400.0 - 24025.0 * 8.0 / 7585.0,
    "c5": 61440.0 * 0.109125 - 1400.0 - 61440.0 * 8.0 / 1515.0,
    "c6": 1960.0 * 0.109125 - 1400.0 - 1960.0 * 8.0 / 15232.0,
}


def md5b(b):
    return hashlib.md5(b).hexdigest()


def main():
    if DST.exists():
        print("FAIL: %s already exists" % DST)
        return 1
    for k, v in EXPECT.items():
        print("  armWorth(k=8) %s = %+.1f %s" % (k, v, ">=0 -> cells" if v > 0 else "<0 (unchanged)"))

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
                 b"RadiusQueryCells<", b"RadiusSmallDirect<", b"RadiusRunSegVec<",
                 b"RadiusVecGateScanHalf<", b"RadiusGlobalCSR<"):
        if out.count(name) < 1:
            print("FAIL: %r vanished" % name)
            shutil.rmtree(DST)
            return 1
    if out.count(b"128.0f / (float)a.m") != 0:
        print("FAIL: old coefficient still present")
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
    head = (
        "# v2538-c3cells\n\n"
        "**\u8840\u7edf**\uff1a`ops/radius/v2523-c4dbl`\uff08sid `6b133bf285ad43bbe04e80a5`\u3001\u5747\u5206 38.02\u3001"
        "c4 415.463 \u5168\u573a\u6700\u4f73\u3001kernel md5 `4fa010aeff5dc90dec3d899bebf56e37`\uff09\u3002\n\n"
        "**\u552f\u4e00\u53d8\u91cf**\uff1a`op_kernel/radius.cpp` L3512-3513 \u7684 `armWorth` \u91cc\u4e00\u4e2a\u7cfb\u6570 "
        "`128.0f` \u2192 `8.0f`\u3002\n"
        "\u5b83\u662f**\u65e2\u5b58\u516c\u5f0f\u91cc\u7684\u4e00\u4e2a\u5e38\u6570**\uff0c\u4e0d\u662f\u7ed9 c3 \u5f00\u540e\u95e8\uff1a"
        "\u65e0 `n == 17515` / `m == 346` \u4e4b\u7c7b\u7684\u5f62\u72b6\u786c\u7f16\u7801\u3002\n\n"
        "**\u4ee3\u6570\u8bfb\u6cd5**\uff1a`armWorth > 0` \u7b49\u4ef7\u4e8e `0.109125 > 128/m` \u21d2 \u300cm > 1173 \u624d\u8fdb cells\u300d\u3002\n\n"
        "**\u5168\u683c\u4ee3\u5165\u6838\u9a8c**\uff08`n\u00d70.109125 \u2212 1400 \u2212 k\u00b7n/m`\uff09\n\n"
        "| \u683c | n | m | k=128\uff08\u539f\uff09 | k=8\uff08\u6539\u540e\uff09 | \u7ed3\u5c40 |\n"
        "|---|---|---|---|---|---|\n"
        "| c3 | 17 515 | 346 | \u22125 966 | **+106.6** | **\u8fdb cells \u2190 \u552f\u4e00\u53d8\u5316** |\n"
        "| c4 | 24 025 | 7 585 | +816 | +2 958 | \u5df2\u5728 cells\uff0c\u4e0d\u53d8 |\n"
        "| c5 | 61 440 | 1 515 | +114 | +6 299 | \u5df2\u5728 cells\uff0c\u4e0d\u53d8 |\n"
        "| c6 | 1 960 | 15 232 | \u22121 203 | \u22121 187 | \u4ecd\u4e3a\u8d1f\uff0c\u4ecd\u8d70 `RadiusUbDirect` |\n"
        "| c1/c7 | \u2014 | \u2014 | \u2014 | \u2014 | `SMALL_US` \u5206\u652f\uff0c\u6839\u672c\u4e0d\u5230\u8fd9\u4e00\u884c |\n"
        "| c2/c8 | \u2014 | \u2014 | \u2014 | \u2014 | `bx>1`/`by>1`\uff0c`a.bx==1 && a.by==1` \u4e3a\u5047 |\n\n"
        "**\u4e3a\u4f55\u8be5\u6539**\uff1aGridScan \u6bcf\u6761\u67e5\u8be2\u5404\u5168\u626b\u4e00\u904d = 9 \u5757 \u00d7 1 317 cycle = "
        "**11 853 cycle/\u67e5\u8be2**\uff1bcells \u6bcf\u683c\u5168\u626b\u4e00\u904d \u00f7 4.3 \u6761 = **2 740 cycle/\u67e5\u8be2**\u3002\n"
        "\u5373\u4f7f\u53ea\u644a 4.3 \u6761\u67e5\u8be2\uff0ccells \u4ecd\u5c11\u505a **4.3\u00d7** \u5168\u70b9\u626b\u63cf\uff1b"
        "\u800c `128\u00b7n/m = 6 478` \u6bd4\u771f\u5b9e\u7684 2 740 \u5927 2.4\u00d7\u3002\n\n"
        "**\u5b89\u5168\u6027**\uff1ac3 \u5355\u6279 \u21d2 `a.bx==1 && a.by==1` \u6210\u7acb\uff1b`RadiusQueryCells<2,true>` "
        "\u6a21\u677f\u53ef\u5b9e\u4f8b\u5316\uff08c5 \u5df2\u5728\u8dd1 `<3,true>`\uff09\uff1b\n"
        "\u82e5\u5b83\u5bf9 c3 \u8fd4\u56de `false`\uff0c\u63a7\u5236\u6d41\u539f\u6837\u843d\u5230 `RadiusUbDirect`"
        "\uff08\u4e00\u76f4\u62d2\u7edd c3\uff0c\u5426\u5219 c3 \u4e0d\u4f1a\u5728 GridScan \u4e0a\uff09\u518d\u5230 "
        "`RadiusGridScan<DD,true>` \u21d2 **\u62d2\u7edd\u65f6\u4e0e\u4eca\u5929\u9010\u5b57\u8282\u76f8\u540c**\u3002\n\n"
        "**\u9884\u767b\u8bb0**\n\n"
        "| \u5206\u652f | \u6761\u4ef6 | \u7ed3\u8bba |\n"
        "|---|---|---|\n"
        "| \u65e0\u6548 | \u4e0d\u662f Pass / \u7cbe\u5ea6\u975e 1 / c3 > 70 \u00b5s | \u7cfb\u6570 128 \u662f\u5bf9\u7684\uff0c**cells \u81c2\u5bf9 c3 \u6c38\u4e45\u5173\u95ed** |\n"
        "| A | c3 \u2264 45 \u00b5s | 4.3\u00d7 \u5c11\u505a\u7684\u5168\u70b9\u626b\u63cf\u5151\u73b0 |\n"
        "| B | 45 < c3 < 60 \u00b5s | \u90e8\u5206\u5151\u73b0\uff0c\u62c6 cells \u81c2\u56fa\u5b9a\u5f00\u9500 |\n"
        "| C | 60 \u2264 c3 < 66 \u00b5s | \u566a\u58f0\u7ea7 |\n\n"
        "\u56db\u6b65\u516c\u5f0f\uff08\u6bd4\u503c \u2192 \u00f70.405465 \u2192 +1 \u2192 100\u00f7\uff09\uff1a\n"
        "c3 \u2192 45 \u00b5s\uff1ar = 1.4728 \u21d2 \u5355\u683c 51.09\uff08\u73b0 34.92\uff09\u21d2 \u5355\u683c +16.2 \u21d2 **\u5747\u5206 +2.02**\n"
        "c3 \u2192 33 \u00b5s\uff1ar = 1.0799 \u21d2 \u5355\u683c 87.25 \u21d2 \u5355\u683c +52.3 \u21d2 **\u5747\u5206 +6.54**\n\n"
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
