# -*- coding: utf-8 -*-
import io
p = r'build\c6own\t4_get_census.py'
t = io.open(p, encoding='utf-8').read()
subs = [
    ("'static uintptr_t g_ra_a[1024];\\n'", "'static unsigned long long g_ra_a[1024];\\n'"),
    ("'static void g_ra_add(uintptr_t aa) {\\n'", "'static void g_ra_add(unsigned long long aa) {\\n'"),
    ("g_ra_add((uintptr_t)__builtin_return_address(0)); } return p[i]; }",
     "g_ra_add((unsigned long long)(size_t)__builtin_return_address(0)); } return p[i]; }"),
    ("g_ra_add((uintptr_t)__builtin_return_address(0)); } p[i] = v; }",
     "g_ra_add((unsigned long long)(size_t)__builtin_return_address(0)); } p[i] = v; }"),
]
for old, new in subs:
    assert t.count(old) >= 1, old[:60]
    t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched uintptr')
