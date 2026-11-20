import io
L = io.open("AGENTS.md", encoding="utf-8").read().splitlines()
for i, ln in enumerate(L, 1):
    if ("27/27" in ln) or ("## 1. 开工顺序" in ln) or ("不能当 oracle" in ln) or ("没有公开出处" in ln):
        print("%4d |%s" % (i, ln))
