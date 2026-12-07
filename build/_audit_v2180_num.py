import re

p = r'ops/radius/v2180-c4-g40/op_kernel/radius.cpp'
t = open(p, encoding='utf-8').read().split('\n')

old = ['5120', '20480', '30720', '180736', '188928', '46080', '144896', '172544',
       '111616', '128000', '161280', '162816', '163328', '169472', '62496',
       '184832', '197120', '35840', '25600', '40960', '107040', '98848', '90656']

print('=== leftover hardcoded UB offsets (old layout) in v2180 ===')
any_hit = False
for lit in old:
    hits = []
    for i, l in enumerate(t, 1):
        if re.search(r'(?<![0-9.])' + lit + r'(?![0-9])', l):
            hits.append((i, l.strip()))
    if hits:
        any_hit = True
        print('-- %s --' % lit)
        for i, l in hits:
            print('   L%-5d %s' % (i, l[:140]))
if not any_hit:
    print('  none')

print()
print('=== every "Duplicate(" whose count is C-derived, with target tensor ===')
for i, l in enumerate(t, 1):
    if 'Duplicate(' in l and ('C' in l or 'al' in l or 'gp' in l):
        print('  L%-5d %s' % (i, l.strip()[:150]))
