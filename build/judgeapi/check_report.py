# -*- coding: utf-8 -*-
"""Self-check of build/judgeapi/REPORT.md: line endings, control chars, secrets.

Read-only.  Exits non-zero if anything is wrong.
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = Path("build/judgeapi/REPORT.md")
b = P.read_bytes()
t = b.decode("utf-8")
ok = True


def chk(cond, msg):
    global ok
    print(("  OK   " if cond else "  FAIL ") + msg)
    ok = ok and cond


print("== %s  %d B  %d lines ==" % (P.name, len(b), t.count("\n")))
chk(b"\r\n" not in b, "no CRLF (windows artifacts)")
chk(b"\r" not in b, "no bare CR")
bad = [(i, hex(ord(c))) for i, c in enumerate(t) if ord(c) < 0x20 and c not in "\n\t"]
chk(not bad, "no control chars (found %d)" % len(bad))
chk(t.endswith("\n"), "ends with a newline")

# secrets: never print them, only assert absence
secret = Path(".secret/auth.txt")
if secret.exists():
    tok = secret.read_text(encoding="utf-8", errors="replace").strip()
    tok = tok.split(":", 1)[-1].strip() if tok.lower().startswith("cookie") else tok
    if tok:
        chk(tok not in t, "auth token value absent (%d chars)" % len(tok))
        for seg in tok.split("."):
            if len(seg) > 12:
                chk(seg not in t, "token segment absent (%d chars)" % len(seg))
for pat, nm in ((r"eyJ[A-Za-z0-9_-]{10,}", "base64-json blob"),
                (r"[\w.+-]+@[\w-]+\.[\w.]{2,}", "e-mail address"),
                (r"\b1[3-9]\d{9}\b", "CN mobile number")):
    m = re.findall(pat, t)
    chk(not m, "no %s (%d hits)" % (nm, len(m)))

print("\n== mandate words present ==")
for w in ("not fetched", "[推断]", "<REDACTED>", "没有发过任何一炮"):
    chk(w in t, "mentions %r" % w)
sys.exit(0 if ok else 1)
