import io
p=r"build\v2158_verify.py"
s=io.open(p,encoding="utf-8").read()
old="""    'Duplicate(o1i[rowOff + (uint32_t)tot2], (int32_t)-1, (uint32_t)(kk8 - tot2));':
        ('GATED', 'rowOff+tot2；tot2 = ch+nb+nc 由 alOK 闸'),"""
new="""    'Duplicate(o1i, (int32_t)-1, (uint32_t)tot8i);':
        ('STRUCT', 'dst = o1i 基址 + 0；len = tot8i = nq*kk8'),"""
assert s.count(old)==1
s=s.replace(old,new)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
