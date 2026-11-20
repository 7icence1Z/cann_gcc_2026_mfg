import io, sys
P = "tools/shots.py"
s = io.open(P, encoding="utf-8").read()

old = '''def _fmt(r):
    cs = r.get("cases") or []
    out = []
    for i in range(2):
        if i < len(cs):
            t = cs[i]["time_us"]
            out.append("%s %.3fus" % (cs[i]["status"], t) if t is not None
                       else cs[i]["status"])
        else:
            out.append("-")
    return out'''
new = '''def _fmt(r):
    """一个用例读数的标准写法：状态 + precision + 耗时（缺哪项就省哪项）。"""
    cs = r.get("cases") or []
    out = []
    for i in range(2):
        if i < len(cs):
            c = cs[i]
            st = {"Pass": "Pass", "Wrong Answer": "WA"}.get(c["status"], c["status"])
            bits = [st]
            if c.get("prec") is not None:
                bits.append("prec=%.5g" % c["prec"])
            if c.get("time_us") is not None:
                bits.append("%.3fus" % c["time_us"])
            out.append(" ".join(bits))
        else:
            out.append("-")
    return out'''
assert s.count(old) == 1
s = s.replace(old, new)

old2 = '''    if a.tsv:
        io.open(SHOTLOG, "w", encoding="utf-8", newline="\\n").write("\\n".join(tsv) + "\\n")
        print("\\n已重写 %s（%d 行）" % (os.path.relpath(SHOTLOG, ROOT), len(tsv) - 1))
    return 0'''
new2 = '''    if a.tsv:
        io.open(SHOTLOG, "w", encoding="utf-8", newline="\\n").write("\\n".join(tsv) + "\\n")
        print("\\n已重写 %s（%d 行）" % (os.path.relpath(SHOTLOG, ROOT), len(tsv) - 1))
    if a.md:
        md = os.path.join(ROOT, "ops", "radius", "SHOTS.md")
        body = ["<!-- AUTO-SHOTS-BEGIN 由 tools/shots.py table --md 生成，勿手改 -->",
                "| variant | sid | 用例1 | 用例2 |", "|---|---|---|---|"]
        for v, s2, st, c1, c2 in rows:
            body.append("| `%s` | `%s` | %s | %s |" % (v, s2, c1, c2))
        body.append("<!-- AUTO-SHOTS-END -->")
        txt = rd(md)
        b, e = "<!-- AUTO-SHOTS-BEGIN", "<!-- AUTO-SHOTS-END -->"
        if b in txt and e in txt:
            pre = txt.split(b)[0]
            post = txt.split(e, 1)[1]
            txt = pre + "\\n".join(body) + post
        else:
            txt = txt.rstrip() + "\\n\\n## 补录：按提交号从判题 API 回填（权威）\\n\\n" + "\\n".join(body) + "\\n"
        io.open(md, "w", encoding="utf-8", newline="\\n").write(txt)
        print("已更新 %s 的自动块（%d 炮）" % (os.path.relpath(md, ROOT), len(rows)))
    return 0'''
assert s.count(old2) == 1
s = s.replace(old2, new2)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("shots.py: 加入 precision 列 + SHOTS.md 自动块")
