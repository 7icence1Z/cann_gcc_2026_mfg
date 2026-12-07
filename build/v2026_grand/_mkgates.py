# -*- coding: utf-8 -*-
import io, os, re
os.chdir(r'D:\cann_gcc_2026_mfg')

# gate 6: CSR 40 核专用门禁
s = io.open('build/v2023_csr/test_csr40.py', encoding='utf-8').read()
assert "PKG = 'v2023-csr-turbo'" in s
s = s.replace("PKG = 'v2023-csr-turbo'", "PKG = 'v2026-grand-us4-csr'")
s = s.replace('"""v2023 · 40 线程真同步对拍', '"""v2026 · 40 线程真同步对拍（从 build/v2023_csr/test_csr40.py 复制并改 PKG）')
io.open('build/v2026_grand/test_csr40.py', 'w', encoding='utf-8', newline='\n').write(s)

# gate 7: c2 bx>1 入口级差分门禁
t = io.open('build/v2025_c2bx/test_c2_bx.py', encoding='utf-8').read()
assert "PKG = 'v2025-us4-ultra'" in t and "PARENT = 'v2022-c2direct'" in t
t = t.replace("PKG = 'v2025-us4-ultra'", "PKG = 'v2026-grand-us4-csr'")
t = t.replace("PARENT = 'v2022-c2direct'", "PARENT = 'v2025-us4-ultra'")
t = t.replace('"""入口级测试 `v2022-c2direct`',
              '"""入口级测试 `v2022-c2direct`（在 v2026-grand-us4-csr 上复跑；P 列 = v2025-us4-ultra）')
io.open('build/v2026_grand/test_c2_bx.py', 'w', encoding='utf-8', newline='\n').write(t)
print('copied:')
for p in ['build/v2026_grand/test_csr40.py', 'build/v2026_grand/test_c2_bx.py']:
    b = io.open(p, 'rb').read()
    print('  %-38s %6d B  CRLF=%d' % (p, len(b), b.count(b'\r\n')))
