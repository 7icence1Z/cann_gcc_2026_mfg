import re, sys, os, hashlib

def read(p):
    return open(p, 'r', encoding='utf-8', newline='').read()

def fname(pkg):
    return os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp')

def func_span(text, name, occurrence=0):
    """Return (sig_start, body_open, body_close) char indices of the Nth function definition."""
    hits = 0
    for m in re.finditer(re.escape(name), text):
        a, b = m.start(), m.end()
        if a > 0 and (text[a-1].isalnum() or text[a-1] == '_'):
            continue
        if b < len(text) and (text[b].isalnum() or text[b] == '_'):
            continue
        # must be followed (eventually) by '(' and then ')' and then '{' w/o ';'
        j = b
        # skip template args like <DD, FP16>
        while j < len(text) and text[j] in ' \t':
            j += 1
        if j < len(text) and text[j] == '<':
            depth = 0
            while j < len(text):
                if text[j] == '<':
                    depth += 1
                elif text[j] == '>':
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
        while j < len(text) and text[j] in ' \t':
            j += 1
        if j >= len(text) or text[j] != '(':
            continue
        # find matching paren
        depth = 0
        while j < len(text):
            if text[j] == '(':
                depth += 1
            elif text[j] == ')':
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
        # skip whitespace / const / -> etc until '{' or ';'
        k = j
        while k < len(text) and text[k] not in '{;':
            k += 1
        if k >= len(text) or text[k] == ';':
            continue
        if hits < occurrence:
            hits += 1
            continue
        # brace match
        depth = 0
        e = k
        while e < len(text):
            if text[e] == '{':
                depth += 1
            elif text[e] == '}':
                depth -= 1
                if depth == 0:
                    e += 1
                    break
            e += 1
        # signature start: beginning of the line containing first non-space before name
        ls = text.rfind('\n', 0, m.start()) + 1
        return ls, k, e
    raise KeyError(name)

def get_func(pkg, name):
    t = read(fname(pkg))
    s, o, e = func_span(t, name)
    return t, s, o, e

def lineno(text, idx):
    return text.count('\n', 0, idx) + 1

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'info':
        for pkg in sys.argv[2:]:
            t = read(fname(pkg))
            for name in ('RadiusUbDirect', 'RadiusGlobalCSR'):
                try:
                    s, o, e = func_span(t, name)
                except KeyError:
                    print(f'{pkg:22s} {name:18s} ABSENT')
                    continue
                body = t[s:e]
                print(f'{pkg:22s} {name:18s} L{lineno(t,s)}-L{lineno(t,e)} {len(body)}B md5={hashlib.md5(body.encode()).hexdigest()}')
    elif cmd == 'dump':
        pkg, name, out = sys.argv[2], sys.argv[3], sys.argv[4]
        t, s, o, e = get_func(pkg, name)
        open(out, 'w', encoding='utf-8', newline='\n').write(t[s:e])
        print('wrote', out, len(t[s:e]), 'L', lineno(t, s), lineno(t, e))
    elif cmd == 'sig':
        pkg, name = sys.argv[2], sys.argv[3]
        t, s, o, e = get_func(pkg, name)
        print(t[s:o])
