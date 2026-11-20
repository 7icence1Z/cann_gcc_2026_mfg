import io

AG = "AGENTS.md"
t = io.open(AG, encoding="utf-8", newline="").read()
assert "\r\n" not in t
n = t.count("65%%")
t = t.replace("65%%", "65%")
assert "%%" not in t, t.count("%%")
ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, ctrl
io.open(AG, "w", encoding="utf-8", newline="\n").write(t)
raw = io.open(AG, "rb").read()
print("fixed", n, "| bytes", len(raw), "CRLF", raw.count(b"\r\n"),
      "| headroom 65536:", 65536 - len(raw), " 65141:", 65141 - len(raw))
i = t.find("实测：用例 1 `Pass 47.444")
print(repr(t[i:i + 240]))
