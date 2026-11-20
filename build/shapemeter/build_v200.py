# -*- coding: utf-8 -*-
"""建 v200-pystart：底座 v198-localj，唯一改动 = seg 分支的扫描起点 `xb = a.px[b]` -> `xb = a.py[b]`（+ 钳位）。

lead 的规格（2026-11-17 18:10）：
- 起点用 py[b]（查询批的起始号）；xe 仍 = a.n；`m > n` 时 py[b] 可能超过 n ⇒ 钳到 n（循环不进，该查询全 -1,-1）。
- 副作用已知并接受：剔除判据 `(j - xb) == (i - yb)` 随之变成 `(j - py[b]) == (i - py[b])` ⟺ 全局 `j == i`。
  ⇒ 这是**双变量**改动，NOTES 必须写明，不许装单变量。
写文件显式 `newline='\n'`（CRLF 会被 A6 拦下）。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'ops' / 'radius' / 'v198-localj'
DST = ROOT / 'ops' / 'radius' / 'v200-pystart'

OLD = """                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾"""
NEW = """                xb = a.py[b];      // [v200] 起点改用查询批的起始号 py[b]（不是 px[b]）
                if (xb > a.n) { xb = a.n; }   // [v200] m > n 时 py[b] > n ⇒ 钳到 n，循环不进 ⇒ 该查询全 (-1,-1)
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾"""


def wr(p: Path, text: str):
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def rd(p: Path) -> str:
    with open(p, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for f in sorted(DST.rglob('*')):
    if f.is_file():
        wr(f, rd(f).replace('\r\n', '\n'))

k = DST / 'op_kernel' / 'radius.cpp'
src = rd(k)
n = src.count(OLD)
print('锚点命中次数 = %d' % n)
if n != 1:
    sys.exit('锚点不唯一/找不到：%d' % n)
wr(k, src.replace(OLD, NEW, 1))

a = rd(k).splitlines()
b = rd(SRC / 'op_kernel' / 'radius.cpp').splitlines()
import difflib
print('--- op_kernel/radius.cpp 相对 v198 ---')
for line in difflib.unified_diff(b, a, 'v198', 'v200', lineterm='', n=1):
    print(line)
data = k.read_bytes()
print('\nradius.cpp %d B  md5=%s  CRLF=%d'
      % (len(data), hashlib.md5(data).hexdigest(), data.count(b'\r\n')))
