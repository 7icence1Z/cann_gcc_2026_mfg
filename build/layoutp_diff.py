import difflib, pathlib
a = pathlib.Path('ops/radius/v501-thin/op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines()
b = pathlib.Path('ops/radius/v510-f2thin/op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines()
print('v501 lines', len(a), 'v510 lines', len(b))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag!='equal':
        print(f'{tag:8s} v501[{i1+1}:{i2}] -> v510[{j1+1}:{j2}]  ({i2-i1} del / {j2-j1} add)')
        if tag in ('replace','delete'):
            for l in a[i1:min(i2,i1+3)]: print('   -', l[:120])
        if tag in ('replace','insert'):
            for l in b[j1:min(j2,j1+3)]: print('   +', l[:120])
print()
c = pathlib.Path('ops/radius/v511-f2cast/op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines()
sm2 = difflib.SequenceMatcher(None, b, c, autojunk=False)
for tag,i1,i2,j1,j2 in sm2.get_opcodes():
    if tag!='equal':
        print(f'{tag:8s} v510[{i1+1}:{i2}] -> v511[{j1+1}:{j2}]  ({i2-i1} del / {j2-j1} add)')
        for l in b[i1:i2]: print('   -', l[:120])
        for l in c[j1:j2]: print('   +', l[:120])
