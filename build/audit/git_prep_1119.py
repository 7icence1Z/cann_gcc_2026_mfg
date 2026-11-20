# -*- coding: utf-8 -*-
"""1) 把 _aclout/ 加进 .gitignore（字节安全追加，不动原内容）；2) 打印将要提交的清单。"""
import io
import os
import subprocess

ROOT = r'D:\cann_gcc_2026_mfg'
GI = os.path.join(ROOT, '.gitignore')

with io.open(GI, 'rb') as f:
    raw = f.read()
assert b'\r' not in raw, 'gitignore 里有 CR'
BLOCK = (b'\n# --- diagnose-windows-sandbox-acl \xe4\xbf\xae\xe5\xa4\x8d\xe4\xba\xa7\xe7\x89\xa9'
         b'\xef\xbc\x88ACL \xe5\xa4\x87\xe4\xbb\xbd/\xe6\x8a\xa5\xe5\x91\x8a\xef\xbc\x8c'
         b'\xe6\x9c\xac\xe5\x9c\xb0\xe8\xaf\x8a\xe6\x96\xad\xe7\x94\xa8\xef\xbc\x89---\n'
         b'_aclout/\n')
if b'_aclout/' in raw:
    print('.gitignore 已含 _aclout/，跳过')
else:
    with io.open(GI, 'ab') as f:
        f.write(BLOCK)
    print('.gitignore 追加 %d B' % len(BLOCK))
