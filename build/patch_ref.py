import io, sys
P = "tools/radius_ref.py"
s = io.open(P, encoding="utf-8").read()

def sub1(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print("FAIL %s: %d 次" % (tag, n)); sys.exit(1)
    s = s.replace(old, new); print("  ok", tag)

# 1) load_case 的行数：头 3 行 + ptr 两行 = 5 行，然后 2 行 hex
sub1(
'''    with open(path, "r", encoding="utf-8") as f:
        toks = []
        for _ in range(9):
            toks.append(f.readline().split())
    head = toks[0]''',
'''    with open(path, "r", encoding="utf-8") as f:
        head = f.readline().split()
        r_tok = f.readline().split()
        bxby = f.readline().split()
        px_tok = f.readline().split()
        py_tok = f.readline().split()
        xh = f.readline().strip()
        yh = f.readline().strip()
    toks = [head, r_tok, bxby]''',
    "load_case-lines")

sub1(
'''    r = float.fromhex(toks[1][0])
    bx, by = int(toks[2][0]), int(toks[2][1])
    px = np.array([int(v) for v in toks[3][:bx + 1]], np.int64)
    py = np.array([int(v) for v in toks[4][:by + 1]], np.int64)
    xh = f.readline().strip()
    yh = f.readline().strip()
    dt''',
'''    r = float.fromhex(toks[1][0])
    bx, by = int(toks[2][0]), int(toks[2][1])
    px = np.array([int(v) for v in px_tok[:bx + 1]], np.int64)
    py = np.array([int(v) for v in py_tok[:by + 1]], np.int64)
    dt''',
    "load_case-ptrs")

# 2) full 窗下 by_win 无意义 => 不再为 full 生成两份（3 + 6 + 6 = 15 格，无冗余）
sub1(
'''    for w in ("full", "suffix", "closed"):
        for e in ("none", "global", "local"):
            for bw in ("empty", "clamp"):
                out.append({''',
'''    for w in ("full", "suffix", "closed"):
        for e in ("none", "global", "local"):
            # full 窗不看批号 ⇒ by_win 对它无意义，不要生成两份重复格
            for bw in (("empty",) if w == "full" else ("empty", "clamp")):
                out.append({''',
    "matrix-dedup")

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("radius_ref.py 修补完成")
