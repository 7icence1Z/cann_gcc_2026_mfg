# -*- coding: utf-8 -*-
"""v2532-c6notub 生成器。

唯一变量：在 `RadiusUbDirect` 体首插一条 `if (a.bn > 0) { return false; }`，
强制这条臂不认领任何一次调用 ⇒ 调用者（`RadiusRunRange` L3519）落到下一级。

为什么这发值得打（三头都有信息）：
  · 派发链 L3511→L3518→L3524：c6（fp32 / D=2 / !seg / bx==1 / by==1 / n≈1960 / bn=40）
      L3511 cells：n=1960 ⇒ armWorth = 1960*0.109125 - 1400 - 1960*128/4315
                   = 213.9 - 1400 - 58.1 = -1244.2 < 0 ⇒ 不认领
      L3518 UbDirect：形状门全过（L2967/L2973/L2974）⇒ 唯一还可能挡它的是 L2979 `(kk&7)==0`
      L3524 fp32 支 ⇒ L3526 `!USE_CSR` ⇒ L3527 RadiusTile4Scan ⇒ L3529 RadiusGridScan
  · 所以 c6 的落点由 **c6 的 k 是否 ≡ 0 (mod 8)** 单独决定：
      k ∉ 8Z  ⇒ c6 = UbDirect（armroute / gridacct 的判断）
      k ∈ 8Z  ⇒ c6 = Tile4Scan 或 GridScan（deadarm 的判断，它写 k=32）
  · 插 return false 后：
      c6 一动不动   ⇒ c6 本来就不在 UbDirect 上（deadarm 对，k∈8Z）
      c6 变快        ⇒ UbDirect 是 c6 的代价来源，Tile4 更强 —— 直接兑现
      c6 变慢        ⇒ UbDirect 的价值被量出来（c6 的臂代价有了第一个读数）
  · 唯一被牺牲的格子：如果 c6 真在 UbDirect 上而它更快，本发在 c6 上是负的。
    但板子只取每队最好的一发总分，sub-record 发射是免费的，只花额度。

血统：ops/radius/v2523-c4dbl（sid 6b133bf285ad43bbe04e80a5，均分 38.02，
      c4 415.463 为全仓历史最好，c1 6.887 / c2 7.000 / c3 66.439 / c5 196.578
      / c6 184.527 / c7 7.300 / c8 7.240；kernel 349 317 B / 6 215 行
      md5 4fa010aeff5dc90dec3d899bebf56e37）。

预登记判据（发射前写下）：
  · 仪器有效性：8/8 Pass 且 precision_ratio 全 1。任何 WA/RE ⇒ 本发作废，
    不改结论，只在台账记「v2532 无读数」。
  · 判定 A（c6 在 UbDirect）：|Δc6| ≥ 2.0 µs 且其余七格全部落在各自窗口内
      （µs 四格 ±0.31，c3 ±11%，c4 ±2%，c5 ±3%）。
      A1 Δc6 < 0 ⇒ UbDirect 是代价来源，Tile4 更快 ⇒ 本发即进步，记入 best-of-stack。
      A2 Δc6 > 0 ⇒ UbDirect 的每查询价值 = Δc6*1800*40/nq(c6)，写进台账。
  · 判定 B（c6 不在 UbDirect）：|Δc6| < 1.0 µs ⇒ deadarm 的 k=32 成立，
      c6 = Tile4Scan（或 GridScan），armroute/gridacct 的落点表在 c6 这一格作废。
  · 判定 C（不可分辨）：1.0 ≤ |Δc6| < 2.0 ⇒ 无结论，不许当证据。

不发炮，只造包。
"""
import hashlib
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2532-c6notub"

