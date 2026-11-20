import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
i = s.index("if (cnt >= (capf")
print(s[max(0,i-700):i+500])
