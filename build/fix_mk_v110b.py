import io
from pathlib import Path
p = Path("build/mk_v110.py")
t = io.open(p, encoding="utf-8").read()
old = """        if (pass == 0 && fullEnd == n) { break; }                        // \u65e0\u6b8b\u5757\u5219\u4e0d\u8dd1 pass1 \u4e4b\u5916\u7684\u6d3b
    }"""
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "        }\n    }", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("pass-loop closed into single loop")
