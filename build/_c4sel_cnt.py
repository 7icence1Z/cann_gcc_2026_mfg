import io
src = io.open('build/c4sel_mknotes.py', encoding='utf-8').read()
i = src.index("txt = '''")
j = src.index("''' % (", i)
tpl = src[i:j]
print('placeholders', tpl.count('%s'))
for n, l in enumerate(tpl.split('\n'), 1):
    if '%s' in l:
        print(n, l.strip()[:100])
