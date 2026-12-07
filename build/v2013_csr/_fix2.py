import io

T = 'build/v2013_csr/test_csr40.py'
lines = io.open(T, encoding='utf-8', newline='').read().split('\n')
NEW = {
    "('dense-d2-hgtk-ign'": "    ('dense-d2-hgtk-ign',     4096,  1024,  2, 64, 0.40, 0,  1,  1, 1),",
    "('dense-d3-f16-hgtk'": "    ('dense-d3-f16-hgtk',     4096,  1024,  3, 64, 0.50, 1,  0,  0, 1),",
    # D=3 的 scratch = 16*n + 16*m + 320 KB（两个 40×C 直方图）⇒ m*k*8 必须装得下：
    # k=32 的 1536 查询只有 393 KB ⇒ 会（正确地）一致回退，而那不是本用例要测的东西
    "('sparse-d3-fp32-ign'": "    ('sparse-d3-fp32-ign',    6144,  1536,  3, 64, 0.20, 0,  1,  0, 1),",
}
hit = 0
for i, l in enumerate(lines):
    for pre, rep in NEW.items():
        if l.lstrip().startswith(pre):
            lines[i] = rep
            hit += 1
assert hit == 3, hit
io.open(T, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
print('patched', hit, 'case lines')
