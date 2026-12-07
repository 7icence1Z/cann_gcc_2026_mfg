import io
p = 'build/v2098_us4/shim2098.h'
d = io.open(p, encoding='utf-8').read()
print('len', len(d))
for kw in ['BinaryRepeatParams', 'void Sub', 'Sub(', 'PairReduceSum', 'UnaryRepeatParams']:
    print('---', kw, d.count(kw))
for i, l in enumerate(d.split('\n')):
    if 'Sub' in l or 'BinaryRepeatParams' in l or 'UnaryRepeatParams' in l:
        print(i + 1, l)
