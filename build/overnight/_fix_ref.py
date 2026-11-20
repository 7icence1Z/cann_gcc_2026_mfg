import io, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

p = "build/overnight/PRE_REG_1118.md"
s = open(p, encoding="utf-8", newline="").read()
old = "（`N` 的构造见 §5）"
assert old in s, "anchor not found"
s = s.replace(old, "（`N` 的构造见 §6）", 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
b = s.encode()
print("CRLF", b.count(b"\r\n"), "bytes", len(b), "lines", s.count("\n"))
