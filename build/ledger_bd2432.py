import pathlib, re
p = pathlib.Path(r"build\cb01\root\FIRE_AUTH.md")
t = p.read_text(encoding="utf-8")
t = t.replace("?? `v1700-bd24` ??? | ?? |", "?? `v1700-bd24` ??? | `6b0856ab85ad43bbe0b828cc` |")
t = t.replace("?? `v1700-bd32` ??? | ?? |", "?? `v1700-bd32` ??? | `6b08576685ad43bbe0ba0a74` |")
p.write_text(t, encoding="utf-8", newline="\n")
print("?? remaining:", t.count("??"))
for ln in t.splitlines():
    if "bd24" in ln or "bd32" in ln: print(ln[:150])
