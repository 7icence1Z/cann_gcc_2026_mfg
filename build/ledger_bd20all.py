import pathlib
p = pathlib.Path(r"build\cb01\root\FIRE_AUTH.md")
t = p.read_text(encoding="utf-8")
row = "| 13 | **`v1702-bd20all`** | **用户本轮原话「发」** \u2014\u2014 \u8986\u76d6 `v1702-bd20all`\uff08`cap` \u5168\u5c40\u94b3\u5230 20\uff0cc3\u2013c6 \u4ece 40 \u4e0b\u5230 20\uff09\u8fd9\u4e00\u53d1 | \u5f85\u53d1 |\n"
anchor = "| \u2014 | `v1614-cellnq96` |"
assert anchor in t
t = t.replace(anchor, row + anchor, 1)
p.write_text(t, encoding="utf-8", newline="\n")
print("ok", t.count("\u5f85\u53d1"))
