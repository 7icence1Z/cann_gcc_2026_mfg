import io
s=io.open('build/v2031_big_leap/test_csr40.py',encoding='utf-8',newline='').read()
i=s.index('CASES = [')
print(s[i-400:i+1600])
