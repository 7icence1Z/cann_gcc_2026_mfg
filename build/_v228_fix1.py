# -*- coding: utf-8 -*-
"""一次性修补 build/_v228_edge.py 的 run_one 参数（r2 / pool）。"""
import io

p = r'build/_v228_edge.py'
s = io.open(p, 'r', encoding='utf-8').read()
subs = [
 ('                    Exp exp, const int64_t *r1_show, int64_t nshow, int64_t pool) {',
  '                    Exp exp, const int64_t *r1_show, int64_t nshow, int64_t pool,\n                    float r2v) {'),
 ('    a.r2 = 1.0f;\n    a.ignSame = ign;',
  '    a.r2 = r2v;\n    a.ignSame = ign;'),
 ('v228 ? Exp{0, 4} : Exp{4, 0}, sh0, 0, v228 ? 0 : 10);',
  'v228 ? Exp{0, 4} : Exp{4, 0}, sh0, 0, v228 ? 0 : 10, 1.0f);'),
 ('v228 ? Exp{20, 0} : Exp{0, 20}, v228 ? sh228 : sh218, 4, v228 ? 5 : 0);',
  'v228 ? Exp{20, 0} : Exp{0, 20}, v228 ? sh228 : sh218, 4, v228 ? 5 : 0, 1.0f);'),
 ('run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, false, 0, Exp{0, 0}, sh0, 0, 1);',
  'run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, false, 0, Exp{0, 0}, sh0, 0, 4, 1.0f);'),
 ('run_one("r2=0", 5, 3, 2, 2, 10, 0, 5, true, false, 15, Exp{0, 15}, sh0, 0, 1);',
  'run_one("r2=0", 5, 3, 2, 2, 10, 0, 5, true, false, 15, Exp{0, 15}, sh0, 0,\n'
  '                v228 ? 5 : 10, 0.0f);'),
 ('run_one("bx=0 seg=1", 4, 4, 0, 2, 10, 0, 4, true, true, 16, Exp{0, 16}, sh0, 0, 1);',
  'run_one("bx=0 seg=1", 4, 4, 0, 2, 10, 0, 4, true, true, 16, Exp{0, 16}, sh0, 0,\n'
  '                v228 ? 4 : 10, 1.0f);'),
 ('run_one("by=0", 5, 2, 2, 0, 10, 0, 5, true, false, 10, Exp{10, 0}, sh0, 0, 1);',
  'run_one("by=0", 5, 2, 2, 0, 10, 0, 5, true, false, 10, Exp{10, 0}, sh0, 0,\n'
  '                v228 ? 5 : 10, 1.0f);'),
 ('v228 ? sh228 : sh218, 6, v228 ? 6 : 18);',
  'v228 ? sh228 : sh218, 6, v228 ? 6 : 18, 1.0f);'),
 ('run_one("bx=1 by=1 seg=0", 5, 4, 1, 1, 10, 0, 5, false, false, 20, Exp{20, 0},\n'
  '                sh0, 0, 1);',
  'run_one("bx=1 by=1 seg=0", 5, 4, 1, 1, 10, 0, 5, false, false, 20, Exp{20, 0},\n'
  '                sh0, 0, v228 ? 5 : 10, 1.0f);'),
]
for a, b in subs:
    n = s.count(a)
    assert n == 1, (n, a[:60])
    s = s.replace(a, b)
assert '\r' not in s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
