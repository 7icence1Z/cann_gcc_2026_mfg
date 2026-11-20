import io
s = io.open("docs/research/judge_economics_econ2.md", encoding="utf-8").read()
for i, l in enumerate(s.splitlines()):
    if "cannjudge_auth" in l or "auth.txt" in l:
        print("%4d | %s" % (i+1, l.strip()[:180]))
