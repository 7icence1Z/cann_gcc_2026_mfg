import io
p = r'D:\cann_gcc_2026_mfg\ops\radius\v1440-lchain\NOTES.md'
t = io.open(p, encoding='utf-8').read()
a = "`ok` 计数：77/77 格"
b = "`ok` 计数：85/85 格"
assert t.count(a) == 1
t = t.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
