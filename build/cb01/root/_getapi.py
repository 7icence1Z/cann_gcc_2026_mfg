import io, re, sys, urllib.request

BASE = 'https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/'
PAGES = {
    'Gather': 'atlasascendc_api_07_0092.html',
    'Gatherb': 'atlasascendc_api_07_0234.html',
    'GatherMask': 'atlasascendc_api_07_0071.html',
}
ENTS = (('&nbsp;', ' '), ('&lt;', '<'), ('&gt;', '>'), ('&amp;', '&'), ('&quot;', '"'))


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=45).read()


def totext(raw):
    for enc in ('utf-8', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('gb18030', 'replace')


def main():
    for name, page in PAGES.items():
        try:
            raw = fetch(BASE + page)
        except Exception as exc:
            print(name, 'FAIL', exc)
            continue
        txt = totext(raw)
        txt = re.sub(r'(?is)<(script|style).*?</\1>', '', txt)
        flat = re.sub(r'(?s)<[^>]+>', '\n', txt)
        for a, b in ENTS:
            flat = flat.replace(a, b)
        lines = [ln.strip() for ln in flat.split('\n')]
        lines = [ln for ln in lines if ln]
        out = 'build/cb01/root/_api_%s.txt' % name
        io.open(out, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
        print(name, 'lines', len(lines), 'rawbytes', len(raw), '->', out)


main()
