# -*- coding: utf-8 -*-
"""wfloor 私有取页器：只写 build/cb01/wfloor/ 下的文件，不动任何既有文件。"""
import io, re, sys, urllib.request

sys.stdout.reconfigure(encoding='utf-8')
BASE = ('https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/'
        '910beta3/API/ascendcopapi/')


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    raw = urllib.request.urlopen(req, timeout=60).read()
    for enc in ('utf-8', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def strip(html):
    html = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', html)
    html = re.sub(r'(?s)<[^>]+>', '\n', html)
    html = html.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    lines = [re.sub(r'[ \t]+', ' ', x).strip() for x in html.split('\n')]
    return '\n'.join([x for x in lines if x])


if __name__ == '__main__':
    page = sys.argv[1]
    out = sys.argv[2]
    url = BASE + page if not page.startswith('http') else page
    txt = strip(fetch(url))
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# ' + url + '\n' + txt)
    print(url, 'chars', len(txt), '->', out)
