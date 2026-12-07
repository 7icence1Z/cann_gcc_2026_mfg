# -*- coding: utf-8 -*-
"""11-25 夜班台账：幂等追加。"""
import pathlib

ROWS = [
    ("2026-11-24 23:58", "v835-probe-nostore", "6b05b44085ad43bbe046cee0",
     "9.083 / 7.433 / 70.221 / 641.510 / - / - / - / -（c4 WA prec=0.919325，c5-c8 Skipped）",
     "**决定性探针**：只删 `RadiusCellExact` 两行标量 GM 存（`a.o0[...]=i` / `a.o1[...]=id`），"
     "标量读与全部控制流一字不动（precision 0.919 ⇒ 分支确实执行）。"
     "c4 **641.510 vs 同窗口 v810 659.090 ⇒ 只快 17.6 µs = 2.7%**，而本发 c1/c2/c3 也整体快 2~3%（窗口漂移）"
     "⇒ **写回实价 ≈ 2%**。DECOMP「写回 56%」在判题机上**整条作废**（千域云 40 reps 局部口径）；"
     "c4 的 ~640 µs 只能落在「精确复核内层 + 查询→格分类 + 建候选」"),
]


def main():
    p = pathlib.Path("build/shotlog.tsv")
    text = p.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    for t, pkg, sid, res, note in ROWS:
        if sid in text:
            print("skip (already logged)", sid)
            continue
        text += "\t".join([t, pkg, sid, res, note]) + "\n"
        print("added", sid)
    p.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
