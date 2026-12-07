import io
s=io.open('build/v2031_big_leap/test_csr40.py',encoding='utf-8',newline='').read()
i=s.index("    # ==== [v2023] 新增 4 条")
print(s[i:i+1400])
