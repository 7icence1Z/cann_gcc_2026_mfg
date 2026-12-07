import io
p = 'build/v2295_stress.py'
s = io.open(p, encoding='utf-8', newline='').read()

# 投影闸的两个标定点：r=12 必须进臂、r=16 必须让位（n=61440 跨度 400 时边界在 r≈14）
a = "        ('k8-dense-trunc',         8192,  1024,  8,  8.0, 0, 0),   # 稠密 ⇒ 每查询必满 kv=8\n"
b = ("        ('k8-dense-trunc',         8192,  1024,  8,  8.0, 0, 0),   # 稠密 ⇒ 每查询必满 kv=8\n"
     "        ('proj-r12-engage',       61440,  1024, 32, 12.0, 0, 0),   # 投影闸标定：est 5,985 < 6,400 ⇒ 必须进臂\n"
     "        ('proj-r16-bail',         61440,  1024, 32, 16.0, 0, 0),   # 投影闸标定：est 7,330 > 6,400 ⇒ 必须整臂让位\n")
assert s.count(a) == 1
s = s.replace(a, b)

a = "        if name.startswith('fb-'):"
b = "        if name.startswith('fb-') or 'bail' in name:"
assert s.count(a) == 1
s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('added projection calibration cases')
