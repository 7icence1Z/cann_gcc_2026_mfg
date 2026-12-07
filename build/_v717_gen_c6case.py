# -*- coding: utf-8 -*-
"""由 frozen 的 build/v711_c6case.py 派生 v717 专用门禁（不改原文件）。

差别只有三处：包名、输出目录、以及新增 `--tamper`：
  `--tamper` 时把**内核副本**里两处写回各改一个字节的语义：
    ① 空槽写 `(int64_t)-1, (int64_t)-1` → `-2, -2`
    ② 命中写 `i, jj` → `i, (int64_t)(jj ^ 1)`
  于是「A 列 != B 列」= **本臂确实在该形状上跑到并有写回**（阳性点火证据）；两条一起改 ⇒
  「有命中」或「有空槽」任一出现即可测到（只有"全命中且全填满"才漏，实际不存在）。
  不带 `--tamper` 跑时要求全部 A==B（语义等价）。
用法：python -X utf8 -B build\\v717_c6case.py [--tamper] [--only 子串]
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'v711_c6case.py')
DST = os.path.join(HERE, 'v717_c6case.py')

t = io.open(SRC, encoding='utf-8', newline='').read()
assert '\r\n' not in t

n0 = t.count("PKG = 'v711-c6space'")
t = t.replace("PKG = 'v711-c6space'", "PKG = 'v717-spfix'")
assert n0 == 1, n0

n1 = t.count("OUTD = os.path.join(HERE, 'research', '2dtile', '_c6space')")
t = t.replace("OUTD = os.path.join(HERE, 'research', '2dtile', '_c6space')",
              "OUTD = os.path.join(HERE, 'research', '2dtile', '_c6space_v717')")
assert n1 == 1, n1

n2 = t.count("DBG = '--dbg' in sys.argv")
t = t.replace("DBG = '--dbg' in sys.argv",
              "DBG = '--dbg' in sys.argv\nTAMPER = '--tamper' in sys.argv")
assert n2 == 1, n2

old = "    core = ab.SIM.extract_core(KERNEL)\n"
new = (
    "    core = ab.SIM.extract_core(KERNEL)\n"
    "    if vec and TAMPER:\n"
    "        k0 = core.count('(int64_t)-1, (int64_t)-1')\n"
    "        assert k0 == 1, k0\n"
    "        core = core.replace('(int64_t)-1, (int64_t)-1', '(int64_t)-2, (int64_t)-2')\n"
    "        k1 = core.count(', i, jj, a0, b0, a1, b1')\n"
    "        assert k1 == 1, k1\n"
    "        core = core.replace(', i, jj, a0, b0, a1, b1', ', i, (int64_t)(jj ^ 1), a0, b0, a1, b1')\n"
)
assert t.count(old) == 1
t = t.replace(old, new)

t = t.replace("== v711-c6space 自造用例", "== v717-spfix 自造用例")
t = t.replace("    print('RESULT: %s   (%d 个不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(SELF)))",
              "    print(('TAMPER: %d 例测到本臂写回（阳性点火）/ 共 %d' if TAMPER else\n"
              "           'RESULT: %s   (%d 个不一致 / 共 %d)')\n"
              "          % ((bad, len(SELF)) if TAMPER else ('PASS' if bad == 0 else 'FAIL', bad, len(SELF))))")

io.open(DST, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(DST, 'rb').read()
print('wrote', DST, len(raw), 'crlf', raw.count(b'\r\n'))
for pat in ['if vec and TAMPER:', 'jj ^ 1', 'TAMPER: %d 例测到', "PKG = 'v717-spfix'"]:
    print(('OK  ' if pat in t else 'MISS'), pat)
