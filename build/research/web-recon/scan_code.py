# -*- coding: utf-8 -*-
"""扫描 code_cann.jsonl（150MB）找 radius / 近邻 实现代码。流式，只写自己的产物目录。"""
import json, io, os, re, sys

BASE = r'refs/算子库_JSONL数据集/算子库_JSONL'
OUT = r'build/research/web-recon'
os.makedirs(OUT, exist_ok=True)

PAT = re.compile(r'radius|fixed_radius|neighbor|近邻', re.I)

def main():
    src = os.path.join(BASE, 'code_cann.jsonl')
    hits = []
    n = 0
    with io.open(src, encoding='utf-8') as f:
        for ln, line in enumerate(f, 1):
            n += 1
            if 'adius' not in line and 'nearby' not in line:
                continue
            try:
                d = json.loads(line)
            except Exception as e:
                print('parse fail L%d' % ln, e)
                continue
            # 找出正文里装代码的字段
            code = None
            for k in ('code', 'content', 'text', 'body'):
                if k in d and isinstance(d[k], str):
                    code = d[k]
                    ck = k
                    break
            if code is None:
                code = json.dumps(d, ensure_ascii=False)
                ck = 'json'
            if not PAT.search(code):
                continue
            meta = {k: d.get(k) for k in ('id', 'category', 'season', 'team', 'operator', 'path', 'file', 'lang', 'lines', 'bytes', 'doc_no') if k in d}
            hits.append((ln, meta, ck, code))
            if n % 20000 == 0:
                print('...L%d hits=%d' % (ln, len(hits)))
    print('total lines', n, 'hits', len(hits))
    with io.open(os.path.join(OUT, 'code_cann_radius_hits.txt'), 'w', encoding='utf-8', newline='\n') as g:
        g.write('code_cann.jsonl 总行 %d，radius/近邻 命中 %d\n' % (n, len(hits)))
        for ln, meta, ck, code in hits:
            g.write('\n===== L%d field=%s =====\n' % (ln, ck))
            g.write(json.dumps(meta, ensure_ascii=False) + '\n')
            g.write('--- head 400 ---\n' + code[:400] + '\n')
    print('wrote hits head file')

if __name__ == '__main__':
    main()
