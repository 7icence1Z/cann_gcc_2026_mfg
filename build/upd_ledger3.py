import io
p = "ops/radius/LEDGER.md"
t = io.open(p, encoding="utf-8").read()
add = """
## 02:35 追加：v116 / v118 两枪真机 —— 排除法把"号轴"逼到 y 坐标系

| 变体 | 语义 | 用例 1 | 用例 2 prec | 判读 |
|---|---|---|---|---|
| v116-suffixlocalj | v84 窗 + `out[1] = j - px[b]` | Pass 49.473 µs | **0.43125** | 位置命中率从 70% 崩到 ~9.5%，但**没归零** |
| v118-ringsweep | v84 窗 + 环形（`[px[b],n)` 后回卷 `[0,px[b])`） | Pass 52.501 µs | **0.38750** | 环形否定：多出来的命中不是 golden 想要的 |

**两条硬结论**

1. **局部号轴没死透，只是缺了平移量。** v116 只剩 9.5% 命中，唯一能剩下来的解释是
   `px[b] == 0` 的批（首批）上 `j-px[b] ≡ j` ⇒ golden 的 `out[1]` 落在全局 `j` 与纯批内号之间。
2. **命中数轴排除。** v118 把"少 330 个命中"的缺口用回卷补上，读数反而从 3210 掉到 1860
   ⇒ 缺口方向判断作废（`row0` 的 1890 是 `K=32` 饱和值，`Σ|F_o-F_g|` 推不出方向）。**不要再造"补命中"的变体。**

⇒ 下一枪 `v120-yframej`：`out[1] = j - px[b] + py[b]`（把 x 批局部号搬进 y 批起点）。
`px[b]==py[b]` 的批化简为全局 `j`（v84 的 70% 来源），`py[b]==0` 的首批化简为纯批内号（v116 的 9.5% 来源）。
"""
if "v118-ringsweep | v84" not in t:
    t = t.rstrip("\n") + "\n" + add
    io.open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("appended, now", len(t.splitlines()), "lines")
else:
    print("already there")
