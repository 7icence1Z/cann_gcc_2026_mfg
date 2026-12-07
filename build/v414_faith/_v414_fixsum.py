import io, re
p = r"build\_v414_faith.py"
s = io.open(p, encoding="utf-8", newline="").read()

old_head = '''    arms = rows[0].get("arms", "AB")
    hdr = "%-4s %-6s %9s" % ("ds", "r", "A_med")'''
new_head = '''    seen = []
    for c in rows[0].get("arms", "AB"):
        if c not in seen:
            seen.append(c)
    arms = seen
    hdr = "%-4s %-6s %9s" % ("ds", "r", "A_med")'''
assert s.count(old_head) == 1
s = s.replace(old_head, new_head)

# arms is now a list of single chars: fix the loops that iterate it
s = s.replace('for a in arms:\n        hdr += " %8s %7s %7s" % (a + "_med", a + "/A", a + "_min")',
              'for a in arms:\n        hdr += " %8s %6s %8s" % (a + "_med", a + "/A", a + "_min")')
s = s.replace('''        for a in arms:
            line += " %8.3f %7.4f %7.3f" % (float(d["med" + a]), float(d["r" + a]),
                                            float(d["min" + a]))''',
              '''        for a in arms:
            line += " %8.3f %6.4f %8.3f" % (float(d["med" + a]), float(d["r" + a]),
                                            float(d["min" + a]))''')

# drop the stale trailing block
stale = '''    for d in rows:
        print("%-4s %-6s d=%s fp16=%s hA=%s hB=%s rc=%s" % (
            d["ds"], d["rtag"], d["d"], d["fp16"], d["hA"], d["hB"], d.get("rc")))
'''
assert s.count(stale) == 1
s = s.replace(stale, "")
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("patched")
