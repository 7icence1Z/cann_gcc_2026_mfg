# -*- coding: utf-8 -*-
import io
p = "build/cb01/stacker/lay_all.py"
t = io.open(p, encoding="utf-8").read()
subs = [
    ("raw, err = ab.run(exe, c, out, 40)", "raw, err = ab.run(exe, c, out, bn)"),
    ('fn_out = os.path.join(HERE, "lay_%s.txt" % tag)',
     'fn_out = os.path.join(HERE, ("lay_%s.txt" % tag) if bn == 40 else ("lay_%s_b%d.txt" % (tag, bn)))'),
    ("kernel md5=%s  %d B  tag=%s  bn=40  anchors=%s",
     "kernel md5=%s  %d B  tag=%s  bn=%d  anchors=%s"),
    ("os.path.getsize(kernel), tag,", "os.path.getsize(kernel), tag, bn,"),
]
for a, b in subs:
    assert t.count(a) == 1, (a, t.count(a))
    t = t.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
