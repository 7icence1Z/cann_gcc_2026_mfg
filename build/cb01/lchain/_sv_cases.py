import io, re, sys
p = r'D:\cann_gcc_2026_mfg\build\_suite_vec.py'
t = io.open(p, encoding='utf-8').read()
# 找 case 构造：形如  case_of("名字", n, m, d, k, ...)
rows = re.findall(r'case_of\(\s*[\"\']([^\"\']+)[\"\']([^)]*)\)', t)
print('case_of 数量', len(rows))
for nm, rest in rows:
    args = [a.strip() for a in rest.split(',') if a.strip()]
    print('%-26s %s' % (nm, ','.join(args[:6])))
