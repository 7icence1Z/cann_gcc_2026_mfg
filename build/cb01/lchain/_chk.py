import io
p = r'D:\cann_gcc_2026_mfg\ops\radius\v1440-lchain\NOTES.md'
t = io.open(p, encoding='utf-8').read()
for frag in ['若本包成立', '的正确扫描点', '{18, 19, 20}', '{4, 5, 10}', '而不是']:
    print(repr(frag), t.count(frag))
i = t.find('若本包成立')
print(repr(t[i-12:i+120]))
