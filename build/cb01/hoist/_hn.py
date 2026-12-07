import re, sys
sys.stdout.reconfigure(encoding="utf-8")
t = open(r"ops/radius/v1445-hoist/NOTES.md", encoding="utf-8").read()
print("汉字 =", len(re.findall(r"[\u4e00-\u9fff]", t)), " 上限 3000")
print("节标题：", re.findall(r"^## .*", t, re.M).__len__(), "个")
for m in re.findall(r"^## .*", t, re.M): print("   ", m)
