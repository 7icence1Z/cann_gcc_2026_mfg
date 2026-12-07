import pathlib

ROWS = [
    ("2026-11-24 22:54", "v814-rowfull", "6b05a45b85ad43bbe01bfb2a",
     "9.080 / 7.347 / 72.167 / 696.000 / 321.043 / 421.253 / 9.390 / 7.403",
     "**8/8 Pass prec 1，衍生 32.49（窗口偏好，非机制）**；cells 臂最后一批整行镜像 + 2×DataCopyPad，"
     "比 v810 慢 **+5.6% (c4) / +3.5% (c5)**；c6 不动（armWorth ⇒ c6 走 grid 臂）"),
    ("2026-11-24 23:20", "v817-f2i", "6b05aab985ad43bbe02d94e4",
     "9.193 / 7.067 / 74.023 / 693.287 / 319.559 / 415.879 / 9.567 / 7.757",
     "**8/8 Pass prec 1，衍生 32.22**；`Cast<float→int32>` **真机可用、无 RE**（能力解锁）；"
     "但命中区整段向量镜像 + 每查询 2×DMA 仍比 v810 慢 **+5.2% / +3.0%**"),
    ("2026-11-24 23:36", "v819-nostore-probe", "6b05aeea85ad43bbe038c2c2",
     "c4 643.767（Wrong Answer，precision 0.0035；c5-c8 被平台 Skipped）",
     "**仪器探针（故意不落盘）**：cells 臂最后一批的 `DataCopyPad`×2 + `MTE3_V` 同步整段删掉 ⇒ "
     "c4 **643.767 vs v810 659.090 ⇒ 写回段只值 15 µs ≈ 2.3%**。"
     "⇒ DECOMP「写回 56%」口径**作废**；另记：c4 WA 会让平台把 5-8 全 Skipped（探针只能读到 c4）"),
]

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