OLD_ANCHOR = b"    if constexpr (DD != 2 || FP16) { return false; } else {\n"
INSERT = (
    "    //   ===== [v2532 \u00b7 \u552f\u4e00\u53d8\u91cf] c6 \u81c2\u5224\u522b\u4eea\u5668\uff1a"
    "\u5f3a\u5236 `RadiusUbDirect` \u4e0d\u8ba4\u9886 =====\n"
    "    //   \u76ee\u7684\uff1a\u628a\u547d\u4e2d\u7387\u5f52\u96f6\uff0c\u8ba9 `RadiusRunRange` L3519 \u7684\u8c03\u7528\u5931\u8d25\uff0c"
    "\u4ece\u800c\u9760 L3527 `RadiusTile4Scan` / L3529 `RadiusGridScan` \u63a5\u624b\u3002\n"
    "    //   \u5f62\u5f0f\uff1a\u672c\u4ed3\u552f\u4e00\u88ab\u9a8c\u8bc1\u8fc7\u7684\u4eea\u5668\u5f62\u5f0f\uff08\u51fd\u6570\u4f53\u9996 `return false`\uff09\uff0c"
    "\u4e0d\u5199\u4efb\u4f55\u4ea7\u54c1\u3001\u4e0d\u78b0 GM\u3001\u7cbe\u5ea6\u4fdd\u6301 1\u3002\n"
    "    if (a.bn > 0) { return false; }\n"
).encode("utf-8")

NOTE_FIRST = "# v2532-c6notub"


def md5b(b):
    return hashlib.md5(b).hexdigest()


