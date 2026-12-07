import io
s=io.open('build/v2031_big_leap/test_csr40.py',encoding='utf-8',newline='').read()
i=s.index('    std::vector<int> okv(40, 0);')
print(s[i:])
