import os, re, pathlib

root = pathlib.Path(os.path.expanduser('~')) / '.agents' / 'skills'
patched = 0
for d in sorted(root.iterdir()):
    if not d.is_dir() or not d.name.startswith('kw-'):
        continue
    f = d / 'SKILL.md'
    if not f.exists():
        continue
    t = f.read_text(encoding='utf-8-sig')
    if t.lstrip().startswith('---'):
        print('skip(fm)', d.name)
        continue
    m = re.search(r'##\s*Purpose\s*\n+(.+?)(?:\n\n|\n##)', t, re.S)
    if m:
        desc = ' '.join(m.group(1).split())
    else:
        first = [ln for ln in t.split('\n') if ln.strip() and not ln.startswith('#')]
        desc = ' '.join(first[0].split()) if first else d.name
    desc = desc[:300].replace('"', "'")
    name = d.name[3:]
    fm = '---\nname: %s\ndescription: %s\n---\n\n' % (name, desc)
    f.write_text(fm + t, encoding='utf-8', newline='\n')
    patched += 1
print('patched', patched)
