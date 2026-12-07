import io
s = io.open(r"ops\radius\v373-ntab\op_kernel\radius.cpp", encoding="utf-8", newline="").read()
for pat in ("PipeBarrier<PIPE_ALL>();", "enum { NB = 2048 };", "HardEvent::V_S", "HardEvent::S_V"):
    print("%-28s count=%d" % (pat, s.count(pat)))
# exact context lines of the PIPE_ALL after GatherMask
lines = s.split("\n")
for i, l in enumerate(lines):
    if "PipeBarrier<PIPE_ALL>" in l:
        print("--- L%d ctx:" % (i + 1))
        for j in range(i - 3, i + 4):
            print("   %d %s" % (j + 1, lines[j]))
    if "enum { NB" in l:
        print("=== L%d %s" % (i + 1, l))
