import io
p="build/v2163_patch.py"
s=io.open(p,encoding="utf-8").read()
s=s.replace('''for bad, why in (("Or<uint16_t>", "刀 1 残留"), ("Or(o0i", "刀 1 残留"), ("ReinterpretCast<uint16_t>", "刀 1 残留"),
                 ("qvi", "刀 1 残留"), ("fti", "刀 1 残留"), ("Adds(d2", "刀 1 残留")):''',
'''for bad, why in (("Or(", "刀 1 残留"), ("qvi", "刀 1 残留"), ("fti", "刀 1 残留"),
                 ("o0i.template ReinterpretCast<uint16_t>", "刀 1 残留"), ("Adds(d2", "刀 1 残留")):''')
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("patched")
