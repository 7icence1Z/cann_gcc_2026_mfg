import io
p=r"build\v2158_verify.py"
s=io.open(p,encoding="utf-8").read()
s=s.replace("""    'Duplicate(o1i, (int32_t)-1, (uint32_t)tot8i);':
        ('STRUCT', 'dst = o1i 基址 + 0；len = tot8i = nq*kk8'),""",
"""    'Duplicate(o1i[(uint32_t)(q0 * kk8)], (int32_t)-1, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8；len = rem*kk8i'),""")
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("tab ok")
