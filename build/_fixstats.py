import io, re
p = 'build/v1988_ab_stats.py'
s = io.open(p, encoding='utf-8').read()
i = s.index("def compose(pkg, tag):")
j = s.index("print('== cells 臂")
s = s[:i] + '''def compose(pkg, tag):
    """直接借用 ab2dt 的试过上百次的组合器：把 PKG[1] 指向目标包即可（col=1 ⇒ 定义 RADIUS_HAVE_VEC）。"""
    ab.PKG[1] = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    ab.VECCOL[1] = True
    return ab.compose(1, 8, False, False)


''' + s[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
