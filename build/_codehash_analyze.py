# -*- coding: utf-8 -*-
"""分析 build/codehash.tsv：按"实际提交源码"分组，找出同字节组与本地包不符的炮。只读。"""
import io
import os
import sys
from collections import defaultdict

ROOT = os.path.abspath('.')
SHOT = os.path.join(ROOT, 'build', 'shotlog.tsv')
CH = os.path.join(ROOT, 'build', 'codehash.tsv')


def read_tsv(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        lines = [ln.rstrip('\n').split('\t') for ln in f if ln.strip()]
    hdr = lines[0]
    return [dict(zip(hdr, ln)) for ln in lines[1:]]


def main():
    shots = read_tsv(SHOT)
    ch = {r['sid']: r for r in read_tsv(CH)}
    var_of = {s['sid']: s for s in shots}
    KEY = ('host_cpp', 'kernel_cpp', 'tiling_h', 'tiling_key_h')

    groups = defaultdict(list)
    for sid, r in ch.items():
        groups[tuple(r.get(k) for k in KEY)].append(sid)

    multi = {k: v for k, v in groups.items() if len(v) > 1}
    print('== 按"平台存档源码"分组：%d 炮 → %d 组，其中多炮组 %d 个 =='
          % (len(ch), len(groups), len(multi)))
    print('   最大同字节组 %d 炮\n' % max(len(v) for v in groups.values()))

    for k, v in sorted(multi.items(), key=lambda kv: -len(kv[1])):
        v = sorted(v, key=lambda s: var_of.get(s, {}).get('time', ''))
        print('--- 同字节组（%d 炮）kernel=%s host=%s ---' % (len(v), k[1][:8], k[0][:8]))
        for sid in v:
            s = var_of.get(sid, {})
            c2 = s.get('case2', '')
            print('   %s  %-22s %s | %s | case2=%s'
                  % (s.get('time', '?')[:19], s.get('variant', '?'), sid[:12],
                     (s.get('status_note', '') or s.get('note', ''))[:0] or s.get('case1', '')[:16], c2[:34]))
        print()

    # 本地包 vs 平台存档
    print('== 本地包 md5 与平台存档是否一致（只比 host/kernel）==')
    import hashlib

    def md5f(p):
        with open(p, 'rb') as f:
            b = f.read()
        return hashlib.md5(b.replace(b'\r\n', b'\n')).hexdigest().upper()

    local = {}
    for d in sorted(os.listdir(os.path.join(ROOT, 'ops', 'radius'))):
        pk = os.path.join(ROOT, 'ops', 'radius', d)
        h = os.path.join(pk, 'op_host', 'radius.cpp')
        k = os.path.join(pk, 'op_kernel', 'radius.cpp')
        if os.path.exists(h) and os.path.exists(k):
            local[d] = (md5f(h), md5f(k))
    bad = 0
    for sid, r in sorted(ch.items(), key=lambda kv: var_of.get(kv[0], {}).get('time', '')):
        v = var_of.get(sid, {}).get('variant', '')
        loc = local.get(v)
        if not loc:
            continue
        ok = (loc[0] == r['host_cpp'] and loc[1] == r['kernel_cpp'])
        if not ok:
            bad += 1
            print('  ⚠ %-22s %s 本地 host=%s kernel=%s | 平台 host=%s kernel=%s'
                  % (v, sid[:12], loc[0][:8], loc[1][:8], r['host_cpp'][:8], r['kernel_cpp'][:8]))
    print('  ⇒ 可对照的本地包 %d 个，不一致 %d 个' % (len(set(var_of[s]['variant'] for s in ch if var_of.get(s, {}).get('variant') in local)), bad))


if __name__ == '__main__':
    sys.exit(main())
