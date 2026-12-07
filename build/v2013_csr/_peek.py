import re
s = open('build/_suite_vec.py', encoding='utf-8').read()
print(len(s.split('\n')), 'lines')
for m in re.finditer(r'^([A-Z_0-9]+)\s*=', s, re.M):
    print('CONST', m.group(1), 'line', s[:m.start()].count('\n') + 1)
for m in re.finditer(r'^def (\w+)', s, re.M):
    print('DEF', m.group(1), 'line', s[:m.start()].count('\n') + 1)
