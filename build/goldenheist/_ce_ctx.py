import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
m = open("build/goldenheist/raw/01_msg_compile.txt", encoding="utf-8").read()
for mm in re.finditer(r"radius\.py", m):
    x = mm.start()
    print(repr(m[max(0, x - 200):x + 200]))
    print("---")
print("input occurrences:")
for mm in re.finditer(r"input", m, re.I):
    x = mm.start()
    print(repr(m[max(0, x - 120):x + 120]))
