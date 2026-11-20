import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = """    seg_on = 1 if (a.seg or os.environ.get('RADIUS_SEG', '').lower() in ('1', 'true', 'yes')) else 0"""
assert s.count(old) == 1
new = old + """
    # [v60] RADIUS_FULLSKIP=1: 全量窗 + ign 时全局 j==i 剔除（v60 的语义），
    #   其余字段仍按 G_SEG=1 与 op_host/SetTiling 对齐 ⇒ 配 RADIUS_POLICY=full 应当全绿。
    fullskip = os.environ.get('RADIUS_FULLSKIP', '').lower() in ('1', 'true', 'yes')"""
s = s.replace(old, new, 1)

old2 = """                    .replace('__SEG_ASSIGN__', 'a.seg = c.ign;' if seg_on else ';'))"""
assert s.count(old2) == 1
new2 = """                    .replace('__SEG_ASSIGN__', (('a.seg = 0;' if fullskip else 'a.seg = c.ign;') if seg_on else ';')))"""
s = s.replace(old2, new2, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched", len(s))
