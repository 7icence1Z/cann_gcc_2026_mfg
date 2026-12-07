import io
s=io.open('build/v2031_big_leap/test_csr40.py',encoding='utf-8',newline='').read()
i=s.index('DRV')
print('len',len(s),'lines',s.count('\n')+1)
print(s[i-200:])
