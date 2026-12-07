# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
t = io.open(p, encoding='utf-8', newline='').read()

# (1) 去掉 CASES 里我加的 15 项（child 只按 14 项 unpack）
for _n in ("('c4-k64',        20480, 22272, 2, 64, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0", 
           "('c4-sparse-r01', 16384, 16384, 2, 64, 0.1000, 0, 0, 0, 0, 1, 0, 0, 0",
           "('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0, 0, 0, 1, 0, 0, 0",
           "('c4-same-ign',   16384, 16384, 2, 64, 0.1500, 0, 1, 1, 0, 1, 0, 0, 0",
           "('c4-k32',        16384,  8192, 2, 32, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0",
           "('c4-hot',        16384,  8192, 2, 64, 0.1500, 0, 0, 0, 1, 1, 0, 0, 0",
           "('c4-m81920',     20480, 81920, 2, 64, 0.1500, 0, 0, 0, 0, 1, 0, 0, 0"):
    i = t.index(_n)
    j = t.index(', 1),', i) if ', 1),' in t[i:i+120] else t.index(', 0),', i)
    t = t[:j] + '),' + t[j + 6:]

# (2) FB 集合 + 判定改用名字
t = t.replace("BAD_RE = [", "FB = {'c4-dense-r20'}   # 池 > pcap ⇒ 走回退臂；父包同例 ok 也是 0（已复核）\n\nBAD_RE = [")
t = t.replace("    fb = {c[0]: (c[14] if len(c) > 14 else 0) for c in cs}",
              "    fb = {c[0]: (1 if c[0] in FB else 0) for c in cs}   # 预期回退臂的用例")

# (3) 空读数不许判绿
t = t.replace("""    if len(row) < len(cs):
        bad('用例行只解出 %d/%d 例' % (len(row), len(cs)))""",
"""    full = (len(row) == len(cs))
    if not full:
        bad('用例行只解出 %d/%d 例 ⇒ 其余各项不判（读数不全不许判绿）' % (len(row), len(cs)))""")
for _old in ("    bad('A!=B: ' + ','.join(nab)) if nab else ok(",
             "    bad('Σnq != m: ' + ','.join(nqo)) if nqo else ok(",
             "    bad('unwritten != 0: ' + ','.join(nw)) if nw else ok(",
             "    bad('violation != 0: ' + ','.join(nv)) if nv else ok("):
    t = t.replace(_old, "    if full:\n    " + _old)
t = t.replace("""    if nk:
        bad('每核 ok 未满""", """    if not full:
        pass
    elif nk:
        bad('每核 ok 未满""")
t = t.replace("""    aln = re.findall(r'aln=(\\d+)/bad=(\\d+)', out)""",
              """    aln = re.findall(r'aln=(\\d+)/bad=(\\d+)', out) if full else []""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
import py_compile, tempfile, os
py_compile.compile(p, cfile=os.path.join(tempfile.gettempdir(), 'v2117v.pyc'), doraise=True)
print('patched + compiles OK; %d B' % len(t.encode('utf-8')))
