import io
p='build/v2274_c6big.py'
s=io.open(p,encoding='utf-8').read().replace('for k in (12, 20, 16)','for k in (12,)')
io.open('build/v2274_ab12.py','w',encoding='utf-8',newline='\n').write(s)
print('ok')
