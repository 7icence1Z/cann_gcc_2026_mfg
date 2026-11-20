import io
import re

AG = "AGENTS.md"
t = io.open(AG, encoding="utf-8", newline="").read()
assert "\r\n" not in t

OLD = "（第 47 炮，仍 47/50）"
NEW = "（第 47 炮，额度已用 47、剩 3）"
assert t.count(OLD) == 1
t = t.replace(OLD, NEW)

ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, ctrl
io.open(AG, "w", encoding="utf-8", newline="\n").write(t)

raw = io.open(AG, "rb").read()
print("bytes", len(raw), "| CRLF", raw.count(b"\r\n"),
      "| headroom 65536:", 65536 - len(raw), " 65141:", 65141 - len(raw))

# 交接面一致性体检
m = re.search(r"^# 🟣.*$", t, re.M)
print("HDR:", m.group(0)[:120])
for pat in ["89 炮", "89/89", "当日 47 炮", "47/50（截至 20:20:36", "剩 3 次",
            "0.325", "65%", "6afd981485ad43bbe02e7940", "G = F − 0.35E"]:
    print(f"  {pat!r:34} -> {t.count(pat)}")
print("  '仍 47/50' ->", t.count("仍 47/50"), "| '%%' ->", t.count("%%"))
