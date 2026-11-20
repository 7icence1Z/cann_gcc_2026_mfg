import io, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

p = "build/overnight/PRE_REG_1118.md"
lines = open(p, encoding="utf-8", newline="").read().split("\n")

block = []
blocks = 0
bad = 0
for i, ln in enumerate(lines + [""]):
    if ln.startswith("|"):
        block.append((i + 1, ln))
    else:
        if block:
            blocks += 1
            widths = {len(l.split("|")) for _, l in block}
            if len(widths) > 1:
                bad += 1
                print("RAGGED block ending line", block[-1][0], sorted(widths))
                for n, l in block:
                    print("   ", n, l[:60])
            block = []
print(f"tables: {blocks}, ragged: {bad}")
print("lines:", len(lines) - 1)
