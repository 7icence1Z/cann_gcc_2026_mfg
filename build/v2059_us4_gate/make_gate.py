# -*- coding: utf-8 -*-
"""[v2059] 生成 build/v2059_us4_gate/gate_v2059.py —— 由冻结的
build/v2035_us4_body/suite_us4_sort.py 逐字复制，只换两处：默认包名 + 自己的 `_out` 目录。
（不是常设门禁；与父脚本同源，保证 69 条用例矩阵逐字不变。）
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_us4_sort.py')
DST = os.path.join(HERE, 'gate_v2059.py')

with io.open(SRC, encoding='utf-8', newline='') as f:
    txt = f.read()

subs = [
    ("OUTD = os.path.join(BUILD, 'v2035_us4_body', '_out')",
     "OUTD = os.path.join(BUILD, 'v2059_us4_gate', '_out')"),
    ("PKG = argv[0] if argv else 'v2033-us4-break5'",
     "PKG = argv[0] if argv else 'v2059-us4-directcs'"),
    ("python -X utf8 -B build/us4_break5/_suite_us4.py [包名，默认 v2033-us4-break5]",
     "python -X utf8 -B build/v2059_us4_gate/gate_v2059.py [包名，默认 v2059-us4-directcs]"),
    ("// 自动生成，勿手改（build/us4_break5/_suite_us4.py）  %s  col=%s",
     "// 自动生成，勿手改（build/v2059_us4_gate/gate_v2059.py）  %s  col=%s"),
]
for old, new in subs:
    if txt.count(old) != 1:
        raise SystemExit('替换目标不唯一：%r -> %d' % (old[:50], txt.count(old)))
    txt = txt.replace(old, new)

head = (
    '# -*- coding: utf-8 -*-\n'
    '"""[v2059-us4-directcs] 本文件 = `build/v2035_us4_body/suite_us4_sort.py` 的**逐字副本**\n'
    '（由 `build/v2059_us4_gate/make_gate.py` 生成），只改两处：默认包名 → `v2059-us4-directcs`、\n'
    '输出目录 → `build/v2059_us4_gate/_out`。69 条用例矩阵（vec 29 + seg 13 + US4 27）逐字不变。\n'
    '"""\n'
)
# 去掉父脚本自己的 `# -*- coding` 行与它的模块 docstring 头，换成上面的说明
if txt.startswith('# -*- coding: utf-8 -*-\n'):
    txt = txt[len('# -*- coding: utf-8 -*-\n'):]
else:
    raise SystemExit('父脚本头部形态变了')
if not txt.startswith('"""'):
    raise SystemExit('父脚本 docstring 形态变了')
txt = head + txt

os.makedirs(HERE, exist_ok=True)
with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('wrote %s  (%d B, CRLF=%d)' % (DST, os.path.getsize(DST),
                                     io.open(DST, 'rb').read().count(b'\r\n')))
