import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
i = s.find("case 21:")
print(repr(s[i-10:i+60]))
j = s.find("pyslice")
print("pyslice present:", j != -1)
