# -*- coding: utf-8 -*-
"""Task 1: dedupe build/shots_pending.tsv (backup first). New file, read-only elsewhere."""
import os, hashlib
from collections import Counter

P = 'build/shots_pending.tsv'
BAK = 'build/shots_pending.bak.tsv'

raw = open(P, 'rb').read()
print('original: %d bytes md5=%s' % (len(raw), hashlib.md5(raw).hexdigest()))
assert not os.path.exists(BAK), 'backup already exists: %s' % BAK
open(BAK, 'wb').write(raw)
print('backup written: %s (%d bytes, byte-identical=%s)'
      % (BAK, len(raw), open(BAK, 'rb').read() == raw))

text = raw.decode('utf-8')
lines = text.split('\n')
trailing_empty = bool(lines) and lines[-1] == ''
if trailing_empty:
    lines = lines[:-1]
cr_tail = sum(1 for l in lines if l.endswith('\r'))
recs = [l[:-1] if l.endswith('\r') else l for l in lines]
print('raw split-by-LF lines: %d (trailing empty: %s), lines ending with CR: %d'
      % (len(lines) + (1 if trailing_empty else 0), trailing_empty, cr_tail))


def field_dist(rows):
    return dict(Counter(r.count('\t') + 1 for r in rows))


def sid_list(rows):
    return [r.split('\t')[1] if r.count('\t') >= 1 else '' for r in rows]


before_fd = field_dist(recs)
before_dup = {k: v for k, v in Counter(sid_list(recs)).items() if v > 1}
print('BEFORE: records=%d field-count dist=%s' % (len(recs), before_fd))
print('BEFORE: duplicate sids=%s' % before_dup)

seen = set()
keep = []
removed = []
for l in recs:
    if l in seen:
        removed.append(l)
        continue
    seen.add(l)
    keep.append(l)

print('removed records (%d):' % len(removed))
for l in removed:
    print('  - %r' % l)

out = '\n'.join(keep) + '\n'
open(P, 'wb').write(out.encode('utf-8'))
print('new file: %d bytes md5=%s' % (len(out.encode('utf-8')), hashlib.md5(out.encode('utf-8')).hexdigest()))

after_raw = open(P, 'rb').read()
after_text = after_raw.decode('utf-8')
after_lines = after_text.split('\n')
after_trailing = bool(after_lines) and after_lines[-1] == ''
if after_trailing:
    after_lines = after_lines[:-1]
after_recs = [l for l in after_lines if l != '']
print('AFTER: records=%d total LF-lines=%d trailing empty=%s'
      % (len(after_recs), len(after_lines) + (1 if after_trailing else 0), after_trailing))
print('AFTER: field-count dist=%s' % field_dist(after_recs))
after_dup = {k: v for k, v in Counter(sid_list(after_recs)).items() if v > 1}
print('AFTER: duplicate sids=%s' % (after_dup if after_dup else 'NONE'))
print('AFTER: exact duplicate records=%s'
      % ({k: v for k, v in Counter(after_recs).items() if v > 1} or 'NONE'))
print('AFTER: lines ending with CR=%d' % sum(1 for l in after_lines if l.endswith('\r')))


def selfcheck(path):
    b = open(path, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [ord(c) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('selfcheck %-28s lines=%-4d CRLF=%d BOM=%s ctrl=%d U+FFFD=%d'
          % (path, len(t.split('\n')) - 1, b.count(b'\r\n'),
             b[:3] == b'\xef\xbb\xbf', len(ctrl), t.count('\ufffd')))


selfcheck(P)
selfcheck(BAK)
print('NOTE: the .bak intentionally keeps the original bytes (including its 1 CRLF).')
