# -*- coding: utf-8 -*-
"""Sequential re-basing builder.

Builds a merged kernel from v940-c2vec by applying one mechanism's hunks per round,
from scratch each run (so `--upto N` is always self-consistent).  Every edit asserts
its old side occurs exactly once.  Emits a ledger with byte/line accounting.

Usage: python -B mkstack.py <pkg> <upto> [--dst PATH]
"""
import io, os, re, sys, hashlib

ROOT = 'ops/radius'
BASE = ROOT + '/v940-c2vec/op_kernel/radius.cpp'
SD = 'build/cb01/stacker/'
V940 = 0

def rl(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')

def rl_norm(p):
    """for diff files written via PowerShell Out-File: strip BOM + per-line CR"""
    t = io.open(p, encoding='utf-8-sig', newline='').read()
    return [l.rstrip('\r') for l in t.split('\n')]

def parse_hunks(diffp):
    out, cur = [], None
    for l in rl_norm(diffp):
        m = re.match(r'^@@ -(\d+)', l)
        if m:
            cur = {'start': int(m.group(1)), 'old': [], 'new': []}
            out.append(cur)
            continue
        if cur is None:
            continue
        if l.startswith(('--- ', '+++ ', 'diff ', 'index ', 'new file', 'deleted file',
                         'old mode', 'new mode', 'similarity', 'rename')):
            continue
        if l.startswith('+'):
            cur['new'].append(l[1:])
        elif l.startswith('-'):
            cur['old'].append(l[1:])
        elif l.startswith(' '):
            cur['old'].append(l[1:])
            cur['new'].append(l[1:])
        elif l.startswith('\\'):
            continue
    return out

def bh(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest().upper()

class Doc:
    def __init__(self, text):
        self.t = text
        self.ledger = []

    def try_apply(self, name, old, new):
        ob, nb = '\n'.join(old), '\n'.join(new)
        if self.t.count(ob) != 1:
            return False
        self.t = self.t.replace(ob, nb)
        self.ledger.append((name, len(old), len(new), len(nb.encode()) - len(ob.encode())))
        return True

    def apply(self, name, old, new):
        if self.try_apply(name, old, new):
            return
        ob = '\n'.join(old)
        n = self.t.count(ob)
        raise SystemExit('FAIL %s: old side occurs %d times (expected 1); first line=%r'
                         % (name, n, old[0][:70] if old else ''))

def find(doc, line, nth=0):
    """index of the nth line equal to `line`"""
    hits = [i for i, l in enumerate(doc.t.split('\n')) if l == line]
    if len(hits) != 1 and nth == 0:
        raise SystemExit('FAIL anchor %r occurs %d times' % (line[:60], len(hits)))
    return hits[nth]

def insert_after(doc, name, anchor, lines):
    block = '\n' + anchor
    n = doc.t.count(block)
    if n != 1:
        raise SystemExit('FAIL insert %s: anchor %r occurs %d' % (name, anchor[:50], n))
    doc.apply(name, [anchor], [anchor] + lines)

def subst(doc_hunk, mapping):
    """context substitution inside a hunk's old+new text (ordered pairs old->new)"""
    for o, nn in mapping:
        doc_hunk['old'] = [nn if x == o else x for x in doc_hunk['old']]
        doc_hunk['new'] = [nn if x == o else x for x in doc_hunk['new']]

def grow(hunk, after_ctx_k, lines):
    """re-base a hunk whose insertion point is right after its k leading context lines:
    splice `lines` in between leading context and tail, in BOTH old and new sides."""
    k = after_ctx_k
    hunk['old'] = hunk['old'][:k] + list(lines) + hunk['old'][k:]
    hunk['new'] = hunk['new'][:k] + list(lines) + hunk['new'][k:]

def added_groups(h):
    """the hunk's inserted line-groups on the new side, via difflib"""
    import difflib
    sm = difflib.SequenceMatcher(a=h['old'], b=h['new'], autojunk=False)
    return [h['new'][j1:j2] for tag, i1, i2, j1, j2 in sm.get_opcodes()
            if tag in ('insert', 'replace')]

def grow_mid(hunk, anchor_line, lines):
    """splice `lines` (inserted by an earlier-applied mechanism) after the first
    occurrence of `anchor_line` inside this hunk's old AND new side -- this is the
    're-base over an already applied insertion' operation, applied mechanically."""
    for side in ('old', 'new'):
        s = hunk[side]
        hit = [i for i, l in enumerate(s) if l == anchor_line]
        if len(hit) != 1:
            raise SystemExit('FAIL grow_mid(%s): anchor %r occurs %d times'
                             % (side, anchor_line[:50], len(hit)))
        i = hit[0] + 1
        hunk[side] = s[:i] + list(lines) + s[i:]

# ---------------------------------------------------------------- mechanism tables
D = {k: parse_hunks(SD + 'd_%s.txt' % k) for k in
     ('stack2', 'qyplane', 'gmask', 'lchain', 'idrow', 'rowseg', 'hoist', 'hoist940')}

def leading_ctx(h):
    """number of unchanged leading context lines in a hunk"""
    n = 0
    for x, y in zip(h['old'], h['new']):
        if x != y:
            break
        n += 1
    return n

Q = None   # qyplane's spine lines (added after oQFL)
G = None   # gmask's spine lines
LF = None  # lchain's replacement block for v940 979-984

def spine_parts():
    global Q, G, LF
    q = D['qyplane'][0]
    k = leading_ctx(q)
    assert q['old'][k - 1].lstrip().startswith('const uint32_t oQFL'), q['old'][k - 1][:60]
    tail = q['old'][k:]
    assert q['new'][-len(tail):] == tail
    Q = q['new'][k:len(q['new']) - len(tail)]

    g = D['gmask'][1]
    kg = leading_ctx(g)
    tg = g['old'][kg:]
    assert g['new'][-len(tg):] == tg
    G = g['new'][kg:len(g['new']) - len(tg)]

    lc = D['lchain'][0]
    kl = leading_ctx(lc)
    LF = (lc['old'][:kl], lc['old'][kl:], lc['new'][kl:])

spine_parts()

ROUNDS = {
    'stack2':  lambda d: [d.apply('stack2.h%d' % i, h['old'], h['new'])
                          for i, h in enumerate(D['stack2'])],
}

def round_stack2(doc):
    for i, h in enumerate(D['stack2']):
        doc.apply('stack2.h%d' % i, h['old'], h['new'])

def round_qyplane(doc):
    for i, h in enumerate(D['qyplane']):
        doc.apply('qyplane.h%d' % i, h['old'], h['new'])

def round_gmask(doc):
    doc.apply('gmask.h0 (c0/c1/c2 +64 float)', D['gmask'][0]['old'], D['gmask'][0]['new'])
    insert_after(doc, 'gmask.h1 (oMSK, spine tail)', Q[-1], G)
    # gmask.h2 declares `pmsk` in the tensor-decl block; qyplane.h1 (applied in round 2)
    # already inserted the six `qyh*` views between `qy2` and `qct`, which sits inside this
    # hunk's context -> re-base mechanically by splicing that group back in.
    q_groups = added_groups(D['qyplane'][1])
    grow_mid(D['gmask'][2], '    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));',
             q_groups[0])
    for i in (2, 3, 4, 5):
        doc.apply('gmask.h%d' % i, D['gmask'][i]['old'], D['gmask'][i]['new'])

def round_lchain(doc):
    pre, o_tail, n_tail = LF
    if not pre[-1].lstrip().startswith('const uint32_t oQFL'):
        raise SystemExit('FAIL lchain spine: leading ctx tail is %r' % pre[-1][:60])
    old = pre + Q + G + o_tail
    new = pre + Q + G + n_tail
    doc.apply('lchain.h0 (spine: ubBase + Lmax + wslot)', old, new)
    for i in (1, 2, 3):
        doc.apply('lchain.h%d' % i, D['lchain'][i]['old'], D['lchain'][i]['new'])

def changed_pairs(h):
    """(old line, new line) for context lines another mechanism rewrote in place.
    Two shapes occur: a same-length 'replace' block, or a 'delete' block followed
    by an 'insert' block of the same length (difflib does not fuzzy-match lines)."""
    import difflib
    sm = difflib.SequenceMatcher(a=h['old'], b=h['new'], autojunk=False)
    ops = sm.get_opcodes()
    out = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == 'replace' and (i2 - i1) == (j2 - j1):
            out.extend(zip(h['old'][i1:i2], h['new'][j1:j2]))
    if out:
        return out
    dels = [o for o in ops if o[0] == 'delete']
    inss = [o for o in ops if o[0] == 'insert']
    if len(dels) == 1 and len(inss) == 1:
        _, i1, i2, _, _ = dels[0]
        _, _, _, j1, j2 = inss[0]
        if (i2 - i1) == (j2 - j1) and (i2 - i1) > 0:
            for a, b in zip(h['old'][i1:i2], h['new'][j1:j2]):
                if os.path.commonprefix([a, b]) < 20:
                    raise SystemExit('FAIL changed_pairs: %r vs %r not a rewrite' % (a[:40], b[:40]))
                out.append((a, b))
    return out

def pure_insert(h):
    """(anchor line, inserted lines) when the hunk is a single insertion, else None"""
    import difflib
    sm = difflib.SequenceMatcher(a=h['old'], b=h['new'], autojunk=False)
    ops = sm.get_opcodes()
    ins = [o for o in ops if o[0] == 'insert']
    bad = [o for o in ops if o[0] not in ('equal', 'insert')]
    if bad or len(ins) != 1 or ins[0][1] == 0:
        return None
    tag, i1, i2, j1, j2 = ins[0]
    return h['old'][i1 - 1], h['new'][j1:j2]

def round_hoistfam(doc):
    """v1445-hoist content on top of v1480: idrow-family (8 hunks) + qstep + rowOK relocation.
    Two *mechanical* re-bases are needed because other mechanisms already edited lines that
    sit inside these hunks' context; both are derived from those mechanisms' own added text
    (nothing is retyped by hand):
      - a context line that no longer exists in the file is remapped to the unique line
        with the same statement head that a previous round wrote (gmask widened oC1/oC2)
      - an inserted block sitting inside a hunk's context is spliced back in (gmask/lchain)
    """
    H = D['hoist940']
    allnew = [l for src in ('stack2', 'qyplane', 'gmask', 'lchain') for h in D[src] for l in h['new']]
    INS = [x for x in (pure_insert(h) for src in ('gmask', 'lchain') for h in D[src]) if x]
    for i, h in enumerate(H):
        h = {'old': list(h['old']), 'new': list(h['new'])}
        pairs = []
        for l in h['old']:
            if doc.t.count(l) or len(l) <= 30:
                continue
            cand = set(c for c in allnew if c[:30] == l[:30] and doc.t.count(c) == 1)
            if len(cand) != 1:
                raise SystemExit('FAIL remap %r -> %d candidates' % (l[:60], len(cand)))
            pairs.append((l, cand.pop()))
        subst(h, pairs)
        if doc.try_apply('hoistfam.h%d' % i, h['old'], h['new']):
            continue
        for anchor, lines in INS:
            if anchor in h['old'] and anchor in h['new']:
                grow_mid(h, anchor, lines)
        doc.apply('hoistfam.h%d (re-based)' % i, h['old'], h['new'])

ORDER = [('stack2', round_stack2), ('qyplane', round_qyplane),
         ('gmask', round_gmask), ('lchain', round_lchain),
         ('hoistfam', round_hoistfam)]

def main():
    pkg, upto = sys.argv[1], int(sys.argv[2])
    dst = None
    for a in sys.argv[3:]:
        if a.startswith('--dst='):
            dst = a.split('=', 1)[1]
    base = io.open(BASE, encoding='utf-8', newline='').read()
    doc = Doc(base)
    for i, (nm, fn) in enumerate(ORDER[:upto]):
        before = doc.t
        fn(doc)
        print('[round %d] %-9s lines %5d -> %5d  bytes %6d -> %6d' %
              (i + 1, nm, before.count('\n'), doc.t.count('\n'),
               len(before.encode()), len(doc.t.encode())))
    out = doc.t
    if dst:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        io.open(dst, 'w', encoding='utf-8', newline='\n').write(out)
    print('final: %d bytes / %d lines / md5 %s / crlf %d' %
          (len(out.encode()), out.count('\n'), bh(out), out.count('\r')))
    with io.open(SD + 'ledger_%s_%d.txt' % (pkg, upto), 'w', encoding='utf-8', newline='\n') as f:
        for r in doc.ledger:
            f.write('%-46s old %3d new %3d  dB %+d\n' % r)
        f.write('TOTAL edits %d\n' % len(doc.ledger))

main()
