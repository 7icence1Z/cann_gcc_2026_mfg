import io, re, os
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
if "'capfill': 22" not in t:
    if "'closedg': 21," not in t:
        raise SystemExit("no closedg map")
    t = t.replace("'closedg': 21,", "'closedg': 21, 'capfill': 22,", 1)
    m = re.search(r"choices=\[[^\]]*\]", t)
    s = m.group(0)
    assert "'closedg'" in s, s[:200]
    t = t.replace(s, s.replace("'closedg'", "'closedg', 'capfill'"), 1)
    io.open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("map ok", os.path.getsize(p))
else:
    print("already")
