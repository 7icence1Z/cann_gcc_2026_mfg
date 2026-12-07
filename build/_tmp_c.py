import io
p='ops/radius/v2262-us4-chunk/op_kernel/radius.cpp'
t=io.open(p,'r',encoding='utf-8',newline='').read()
reps=[
 ('const uint32_t cbs = chunky ? CSU : nvf;', 'const uint32_t cbs = nvf;'),
 ('    al  = chunky ? CSU : al0;', '    al  = al0;'),
 ('    as  = chunky ? CSU : as0;', '    as  = as0;'),
 ('const uint32_t cl0 = chunky ? CSU : nvu;', 'const uint32_t cl0 = nvu;'),
 ('if ((ch0 + CSU) >= nvf) { break; }', 'if (true) { break; }'),
 ('if (chunky && (ch0 + CSU) < nvf) {', 'if (false) {'),
]
for o,n in reps:
    c=t.count(o)
    print('%2d  %s' % (c, o[:60]))
    assert c==1, o
    t=t.replace(o,n,1)
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched: 全量单轮 + chunky 走 append 路')
