import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
print("== 环境变量 ==")
print(sorted(set(re.findall(r"RADIUS_[A-Z_]+", s))))
print("== policy 取值 ==")
for m in re.finditer(r"RADIUS_POLICY[^\n]{0,160}", s):
    print("  " + m.group(0)[:160])
print("== 默认 policy ==")
i = s.find("POLICY")
for ln in s[i:i+600].splitlines()[:12]:
    print("  " + ln[:150])
