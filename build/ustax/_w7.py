import pathlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\REPORT.md")
s = p.read_text(encoding="utf-8")
old = "⇒ **可归因的源级税 = 0**；`v2323` 那次 +13.7 KB 合并带来的**代码体积税**最多 **+0.081 µs**（按 `AGENTS §0.5` 第 2 条\n`0.005 µs/KB`），且它摊在 6 条互不相干的改动上，**没有任何单条改动可以单独回退把它拿回来**。"
new = ("⇒ **可归因的源级税 = 0**；`v2323` 那次合并带来的**代码体积税**最多 **+0.081 µs/格**（+16 167 B × `0.005 µs/KB`，\n"
       "`AGENTS §0.5` 第 2 条），而它摊在 **24 个 hunk / 4 组互不相干的改动**上（T3+T4+T5），\n"
       "**没有任何单条改动可以单独回退把它拿回来**。")
assert old in s
s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")