def main():
    if DST.exists():
        print("FAIL: %s already exists" % DST)
        return 1
    shutil.copytree(SRC, DST)
    kp = DST / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    src_md5 = md5b(raw)
    if src_md5 != "4fa010aeff5dc90dec3d899bebf56e37":
        print("FAIL: base kernel md5 = %s, expected 4fa010aeff5dc90dec3d899bebf56e37" % src_md5)
        return 1
    text = raw.replace(b"\r\n", b"\n")
    if b"\r" in text:
        print("FAIL: bare CR present in base")
        return 1
    cnt = text.count(OLD_ANCHOR)
    if cnt != 1:
        print("FAIL: anchor hit %d times, expected 1" % cnt)
        return 1
    out = text.replace(OLD_ANCHOR, OLD_ANCHOR + INSERT)
    if out.count(INSERT) != 1:
        print("FAIL: insert count != 1")
        return 1
    # sanity: every arm template reference must still be present
    for name in [b"RadiusUbDirect<", b"RadiusTile4Scan<", b"RadiusGridScan<",
                 b"RadiusQueryCells<", b"RadiusSmallDirect<"]:
        if out.count(name) < 1:
            print("FAIL: template ref %r vanished" % name)
            return 1
    if b"\r" in out or b"\xef\xbb\xbf" in out:
        print("FAIL: CR or BOM in output")
        return 1
    bad = [c for c in out if c < 0x20 and c not in (0x0A, 0x09)]
    if bad:
        print("FAIL: control chars %r" % bad[:5])
        return 1
    flat = out.decode("utf-8")
    if "\ufffd" in flat:
        print("FAIL: U+FFFD in output")
        return 1
    kp.write_bytes(out)

    # NOTES.md: line 1 must name the new package
    npth = DST / "NOTES.md"
    old_notes = npth.read_text(encoding="utf-8")
    lines = old_notes.split("\n")
    body = "\n".join(lines[1:])
    header = (
        "# v2532-c6notub\n"
        "\n"
        "**\u8840\u7edf**\uff1a`ops/radius/v2523-c4dbl`\uff08sid `6b133bf285ad43bbe04e80a5`\u3001\u5747\u5206 38.02\uff1b"
        "kernel 349\u00a0317 B / 6\u00a0215 \u884c / md5 `4fa010aeff5dc90dec3d899bebf56e37`\uff09\u3002\n"
        "\n"
        "**\u552f\u4e00\u53d8\u91cf**\uff1a`op_kernel/radius.cpp` \u7684 `RadiusUbDirect`\uff08L2961\uff09"
        "\u4f53\u9996\u63d2\u5165 `if (a.bn > 0) { return false; }`\u3002\u4e0d\u52a8 host\u3001\u4e0d\u52a8 tiling\u3001"
        "\u4e0d\u52a8\u5176\u4ed6\u4efb\u4f55\u81c2\u3002\n"
        "\n"
        "**\u4e3a\u4ec0\u4e48\u4e0d\u662f\u5df2\u5c01\u65b9\u5411**\uff1a\u672c\u4ed3\u5bf9 c6 \u7684\u843d\u81c2\u6709\u4e24\u4e2a\u4e92\u76f8\u77db\u76fe\u7684"
        "\u5b9a\u6848\uff08`build/armroute/REPORT.md` + `build/gridacct/REPORT.md` \u8bf4 `RadiusUbDirect`\uff1b"
        "`build/deadarm/REPORT.md` \u8bf4 `RadiusTile4Scan`\uff0c\u5b83\u8ba4\u4e3a c6 \u7684 `k=32`\uff09\u3002"
        "\u4e24\u5bb6\u90fd\u662f\u6e90\u7801\u63a8\uff0c\u4e14\u63a8\u5f97\u90fd\u5bf9\u2014\u2014\u5224\u636e\u53ea\u5dee\u4e00\u4e2a\u672a\u6d4b\u91cf"
        "\uff08`k \u662f\u5426 \u2261 0 (mod 8)`\uff0c\u89c1 L2979\uff09\u3002\u672c\u53d1\u7528\u4e00\u6761 `return false` \u628a\u5b83\u6d4b\u51fa\u6765\u3002\n"
        "\n"
        "**\u9884\u767b\u8bb0\u5224\u636e**\uff08\u53d1\u5c04\u524d\u5199\u4e0b\uff0c\u4e0d\u770b\u8bfb\u6570\u518d\u6539\uff09\uff1a\n"
        "\n"
        "| \u5206\u652f | \u6761\u4ef6 | \u7ed3\u8bba |\n"
        "|---|---|---|\n"
        "| A1 | 8/8 Pass \u4e14 \u0394c6 \u2264 \u22122.0 \u00b5s | UbDirect \u662f c6 \u7684\u4ee3\u4ef7\u6765\u6e90\uff0c"
        "Tile4 \u66f4\u5f3a \u21d2 \u672c\u53d1\u5373\u8fdb\u6b65\uff0c\u8bb0\u5165 best-of-stack |\n"
        "| A2 | 8/8 Pass \u4e14 \u0394c6 \u2265 +2.0 \u00b5s | c6 \u5728 UbDirect \u4e0a\uff0cUbDirect \u7684\u6bcf\u67e5\u8be2\u4ef7\u88ab\u91cf\u51fa |\n"
        "| B  | 8/8 Pass \u4e14 |\u0394c6| < 1.0 \u00b5s | c6 \u672c\u6765\u5c31\u4e0d\u5728 UbDirect\uff08k\u22088Z\uff09\u21d2 `deadarm` \u5bf9\uff0c"
        "`armroute`/`gridacct` \u5728 c6 \u8fd9\u4e00\u683c\u4f5c\u5e9f |\n"
        "| C  | 1.0 \u2264 |\u0394c6| < 2.0 \u00b5s | \u4e0d\u53ef\u5206\u8fa8\uff0c\u4e0d\u8bb8\u5f53\u8bc1\u636e |\n"
        "| D  | \u4efb\u4f55 WA / RE | \u672c\u53d1\u4f5c\u5e9f\uff0c\u8bb0\u300cv2532 \u65e0\u8bfb\u6570\u300d |\n"
        "\n"
        "**\u5b83\u683c\u7684\u53cd\u5411\u5224\u636e**\uff1a\u4e03\u4e2a\u5bf9\u7167\u683c\u5fc5\u987b\u5168\u90e8\u843d\u7a97\u3002"
        "\u82e5 c3/c4/c5 \u4efb\u4e00\u683c\u8d85\u7a97\uff0c\u672c\u53d1\u4e0d\u80fd\u5f52\u56e0\u5230 UbDirect\uff0c"
        "\u987b\u5148\u6392\u9664\u7a97\u53e3\u3002\n"
        "\n"
        "---\n\n"
    )
    npth.write_text(header + body, encoding="utf-8", newline="\n")

    raw2 = kp.read_bytes()
    total = sum(
        (p.stat().st_size)
        for p in DST.rglob("*")
        if p.is_file() and p.suffix in (".cpp", ".h")
    )
    print("base   kernel %d B  md5 %s" % (len(text), src_md5))
    print("new    kernel %d B / %d lines  md5 %s"
          % (len(raw2), raw2.count(b"\n") + 1, md5b(raw2)))
    print("NOTES  %d B  md5 %s" % (npth.stat().st_size, md5b(npth.read_bytes())))
    print("source total %d B  headroom %d B" % (total, 390000 - total))
    print("CRLF %d  bare CR %d  ctrl %d" % (raw2.count(b"\r\n"), raw2.count(b"\r"), len(bad)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
