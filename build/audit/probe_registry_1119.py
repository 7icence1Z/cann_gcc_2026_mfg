# -*- coding: utf-8 -*-
"""Dump, for every probe package, the `if (probe)` block and the host probe gate.
This builds an evidence registry straight from source (no NOTES paraphrase)."""
import io, os, re

PKGS = ['v274-hoccupied', 'v275-zprobe', 'v276-zzprobe', 'v277-row0minus',
        'v279-halfsplit', 'v280-secondhalf', 'v281-midsecond', 'v282-lastquarter',
        'v283-rowonly', 'v284-rowevery', 'v285-locrow', 'v286-emptycensus',
        'v287-row1only', 'v288-realpair', 'v291-modelcheck', 'v292-batchbase',
        'v293-probepad', 'v294-ptrcheck', 'v295-ptrtail', 'v296-ptrxtail',
        'v297-row0localx', 'v298-ptrxspace']


def block(lines, start):
    """return source lines from the `if (probe` line to its closing brace"""
    out, depth, begun = [], 0, False
    for ln in lines[start:]:
        out.append(ln)
        depth += ln.count('{') - ln.count('}')
        if '{' in ln:
            begun = True
        if begun and depth <= 0:
            break
        if len(out) > 40:
            break
    return out


for p in PKGS:
    kp = os.path.join('ops/radius', p, 'op_kernel/radius.cpp')
    hp = os.path.join('ops/radius', p, 'op_host/radius.cpp')
    if not os.path.exists(kp):
        print('\n########## %s : MISSING kernel' % p)
        continue
    k = io.open(kp, encoding='utf-8', newline='').read().split('\n')
    print('\n########## %s' % p)
    gate = [l.strip() for l in k if 'args_.probe' in l]
    print('   gate: %s' % (gate[0][:160] if gate else '(none in kernel)'))
    idx = [i for i, l in enumerate(k) if re.match(r'\s*if \(probe\)\s*\{', l)]
    if not idx:
        print('   !! no `if (probe) {` block found')
        continue
    for ln in block(k, idx[0]):
        print('   ' + ln.rstrip()[:150])
