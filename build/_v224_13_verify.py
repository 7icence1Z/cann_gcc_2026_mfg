# -*- coding: utf-8 -*-
"""[v224] 终检：NOTES.md 里贴的每一段"原文"都必须与当前日志/当前输出逐字相同。

检查项：
  1. 门禁块（marker 包围） == 现场重跑 pre_submit 的 stdout；
  2. cell_diff 12 行逐用例 + 升序前 6 == build/_v224_02_cell_diff.log 的对应行；
  3. A/B/C 块 == build/_v224_04_abc.log；
  4. 退化块 == build/_v224_07_edge.log；
  5. 体检结论两行 == 现场重跑 build/_v224_11_check.py 的结论行；
  6. §2 diff 块 == build/_v224_05_diff_u0.patch；
  7. NOTES.md 自身 CRLF = 0、控制字符 = 0。
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTES = os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal', 'NOTES.md')
fails = []


def read(path):
    with io.open(path, 'r', encoding='utf-8') as fh:
        return fh.read().replace('\r\n', '\n')


notes = read(NOTES)


def between(text, a, b):
    i = text.index(a) + len(a)
    j = text.index(b)
    chunk = text[i:j].strip('\n')
    lines = chunk.split('\n')
    # 去掉首尾的 ``` 围栏
    if lines and lines[0].strip() == '```':
        lines = lines[1:]
    if lines and lines[-1].strip() == '```':
        lines = lines[:-1]
    return '\n'.join(lines)


def norm(s):
    return '\n'.join(l.rstrip() for l in s.strip('\n').split('\n'))


def check(name, got, want):
    ok = norm(got) == norm(want)
    print('%-46s %s' % (name, 'OK' if ok else 'MISMATCH'))
    if not ok:
        fails.append(name)
        gl, wl = norm(got).split('\n'), norm(want).split('\n')
        for i in range(max(len(gl), len(wl))):
            g = gl[i] if i < len(gl) else '<缺行>'
            w = wl[i] if i < len(wl) else '<多行>'
            if g != w:
                print('   第 %d 行\n     NOTES: %r\n     日志 : %r' % (i + 1, g, w))
                break


# 1. 门禁
env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
p = subprocess.run([sys.executable, 'tools/pre_submit.py', 'ops/radius/v224-wrapequal',
                    '--base', 'ops/radius/v218-wrapscan'],
                   capture_output=True, cwd=ROOT, env=env)
fresh = p.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
check('[1] 门禁 stdout（现场重跑，rc=%d）' % p.returncode,
      between(notes, '<!-- v224:gate-begin -->', '<!-- v224:gate-end -->'), fresh)

# 2. cell_diff
cell = read(os.path.join(ROOT, 'build', '_v224_02_cell_diff.log'))
rows = [l for l in cell.split('\n') if l.strip().startswith('case')]
check('[2a] cell_diff 12 条逐用例', '\n'.join(
    l for l in notes.split('\n') if l.strip().startswith('case')), '\n'.join(rows))
asc = cell.split('cell                                     mismatch\n', 1)[1]
head6 = [l for l in asc.split('\n') if l.strip()][:6]
blk = notes.split('**语义格比对（全 12 用例错元素总数，升序）前 6 名**：', 1)[1]
blk = blk.split('```', 2)[1]
check('[2b] 升序前 6 名', blk, '\n'.join(head6))

# 3. A/B/C
abc = read(os.path.join(ROOT, 'build', '_v224_04_abc.log'))
seg = notes.split('A/B/C 三组亲测（真 kernel，**私有 BUILD 目录**）', 1)[1]
seg = seg.split('**stdout 逐字**：', 1)[1]
seg = seg.split('```', 2)[1]
check('[3] A/B/C 原文', seg, abc)

# 4. edge
edge = read(os.path.join(ROOT, 'build', '_v224_07_edge.log'))
seg = notes.split('`by<=0` / `m<=0` 早退 + 越界写哨兵）', 1)[1]
seg = seg.split('**stdout 逐字**：', 1)[1]
seg = seg.split('```', 2)[1]
check('[4] 退化 shape 原文', seg, edge)

# 5. 体检结论
q = subprocess.run([sys.executable, 'build/_v224_11_check.py'],
                   capture_output=True, cwd=ROOT, env=env)
chk = q.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
verd = '\n'.join([l for l in chk.split('\n')
                  if l.startswith('检查文件数') or l.startswith('LF-ONLY RESULT')])
blk = notes.split('这里只贴结论两行）', 1)[1].split('```', 2)[1]
check('[5] 体检结论两行', blk, verd)

# 6. diff
patch = read(os.path.join(ROOT, 'build', '_v224_05_diff_u0.patch'))
blk = notes.split('其中纯代码 **+15 / −25**）：', 1)[1].split('```', 2)[1]
check('[6] §2 unified=0 diff 原文', blk, patch)

# 7. NOTES 自身
with open(NOTES, 'rb') as fh:
    data = fh.read()
crlf = data.count(b'\r\n')
ctrl = sorted({c for c in data if c < 0x20 and c not in (0x0A, 0x09)})
ok = (crlf == 0 and not ctrl and b'\xef\xbb\xbf' not in data[:3])
print('%-46s %s' % ('[7] NOTES.md LF-only / 无控制字符 / 无 BOM',
                    'OK' if ok else 'MISMATCH (CRLF=%d ctrl=%s)' % (crlf, ctrl)))
if not ok:
    fails.append('[7]')

print()
print('VERIFY RESULT: %s' % ('PASS' if not fails else 'FAIL -> ' + ', '.join(fails)))
