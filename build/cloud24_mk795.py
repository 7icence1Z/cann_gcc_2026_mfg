# -*- coding: utf-8 -*-
"""[v795/v796] cells 臂格数：**写回消失后成本结构变了，nc 最优点会移动**（纯常量，一字节逻辑不动）。

## 依据

- `[机]` v794 真机（同 run A/B/A）：判题同型 c4 `385.0 → 230.4 µs`、c5 `418 → 269.5`。
  ⇒ 写回那 55% 已经被预填吃掉，剩下的份额变成 **建候选（∝ n·ceil(nc/40) 遍点扫）+ 精确复核（∝ mn/nc）**。
- `[判]` v733/v734 的判题读数（**写回还在时**）：c4 `nc=40` 714.664 / `nc=80` **655.416**；
  c5 `nc=40` **317.146** / `nc=80` 371.144。那时写回与两者同权 ⇒ **此刻不能再假设 c4 仍偏爱 80**。
- `[码]` `nc=40` 时 `ceil(nc/40)=1`（点扫 1 遍），`nc=80` 时 2 遍 ⇒ 建格成本翻倍；
  而精确复核成本 ∝ `1/nc` 减半。两者此消彼长，写回退出分母后交点右移。

## 本包

- `v795-cellsfill-nc40`：`nc` 恒 40（DD3 5×4×2 / DD2 8×5×1）
- `v796-cellsfill-nc80`：`nc` 恒 80（DD3 5×4×4 / DD2 16×5×1）

只改 `RadiusQueryCells` 里 `const int nc = ...` 这一行的右值。宽度表本来就是按 `nc==40` 二分的，不动。

## 预登记判据

真机判题同型 fixture：c4-like（fp32 20000/6000/64 D2 r≤0.126）与 c5-like（fp16 61440/5100/64 D3）
在 `v794` 基线上 **再降 ≥8%** 才值得发炮；两型方向不一致时按 `n>32768` 分别取（这本来就是 v735 的形态）。

用法: python -X utf8 -B build/cloud24_mk795.py
"""
import hashlib
import pathlib
import shutil

BASE = "v794-cellsfill2"
OLD = "    const int nc = (a.n > 32768) ? 40 : 80;"
CASES = [("v795-cellsfill-nc40", "    const int nc = 40;", "nc 恒 40（点扫 1 遍，精确复核摊更多候选）"),
         ("v796-cellsfill-nc80", "    const int nc = 80;", "nc 恒 80（点扫 2 遍，精确复核候选减半）")]


def main():
    for new, repl, why in CASES:
        src = pathlib.Path(f"ops/radius/{BASE}")
        dst = pathlib.Path(f"ops/radius/{new}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        kp = dst / "op_kernel" / "radius.cpp"
        raw = kp.read_bytes()
        assert b"\r\n" not in raw
        text = raw.decode("utf-8")
        assert text.count(OLD) == 1, text.count(OLD)
        text = text.replace(OLD, repl, 1)
        out = text.encode("utf-8")
        kp.write_bytes(out)
        assert out.count(b"\r\n") == 0
        md5 = hashlib.md5(out).hexdigest().upper()
        (dst / "NOTES.md").write_text(
            f"# {new}\n\n"
            f"- 血统：`{BASE}`（v794 已实测 cells 档写回 −40% / −36%；→ 本包 `{md5}`，{len(out) - len(raw):+d} B）。\n"
            f"- **唯一变量**：`RadiusQueryCells` 里 `const int nc = (a.n > 32768) ? 40 : 80;` → `{repl.strip()}`，"
            f"即 **{why}**。宽度表按 `nc==40` 二分，本来就是这对值，不动。\n"
            f"- 为什么现在试：`[判]` v733/v734 的 nc 判题读数是在**写回仍占 55%** 时量的；v794 把写回打掉后，"
            f"建候选（∝ n·ceil(nc/40)）+ 精确复核（∝ mn/nc）成了全部成本，交点必然移动。\n"
            f"- 预登记判据：判题同型 fixture 在 v794 上再降 ≥8% ⇒ 发炮；否则作废（并记「写回退出后 nc 不动」）。\n"
            f"- 未发（等真机 A/B）。\n",
            encoding="utf-8", newline="\n")
        print(f"{new} md5 {md5} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
