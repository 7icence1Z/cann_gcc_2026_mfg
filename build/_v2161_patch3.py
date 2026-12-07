import io
p = "ops/radius/v2161-c4-vecfold/NOTES.md"
s = io.open(p, encoding="utf-8").read()
rep = [
 ("`8379370a` (前 8 位)，327 138 B，CRLF 0，5 910 行",
  "`858e0c1486008138c828b9e4026771f0`，328 122 B，CRLF 0，5 916 行"),
 ("| 4 文件合计 | **354 931 B** < 390 000 B \u2713 |",
  "| 4 文件合计 | **355 915 B** < 390 000 B \u2713 |"),
 ("**3 处折叠，共 5 个补丁点，166 增 14 删**",
  "**3 处折叠，共 5 个补丁点，175 增 14 删**"),
 ("### \u2460 距离链广播减（L4923\u20134951，父包 L4839\u20134842）",
  "### \u2460 距离链广播减（`if (vf1)` 在 L4923，父包 L4839\u20134842）"),
 ("### \u2462 `ignSame` 广播减（L4952\u20134983，父包 L4848\u20134852）",
  "### \u2461 `ignSame` 广播减（`if (vf2)` 在 L4952，父包 L4848\u20134852）"),
 ("### \u2462 `GatherMask` 后的 16 次窄 `Cast` \u2192 宽 `Cast` + 跨步 64 位写回（L4987\u20135060, 5146\u20135210，父包 L4884\u20134895）",
  "### \u2462 `GatherMask` 后的 16 次窄 `Cast` \u2192 宽 `Cast` + 跨步 64 位写回（父包 L4884\u20134895）\n\n补丁点：L4987 \u2462 标题 / **L4988** `if (!vf3)` \u5305\u4f4f\u7236\u5305\u7684 `Duplicate(u.row32,-1,nb*kk8)` / **L5013\u3001L5019** \u5305\u4f4f\u7a84 `Cast` \u4e0e `PipeBarrier` / **L5024** \u5bbd `Cast` / **L5146\u3001L5150** \u5305\u4f4f int64 \u62d3\u5bbd\u4e0e `V_MTE3` flag / **L5163\u20135167** \u8de8\u6b65\u5199\u56de\uff08`hh = tq & (rfG3-1)`\uff09\u3002"),
 ("### 平铺块与下标表：**每格建一次**（L5024\u20135060，`bool vtile` 在 L4803）",
  "### 平铺块与下标表：**每格建一次**（`bool vtile` 在 L4803，建块 `if (vfold && !vtile)` 在 L4889\u20134922）"),
]
for a, b in rep:
    if a not in s:
        print("MISS:", a[:60])
    s = s.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("done")
