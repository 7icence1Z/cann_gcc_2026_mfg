"""把 v741 的判题读数写进 build/shotlog.tsv（三要素：时刻 / sid / 逐格 µs + 判据）。"""
import pathlib

ROW = ("2026-11-24 11:07:33\t"
       "v741-gridnocheck\t"
       "6b05005085ad43bbe073cacf\t"
       "9.097 / 7.423 / 69.639 / 1302.202 / 908.093 / 417.646 / 9.507 / 7.943\t"
       "**8/8 Pass，判据全负（回滚 v735）**：变量 = `armWorth=false`（不走 cells 臂）+ `segGate && k<64`。"
       "**c4 636.308→1302.202（+105%）、c5 312.712→908.093（+190%）**，两格都精确回到 v648（1301.435 / 905.759）"
       "⇒ 三件事被钉死：① 判题机上「段压实开/关」对 c4/c5 **零影响**（v648 与 v741 差 2 KB 代码、读数差 0.06%/0.26%）；"
       "② grid 臂本身在判题机就要 1302/908，cells 臂的 636/313 是**真算法优势 2.05×/2.90×**，不是窗口；"
       "③ 910B2 devlab 对 cells 臂的机器系数是 3.5×（同形 devlab 2235 vs 判题 636），对 grid 臂是 1.09×"
       "⇒ **devlab 的 cells 臂读数不能用来预测判题机**，只有 grid 臂能。均分 30.73（同刻 tbest 下 v735=32.31）\t"
       "v735复测④(09:19, 32.33)")

p = pathlib.Path("build/shotlog.tsv")
raw = p.read_bytes()
# 既有台账是 LF/CRLF 混排（32 处 CRLF 全是历史行）⇒ 只追加，不改动已有字节
if not raw.endswith(b"\n"):
    raw += b"\n"
before = raw.count(b"\n")
raw += (ROW + "\n").encode("utf-8")
p.write_bytes(raw)
print("rows before=%d after=%d" % (before, raw.count(b"\n")))
