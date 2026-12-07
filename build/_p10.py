import io,re
b=io.open('build/research/2dtile/shim2dt.h',encoding='utf-8',newline='').read()
for m in re.finditer(r'inline void Cast\(([^\n]*)\)',b):
    print(b[:m.start()].count('\n')+1, m.group(0)[:120])
print('--- sort32 tail ---')
a=io.open('build/v1932_sort32/shim_sort32.h',encoding='utf-8',newline='').read()
for m in re.finditer(r'inline void Cast\(([^\n]*)\)',a):
    print(a[:m.start()].count('\n')+1, m.group(0)[:120])
