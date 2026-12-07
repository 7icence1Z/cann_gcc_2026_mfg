import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
i = [k for k, l in enumerate(L) if 'm.group(2)' in l][0]
L[i] = L[i].replace('m.group(2)', 'm.group(1)')
j = [k for k, l in enumerate(L) if 's*([^,]+),' in l][0]
L[j] = L[j].replace('s*([^,]+),', 's*(\\d+)\\s*,')
io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('L%d: %s' % (i + 1, L[i]))
print('L%d: %s' % (j + 1, L[j]))
