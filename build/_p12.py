import io
t=io.open('build/_v2032_test.py',encoding='utf-8',newline='').read().split('\n')
for i,l in enumerate(t):
    if '_sb' in l or 'SORT_STUB' in l:
        print(i+1, repr(l))
