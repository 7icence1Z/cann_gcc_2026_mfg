
import io
parts = []
for i in (1, 2, 3):
    parts.append(io.open('build/v2109_notes_p%d.md' % i, 'r', encoding='utf-8', newline='').read())
txt = ''.join(parts).replace('@@', chr(96))
assert chr(96) in txt
data = txt.encode('utf-8')
io.open('ops/radius/v2109-c5-qtail-hist2/NOTES.md', 'w', encoding='utf-8', newline='\n').write(txt)
print('NOTES bytes', len(data), 'CR', data.count(b'\r'), 'lines', txt.count(chr(10)) + 1)
print('codepoints<0x20 (excl \\n\\t):', [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'][:8])
import hashlib
print('md5', hashlib.md5(data).hexdigest())
