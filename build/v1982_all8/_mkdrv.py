import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
src = io.open('build/v1978_all8/drv1978.cpp', encoding='utf-8', newline='').read()
out = src.replace('v1978', 'v1982').replace('drv1978', 'drv1982')
assert 'v1978' not in out and 'drv1978' not in out
with io.open('build/v1982_all8/drv1982.cpp', 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)
print('wrote drv1982.cpp', len(out.encode('utf-8')), 'B, lines =', out.count('\n') + 1)
