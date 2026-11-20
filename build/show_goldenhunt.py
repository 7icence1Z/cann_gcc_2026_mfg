import io, re, os
for f in ["build/goldenhunt/ops-gnn-test-radius.py"]:
    L = io.open(f, encoding="utf-8").read().splitlines()
    print("== %s  (%d lines)" % (f, len(L)))
    for i, ln in enumerate(L, 1):
        if re.search(r"impl|golden|import|def |torch\.allclose|precision|compare", ln):
            print("%4d  %s" % (i, ln.rstrip()[:150]))
