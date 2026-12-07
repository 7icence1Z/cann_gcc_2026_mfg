import io
p = 'build/v2145_verify.py'
t = io.open(p, encoding='utf-8').read()
i = t.index('def part3_struct')
j = t.index('def main()')
t = t[:i] + t[i:j].replace('%%', '%') + t[j:]
old = "    print('RESULT: PASS（四文件 / 静态红线 / UB 台账 / c5 bn=40 矩阵 B==P + 变异体见火 / 29×2 三向）')"
new = ("    ran = {0: '静态红线', 1: 'UB 台账', 15: 'lane 账本', 2: 'c5 bn=40 矩阵', 3: '29x2 三向'}\n"
       "    print('RESULT: PASS（本次实跑：%s）' % ' / '.join(ran[k] for k in (0, 1, 15, 2, 3) if k in want))")
assert old in t
t = t.replace(old, new, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched ok', t.count('%%'))
