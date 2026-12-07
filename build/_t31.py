import io, re, sys, os
ROOT = os.path.abspath(".")
sys.path.insert(0, os.path.join(ROOT, "build", "v2202_suite"))
import run_suite as RS
print("=== RS.INJ (%d 项) ===" % len(RS.INJ))
for k, (old, new) in enumerate(RS.INJ):
    tag = re.findall(r"g_[A-Za-z0-9_]+", new)
    print("%2d  %-28s <- %s" % (k, ",".join(sorted(set(tag)))[:28], old[:100].replace("\n", " ")))
print()
print("=== kernel: nb 的计处 ===")
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i, s in enumerate(L, 1):
    if re.search(r"\bnb\s*=|int32_t nb|nb\s*=\s*min", s):
        print("%4d | %s" % (i, s.rstrip()[:170]))
