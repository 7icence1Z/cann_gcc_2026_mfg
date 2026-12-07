# -*- coding: utf-8 -*-
from pathlib import Path
R = Path(r"D:\cann_gcc_2026_mfg\ops\radius")

n1 = R / "v1611-mruler" / "NOTES.md"
t = n1.read_text(encoding="utf-8")
t = t.replace("- 本包 sid：**未发**", "- 本包 sid：**`6b08070185ad43bbe0d3f58c`**（8/8 Pass，衍生均分 32.51 —— 尺子自带代价，不是提速包）")
t = t.replace("## 门禁", """## 读数（M = 1000，实测）

`[9.208, 6.908, 69.693, 685.337, 275.582, 569.179, 9.475, 7.881]` ⇒ 8/8 Pass，均分 32.51。

⚠️ **单发不可用**：c3 读 −0.06、c5 读 +8.94，而双发差要求 6.87 / 23.0 ⇒ 第 1 发这两格错了。
**必须与 `v1612-mruler2` 取差。** 见 `build/cb01/root/FEASIBLE.md` §7。

## 门禁""")
n1.write_text(t, encoding="utf-8", newline="\n")

n2 = R / "v1612-mruler2" / "NOTES.md"
t2 = n2.read_text(encoding="utf-8")
t2 = t2.replace("# v1611-mruler —— 把 v319 计时尺子改造成 **`m` 尺**",
                "# v1612-mruler2 —— `v1611-mruler` 的 M=2000 复本（`m` 尺第二发）")
t2 = t2.replace("- 本包 sid：**未发**",
                "- 本包 sid：**`6b0807e685ad43bbe0d64c6f`**（8/8 Pass，衍生均分 31.45）")
t2 = t2.replace("## 门禁", """## 唯一变量与读数

相对 `v1611-mruler` **只改 host 一个常数**：`* 1000u` → `* 2000u`。
**内核 `134 100 B` / md5 `B9F4D81772224DCCC26F2C5FDB0D36A0`，与 `v1611` 逐字节相同。**

读数 `[9.247, 7.440, 76.558, 785.578, 298.589, 764.498, 9.380, 7.757]`。

**两发之差（这才是 `m` 的真读数，窗口差最小）：**

| 格 | 第2发 − 第1发 | `Q = m>>9` | `m` |
|---|---|---|---|
| c1 / c2 / c7 / c8 | +0.039 / +0.532 / −0.095 / −0.124 | **0** | 75 / 20（正控 ✅） |
| c3 | +6.865 | 3 | **≈1 792** |
| c4 | +100.241 | 43 | **≈22 272** |
| c5 | +23.007 | 10 | **≈5 376**（对上 `v438` 的 5.1e3 ✅） |
| c6 | +195.319 | 84 | **≈43 264** |

**三路自洽**：c4 第1发 `+100.349` vs 第2发 `+100.241` ⇒ 线性度 **0.999**；
反解每迭代价 **2.331 ns** vs `v534` 标定 **2.333 ns** ⇒ 差 **0.1%**；`m(c5)` 对上独立值 **+5%**。
⇒ 判决（`_feas5.py`）：**c3/c5 的 `tbest` 可达（地板 0.54× / 0.77×）；c4/c6 物理不可行（2.53× / 8.62×）。**
详见 `build/cb01/root/FEASIBLE.md` §7。

## 门禁""")
n2.write_text(t2, encoding="utf-8", newline="\n")

for p in (n1, n2):
    b = p.read_bytes()
    print("%-34s %6d B  CRLF=%d" % (p.parent.name + "/NOTES.md", len(b), b.count(b"\r\n")))
    assert b.count(b"\r\n") == 0
print("OK  sid 已各自归档")
