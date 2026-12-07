# -*- coding: utf-8 -*-
import io, sys
for name in sys.argv[1:]:
    p = 'ops/radius/%s/NOTES.md' % name
    t = io.open(p, encoding='utf-8', errors='replace').read()
    print('=' * 30, name, len(t))
    print(t)
