import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n in (159,):
    print(repr(s[n-1]))
print("count case23:", sum(1 for l in s if "case 23" in l))
