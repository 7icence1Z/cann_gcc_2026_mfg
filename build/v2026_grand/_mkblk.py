import sys, os

def L(pkg):
    p = os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp')
    return open(p, 'r', encoding='utf-8', newline='').read()

b = L('v2023-csr-turbo').split('\n')
# 1-based inclusive ranges
blk = {
    'csr_block': (4246, 4895),
    'devsync':   (4899, 4903),
    'callsite':  (5017, 5032),
}
os.makedirs('build/v2026_grand/blk', exist_ok=True)
for k, (s, e) in blk.items():
    txt = '\n'.join(b[s - 1:e])
    p = f'build/v2026_grand/blk/{k}.txt'
    open(p, 'w', encoding='utf-8', newline='\n').write(txt + '\n')
    print(k, s, e, len(txt), 'chars')

# anchors (exact text preceding each insertion, from the diff context)
for s in (4243, 4244, 4245, 4246):
    print('---', s, repr(b[s - 1]))
