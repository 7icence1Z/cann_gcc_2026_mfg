# -*- coding: utf-8 -*-
"""从平台取回每次提交**实际被判的源码**，算 md5，与本地包对照。
只读 API；输出 TSV 到 build/codehash.tsv。"""
import hashlib
import io
import json
import os
import sys
import time

sys.path.insert(0, 'tools')
import cannjudge as C

ROOT = os.path.abspath('.')
FIELDS = ('host_cpp', 'kernel_cpp', 'tiling_h', 'tiling_key_h', 'tiling_key_cpp')
LOCAL = {  # 字段 → 本地包内相对路径
    'host_cpp': 'op_host/radius.cpp',
    'kernel_cpp': 'op_kernel/radius.cpp',
    'tiling_h': 'op_kernel/radius_tiling.h',
    'tiling_key_h': 'op_kernel/tiling_key_radius.h',
}


def md5_bytes(b):
    return hashlib.md5(b).hexdigest().upper()


def md5_text(s):
    return md5_bytes(s.encode('utf-8'))


def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')


def local_md5s(variant):
    out = {}
    for f, rel in LOCAL.items():
        p = os.path.join(ROOT, 'ops', 'radius', variant, rel)
        if os.path.exists(p):
            with open(p, 'rb') as fh:
                raw = fh.read()
            out[f] = (md5_bytes(raw), md5_text(norm(raw.decode('utf-8', 'replace'))))
        else:
            out[f] = (None, None)
    return out


def main(sids):
    rows = []
    for sid in sids:
        d = C.request('GET', '/api/submissions/' + sid)
        rec = {'sid': sid, 'time': d.get('create_time'), 'status': d.get('status'),
               'id': d.get('ID'), 'can_view_code': d.get('can_view_code')}
        for f in FIELDS:
            v = d.get(f)
            rec[f] = md5_text(norm(v)) if isinstance(v, str) else None
            rec[f + '_len'] = len(norm(v)) if isinstance(v, str) else 0
        files = d.get('files') or []
        rec['files'] = ';'.join('%s:%s' % (x.get('path'), md5_text(norm(x.get('content') or ''))[:8])
                                for x in files) if files else ''
        rec['n_files'] = len(files)
        rows.append(rec)
        print('%s  %s  %s' % (sid, rec['time'], rec['status']))
        for f in FIELDS:
            print('   %-15s md5=%s len=%d' % (f, rec[f], rec[f + '_len']))
        print('   files[%d]: %s' % (rec['n_files'], rec['files'][:200]))
        time.sleep(0.4)
    with io.open(os.path.join(ROOT, 'build', 'codehash.tsv'), 'a', encoding='utf-8', newline='\n') as fh:
        hdr = ['sid', 'time', 'status', 'id', 'can_view_code', 'n_files'] + list(FIELDS) + \
              [f + '_len' for f in FIELDS] + ['files']
        fh.write('\t'.join(hdr) + '\n')
        for r in rows:
            fh.write('\t'.join(str(r.get(h, '')) for h in hdr) + '\n')
    print('\n追加写入 build/codehash.tsv')


if __name__ == '__main__':
    main(sys.argv[1:])
