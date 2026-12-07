"""Point the handoff brief at the committed mirror (2_roxy/qianyucloud) instead of
the .gitignore'd build/cloud working copy."""
import pathlib

p = pathlib.Path("2_roxy/ASTRA_BRIEF_1124.md")
text = p.read_text(encoding="utf-8", newline="")
pairs = [
    ("**完整手册见 `build/cloud/QIANYU.md`**", "**完整手册见 `2_roxy/qianyucloud/QIANYU.md`**"),
    ("用 `build/cloud/oracle_x.py`（精确 r）", "用 `2_roxy/qianyucloud/oracle_x.py`（精确 r）"),
    ("详见 `build/cloud/DECOMP_1124.md`", "详见 `2_roxy/qianyucloud/DECOMP_1124.md`"),
    ("- 本轮我留下的新东西：`build/cloud/**`", "- 本轮我留下的新东西：`2_roxy/qianyucloud/**`"),
]
for old, new in pairs:
    assert text.count(old) == 1, (old, text.count(old))
    text = text.replace(old, new)
assert "\r\n" not in text
p.write_text(text, encoding="utf-8", newline="")
print("ASTRA_BRIEF_1124.md", len(text.encode()), "B ok")
