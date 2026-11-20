# -*- coding: utf-8 -*-
"""查本地题包 JSON 里到底有哪些字段——特别是 npu_cases / shape / range / value（出题机制文档说输入由它生成）。"""
import json
from pathlib import Path

p = Path(r'data\prob_6af1ca066bd0f9be379a6c84.json')
d = json.loads(p.read_text(encoding='utf-8-sig'))
print('顶层字段:', list(d.keys()))

def walk(o, path='', depth=0):
    if depth > 3:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            sub = (path + '.' + k) if path else k
            if isinstance(v, (dict, list)):
                print('  ' * depth + sub, type(v).__name__, len(v))
                walk(v, sub, depth + 1)
            else:
                sv = str(v)
                print('  ' * depth + sub, '=', sv[:120])
    elif isinstance(o, list):
        for idx, v in enumerate(o[:3]):
            if isinstance(v, (dict, list)):
                walk(v, '%s[%d]' % (path, idx), depth + 1)
            else:
                print('  ' * depth + '%s[%d] = %s' % (path, idx, str(v)[:120]))

walk(d)
