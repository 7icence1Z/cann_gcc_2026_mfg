# -*- coding: utf-8 -*-
"""把 NOTES.md 里"逐字"块缺失/压平的行，按日志原文精确回填（不做任何手工重排）。"""
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
NP = 'ops/radius/v226-pxbatch/NOTES.md'

notes = io.open(NP, encoding='utf-8', newline='').read().split('\n')


def loglines(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


abc = loglines('build/_v226_abc.log')
cd = loglines('build/_v226_03_cell_diff_rerun.log')

# --- 1) 修 §4.2 表格里被压平列宽的那一行 -------------------------------------
target_r = [ln for ln in cd if ln.startswith('  wrap-attrlocal-global-dist ')]
assert len(target_r) == 1, target_r
hit = [i for i, ln in enumerate(notes) if ln.startswith('  wrap-attrlocal-global-dist ')]
assert len(hit) == 1, hit
print('列宽修正: %r -> %r' % (notes[hit[0]], target_r[0]))
notes[hit[0]] = target_r[0]

# --- 2) §4.2 补日志头部（第 1..10 行，逐字）--------------------------------
i_case = [i for i, ln in enumerate(notes)
          if ln.rstrip().startswith('  case00 bx=1 by=1 D=2 k=8 n=60 m=20')]
assert len(i_case) == 1, i_case
head = cd[0:10]                      # 跑之前 md5 / 空行 / ---- stdout/stderr 逐字 ----
assert cd[9].rstrip() == '---- stdout/stderr 逐字 ----', cd[9]
notes[i_case[0]:i_case[0]] = head
print('§4.2 头部插入 %d 行' % len(head))

# --- 3) §4.2 补收尾两行（逐字结束 / 漂移）----------------------------------
i_rc = [i for i, ln in enumerate(notes) if ln.rstrip() == 'cell_diff rc = 0']
assert len(i_rc) == 1, i_rc
tail = [cd[91], cd[92]]              # ---- 逐字结束 ---- / 跑之后 md5 漂移的文件 = 无
assert cd[91].rstrip() == '---- 逐字结束 ----', cd[91]
assert cd[92].startswith('跑之后 md5 漂移的文件'), cd[92]
notes[i_rc[0]:i_rc[0]] = tail
print('§4.2 收尾插入 2 行')

# --- 4) §3.1 补 A/B/C 日志头部（第 1..11 行，逐字）-------------------------
i_s32 = [i for i, ln in enumerate(notes) if ln.rstrip() == '### §3.2 A 组：`ptr_x == ptr_y` ⇒ 必须**逐字节相同**']
assert len(i_s32) == 1, i_s32
assert abc[9].startswith('私有 exe：'), abc[9]
block = ['日志 `build/_v226_abc.log` 的头部逐字（`私有 exe` 那一行就是"没碰共享 `radius_io.exe`"的凭据）：',
         '',
         '```'] + abc[0:11] + ['```', '']
notes[i_s32[0]:i_s32[0]] = block
print('§3.1 头部插入 %d 行' % len(block))

text = '\n'.join(notes)
data = text.encode('utf-8')
assert b'\r\n' not in data
bad = [b for b in data if b < 0x20 and b not in (0x0a, 0x09)]
assert not bad, bad[:5]
with io.open(NP, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)
print('NOTES.md 已写回：%d B / %d 行' % (len(data), text.count('\n')))
sys.exit(0)
