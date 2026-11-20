import io
p = r"build\cellrank\case1filt.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("import json\nimport os\nimport sys", "import json\nimport os\nimport sys\n\nimport numpy as np")
s = s.replace("""            g = ref.golden(case, BASE)
            tot += len(g)
            for nm in names:
                h = ref.golden(case, nm)
                same = sum(1 for x, y in zip(g, h) if x == y)
                cells[nm] += same""",
"""            g = np.asarray(ref.golden(case, BASE)).reshape(-1)
            tot += int(g.size)
            for nm in names:
                h = np.asarray(ref.golden(case, nm)).reshape(-1)
                cells[nm] += int((g == h).sum())""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
