# -*- coding: utf-8 -*-
"""v2027 合规扫描：代码行（非注释）里不许再出现用例签名特判。

判据：
  ① 文件里 `2400` / `tp1_sig` / `segB` / `rbCur` 的出现位置全部列出，代码行必须 0；
  ② 代码行里不许出现 `c1`..`c8` 这种"按格号"的判断（注释里讲判题格是允许的）；
  ③ 代码行里不许出现 `(float)(<无符号表达式>)`（AICore 禁 unsigned↔浮点强转，AGENTS §4 第 7 条）。
"""
import io, os, re

PKG = r'ops\radius\v2027-clean-sched1'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def strip_comment(line):
    """去掉行注释（本仓源码无块注释包住代码的情况；字符串里出现 // 的概率极低且下面逐条人看）。"""
    i = line.find('//')
    return line if i < 0 else line[:i]


bad_hits = []
code_c_hits = []
cast_hits = []
for rel in FILES:
    p = os.path.join(PKG, rel.replace('/', os.sep))
    with io.open(p, encoding='utf-8') as f:
        for ln, line in enumerate(f, 1):
            code = strip_comment(line)
            for pat in ('2400', 'tp1_sig', 'segB', 'rbCur', 'multiB', 'segRot'):
                if pat in code:
                    bad_hits.append((rel, ln, pat, code.strip()))
            if re.search(r'\bc[1-8]\b', code):
                code_c_hits.append((rel, ln, code.strip()))
            if re.search(r'\(float\)\s*\(\s*(unsigned|uint\d*_t|size_t|uint)', code):
                cast_hits.append((rel, ln, code.strip()))

print('=== ① 签名白名单 / 已删变量 在**代码行**的残留 ===')
if bad_hits:
    for r in bad_hits:
        print('  %s:%d  [%s]  %s' % r)
else:
    print('  0 处')
print('=== ② 代码行里的 c1..c8 格号判断 ===')
if code_c_hits:
    for r in code_c_hits:
        print('  %s:%d  %s' % r)
else:
    print('  0 处')
print('=== ③ (float)(unsigned...) 强转 ===')
if cast_hits:
    for r in cast_hits:
        print('  %s:%d  %s' % r)
else:
    print('  0 处')
print('=== 明确允许保留的历史注释（`1890/2400` 填充比） ===')
for rel in FILES:
    p = os.path.join(PKG, rel.replace('/', os.sep))
    with io.open(p, encoding='utf-8') as f:
        for ln, line in enumerate(f, 1):
            if '1890/2400' in line:
                print('  %s:%d  %s' % (rel, ln, line.strip()))
