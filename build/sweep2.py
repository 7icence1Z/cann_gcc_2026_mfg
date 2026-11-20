import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
i = s.find("__SEG_ASSIGN__")
while i != -1:
    line_no = s[:i].count("\n") + 1
    print(f"L{line_no}: {s[max(0,i-200):i+200]}")
    print("---")
    i = s.find("__SEG_ASSIGN__", i + 1)
