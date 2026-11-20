import io, sys
P = "tools/shots.py"
s = io.open(P, encoding="utf-8").read()
old = '''    for line in out.splitlines()[1:]:
        if not line.strip():
            continue'''
new = '''    for line in out.splitlines()[1:]:
        if not line.strip() or "time_us" in line:
            continue'''
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("解析器已修：跳过表头")
