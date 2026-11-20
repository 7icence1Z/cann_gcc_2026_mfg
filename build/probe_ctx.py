import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
lines = s.split("\n")
def show(label, pat, before=0, after=8):
    idx = [i for i, l in enumerate(lines) if pat in l]
    print("---- %s : 命中 %d 行 %s" % (label, len(idx), [i+1 for i in idx][:6]))
    if idx:
        i = idx[0]
        for j in range(max(0, i-before), min(len(lines), i+after)):
            print("  %4d| %r" % (j+1, lines[j]))
    print()
show("SEG_ASSIGN", "__SEG_ASSIGN__", 0, 4)
show("def run", "def run(cmd", 0, 8)
show("argparse", "add_argument('--half'", 1, 3)
show("makedirs", "os.makedirs(BUILD", 0, 4)
show("do_half guard", "if do_half:", 1, 2)
