import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
p = r"C:\Users\Lenovo\AppData\Local\Temp\dsh-spill-8HmhDI\session-c6c39f4157a0\263f4f0423ff-web_fetch.txt"
s = open(p, encoding="utf-8", errors="replace").read()
key = '"problem":"radius"'
i = s.find(key)
print("idx", i, "len", len(s))
if i >= 0:
    print(s[max(0, i - 300):i + 1800])
