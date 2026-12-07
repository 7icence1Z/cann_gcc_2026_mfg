import io, re, sys
sys.stdout.reconfigure(encoding='utf-8')
def errs(p):
    b = open(p,'rb').read()
    t = b.decode('utf-16',errors='replace') if b[:2]==b'\xff\xfe' else b.decode('utf-8',errors='replace')
    out = []
    for l in t.splitlines():
        m = re.search(r'error: (.*)$', l)
        if m: out.append(m.group(1).strip())
    return out
a = errs('build/v2102_suite_log.txt'); c = errs('build/v2111_suite_log.txt')
print('父包 v2102 errors = %d' % len(a))
print('子包 v2111 errors = %d' % len(c))
from collections import Counter
ca, cc = Counter(a), Counter(c)
print('只在子包出现的错误类:', dict((k, v) for k, v in cc.items() if k not in ca))
print('只在父包出现的错误类:', dict((k, v) for k, v in ca.items() if k not in cc))