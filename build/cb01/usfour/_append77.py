import io, sys
p = r"build/cb01/usfour/NOTES.md"
t = io.open(p, encoding="utf-8", newline="").read()
old = "**这是最便宜的下一个 grep**。"
new = """**已于 L1790–1791 查过**：`rb = a.px[xb]`、`n0 = rb & ~7`、`head = rb - n0`；
   c1 是单批 ⇒ `px[0] = 0`（题面 L267/L268 钉死）⇒ `n0 = head = 0` ⇒ `rot=1` 段恒空 ⇒ **无第二条 pass**，
   且本机判题形态插桩 `blk = 20`（20 核）= **1 块/核** ⇒ 实测一致（`lay1483_v1483J_b20.txt` 第 4 行）。
   ⚠️ 但 **c2/c8 的 `seg` 形态下同一插桩也给 `blk = 20`**（本机 fixture 的 `bx/by` 未必等于判题形态）⇒
   **"影子 pass"（每批一次 `Gather`+整条查询链）在 c2/c8 上仍可能是那 `+1 200` 未定位项的量级，未核、不许外推。**"""
assert t.count(old) == 1, t.count(old)
t = t.replace(old, new)
add = """
### 7.7 插桩交叉核对（`lay1483_v1483J_b20.txt`，判题形态 6 例）

| 格 | `al` | `nqMax` | `frm` | `nf3/nf4` | `blk` | 与本文件的关系 |
|---|---|---|---|---|---|---|
| c1 | 448 | 4 | 20 | 5 / 15 | 20 | **帧内查询数 = (5×3 + 15×4)/20 = 3.75** ✅ 摊销分母坐实 |
| c7 | 448 | 4 | 20 | 5 / 15 | 20 | 同 c1（同 shape） |
| c2 | 448 | **1** | 20 | 20 帧 `nf1` | 20 | **1 查询/核**，`prep` 摊不掉 ✅ |
| c8 | 448 | **1** | 20 | 20 帧 `nf1` | 20 | 同上 |

⇒ `BODY2.md` §3.2 的 `÷3.75` 与 §6 的"每核 1 条查询"都是**插桩实测**，不是从 `m/B` 推的。
"""

t2 = t + add
assert "\r\n" not in t2
with io.open(p, "w", encoding="utf-8", newline="\n") as f:
    f.write(t2)
b = open(p, "rb").read()
print("bytes", len(b), "CRLF", b.count(b"\r\n"))
txt = b.decode("utf-8")
print("ctrl", [hex(ord(c)) for c in txt if ord(c) < 32 and c not in "\n\t"])
print("has77", "### 7.7" in txt, "hasBlk", "blk = 20" in txt)
