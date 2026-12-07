import io

p = r'build\uslean2\harness_uslean32.py'
s = io.open(p, encoding='utf-8').read()

anchor = """    if dens:"""
add = """    # `--seedsw`：**同形状换种子**（名字驱动种子 ⇒ 只改名字即可换随机云）。
    #   目的：判定 `full-n128` 在 `bn>=19` 上的多写命中是「某一发随机云特有」还是「普遍」，
    #   以及它是不是**父包也有的精度边**（fp16 距离恰落在 `r` 上 ⇒ 严格 `<` 与 `<=` 分叉）。
    if seedsw:
        for sd in range(1, 17):
            nm = 'seed-k%02d' % sd
            if only and only not in nm:
                continue
            out.append((nm, 128, 75, 3, 8, 2.0, 'f16', 0, False, 4, 1, 1))
    if dens:"""
assert s.count(anchor) == 1
s = s.replace(anchor, add, 1)

s = s.replace('def matrix(only=None, quick=False, dens=False):',
              'def matrix(only=None, quick=False, dens=False, seedsw=False):', 1)
s = s.replace('cases = matrix(only, quick, dens=DENS)',
              'cases = matrix(only, quick, dens=DENS, seedsw=SEEDSW)', 1)
s = s.replace("    DENS = '--dens' in argv",
              "    DENS = '--dens' in argv\n    SEEDSW = '--seedsw' in argv", 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
