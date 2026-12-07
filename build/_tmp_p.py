import io
p=r"build\v2158_verify.py"
s=io.open(p,encoding="utf-8").read()
a="    nbad = static_gate()"; b="    nbad = static_gate()\n    nopen = 0"
assert s.count(a)==1; s=s.replace(a,b)
c="""    print('RESULT: %s   （%d 项不合格）' % ('PASS' if nbad == 0 else 'FAIL', nbad))"""
d="""    print('RESULT: %s   （%d 项不合格 / %d 项承袭待定 GOLD-OPEN）' % ('PASS' if nbad == 0 else 'FAIL', nbad, nopen))"""
assert s.count(c)==1; s=s.replace(c,d)
e="""    print('      ③ `direct` = 本核实测走进 `RadiusSmallDirect` 的计数（AGENTS §9 ⑳ 的逐核 ok=0/1）。')"""
f="""    print('      ③ `direct` = 本核实测走进 `RadiusSmallDirect` 的计数（AGENTS §9 ⑳ 的逐核 ok=0/1）；')
    print('      ④ `GOLD-OPEN` = `by>1 ∧ bx>1` 一档：本地 golden 表无对应 cell，且 `B==par` 恒 True（承袭父包，不判负）。')"""
assert s.count(e)==1; s=s.replace(e,f)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("patched")
