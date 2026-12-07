# -*- coding: utf-8 -*-
"""cells 臂格子**耦合常量**扫描（nc 与 width[] 必须同时改，这是 v804/v808 踩过的坑）。

## 先记住的耦合关系（v735 源码 L2141-2145）

```cpp
const int nc = (a.n > 32768) ? 40 : 80;                 // c5 走 40，c4/c6 走 80
if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }   // 5*4*2=40 / 5*4*4=80
else         { width[0]=(nc==40)?8:16; width[1]=5; width[2]=1; }  // 8*5*1=40 / 16*5*1=80
```
`nc` **必须等于** `width[0]*width[1]*width[2]`，且每维 `≤16`（`freq[16]` 表）。
v804（nc=120）/ v808（nc=48）只改了 `nc`、没改 `width[]` ⇒ 前者多跑 40 个越界格（PASS 但 +40%），
后者漏处理 32 个格的行（**43% 坏槽**）。⇒ 本脚本一次改两个。

## 为什么打「更细的格子」

箱上（48 AIV、20 reps、全 PASS）v735 基线的 nc 对照：
`nc=40`（8×5×1）c4 稠密 **714.7** vs `nc=80`（16×5×1）**655.4** ⇒ 少格更慢。
少一半格 = 建候选少一半，却更慢 ⇒ **精确复核（∝ 每格候选数）才是主成本**，且它随格数下降得比建表快。
⇒ 方向是**更细**，但要测出拐点。箱 48 核与判题 40 核的负载均衡不同，
所以箱上一律取 **48 的整数倍**（1/2/4 轮、无空转），判题机上再取 40 的整数倍。

## 本脚本产出（都只动 DD=2 那两支 + `nc` 常数，一字节新逻辑都没有）

| 包 | cells | width | 箱 48 核轮数 | 判题 40 核轮数 |
|---|---|---|---|---|
| `v811-lat48`  | 48  | 16×3×1 | 1 | — |
| `v812-lat96`  | 96  | 16×6×1 | 2 | — |
| `v813-lat160` | 160 | 16×10×1 | — | 4 |

## 预登记判据

箱上（c4 稠密 `ab24_c4_fp32_20000_6000_64_2` + c6b）：
`time(96)/2 < time(48)/1` ⇒ 细格划算，按外推发 `v813-lat160`；反之 ⇒ 80 已在拐点附近，本族收口。
`c6b` 必须同测且不许慢（它是 ±0.3% 的精确仪器）。

用法: python -X utf8 -B build/cloud24_mklat.py
"""
import hashlib
import pathlib
import shutil

BASE = "v810-rowdma2-nof2"
OLD_NC = "    const int nc = (a.n > 32768) ? 40 : 80;\n"
NEW_NC = "    const int nc = (a.n > 32768) ? 40 : (DD == 2 ? @C@ : 80);\n"
OLD_W = "    else         { width[0]=(nc==40)?8:16; width[1]=5; width[2]=1; }\n"
NEW_W = "    else         { width[0]=(nc==40)?8:16; width[1]=(@C@==160)?10:((@C@==96)?6:((@C@==48)?3:5)); width[2]=1; }\n"

PACKS = ((48, "v811-lat48"), (96, "v812-lat96"), (160, "v813-lat160"))


def main():
    base = pathlib.Path(f"ops/radius/{BASE}")
    for c, name in PACKS:
        dst = pathlib.Path(f"ops/radius/{name}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(base, dst)
        kp = dst / "op_kernel" / "radius.cpp"
        text = kp.read_bytes().decode("utf-8")
        assert text.count(OLD_NC) == 1 and text.count(OLD_W) == 1, (c, text.count(OLD_NC), text.count(OLD_W))
        text = text.replace(OLD_NC, NEW_NC.replace(chr(64)+chr(67)+chr(64), str(c)), 1)
        text = text.replace(OLD_W, NEW_W.replace(chr(64)+chr(67)+chr(64), str(c)), 1)
        out = text.encode("utf-8")
        assert b"\r\n" not in out
        kp.write_bytes(out)
        md5 = hashlib.md5(out).hexdigest().upper()
        w = {48: "16×3×1", 96: "16×6×1", 160: "16×10×1"}[c]
        (dst / "NOTES.md").write_text(
            __doc__.split("用法:")[0].replace('"""cells 臂格子', '# cells 臂格子') +
            f"\n## 本包\n\n- 血统：`{BASE}`\n- 内核 md5 `{md5}`，{len(out)} B\n"
            f"- 唯一变量：DD=2 且 `n<32768` 档 `nc=80 → {c}`，同时 `width[] 16×5×1 → {w}`（乘积必须 = nc）\n"
            "- 生成：`build/cloud24_mklat.py`；**未发**。\n",
            encoding="utf-8", newline="\n")
        print(name, len(out), md5)


if __name__ == "__main__":
    main()
