# -*- coding: utf-8 -*-
"""把 build/_v549ab/_portal_append2.md 追加到 PORTAL_STATE.md（append-only，前缀逐字节保留）。"""
import hashlib
import io
import sys

sys.stdout.reconfigure(encoding="utf-8")

PS = "build/devlab/notes/PORTAL_STATE.md"
AP = "build/_v549ab/_portal_append2.md"

old = io.open(PS, "r", encoding="utf-8", newline="").read()
add = io.open(AP, "r", encoding="utf-8", newline="").read()
if "⑮ c1 五段递减链" in old or "⑭ 「命中读出向量化」" in old:
    print("ALREADY PRESENT -- abort")
    sys.exit(1)
mo = hashlib.md5(old.encode("utf-8")).hexdigest()
new = old + ("" if old.endswith("\n") else "\n") + add
io.open(PS, "w", encoding="utf-8", newline="").write(new)
chk = io.open(PS, "r", encoding="utf-8", newline="").read()
assert chk.startswith(old), "PREFIX CHANGED"
print("old %d B md5 %s" % (len(old.encode("utf-8")), mo))
print("new %d B md5 %s  prefix_ok=%s" % (
    len(chk.encode("utf-8")),
    hashlib.md5(chk.encode("utf-8")).hexdigest(),
    chk.startswith(old),
))
