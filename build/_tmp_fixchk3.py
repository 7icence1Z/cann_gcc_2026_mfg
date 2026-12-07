import io
p="build/v2163_patch.py"
s=io.open(p,encoding="utf-8").read()
s=s.replace('''("Adds(o1i", "刀 1 残留"), ("d2i", "刀 1 残留"), ("tmpi[", "刀 1 残留")):''','''("Adds(o1i", "刀 1 残留"), ("tmpi[", "刀 1 残留")):''')
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
