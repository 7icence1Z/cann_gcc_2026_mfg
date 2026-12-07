# -*- coding: utf-8 -*-
"""建 v718-spbuild：整目录复制 v717-spfix，只在「建表段结束、扫描段开始」处插一条恒真的
`return false`（读数取自 UB，编译器证不出常量 ⇒ 建表不会被当死码删掉）。"""
import hashlib
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v717-spfix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v718-spbuild')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t

anchor = """    PipeBarrier<PIPE_ALL>();

    // ---------------- 7. 逐查询"""
assert t.count(anchor) == 1, t.count(anchor)
probe = """    PipeBarrier<PIPE_ALL>();

    // ---------------- 6.5 [v718 · 建表探针] ----------------
    //   到这里为止，**点重排（计数排序 pass A/B）+ 两张偏移表**全部建完：GM 只读、UB 已写、
    //   前缀和/游标一致性复查已通过。下一段（逐查询扫格 / 位图 / 取出 / 写回 out）**一句都不执行**。
    //   ⇒ 这一发把 c6 的 Runtime Error 二分在「建表段」与「扫描/写回段」之间：
    //     · 若 c6 不再 RE ⇒ RE 在扫描/写回段（下一步只查第 7 段）；
    //     · 若 c6 仍 RE  ⇒ RE 在建表段，或与 UB 布局/编译期有关（与执行到的语句无关）。
    //   读数取自 UB：编译器证不出 `curt[0]` 是常量 ⇒ 整段建表不会被当死码删掉；
    //   而 `curt[0]` 恒等于 0 ⇒ 条件恒真 ⇒ 恒 `return false`，输出由父本路径补齐（语义不变、无收益）。
    if (curt.GetValue((uint32_t)0) >= 0) { return false; }

    // ---------------- 7. 逐查询"""
t = t.replace(anchor, probe)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)

raw = io.open(p, 'rb').read()
print('v718 bytes', len(raw), 'crlf', raw.count(b'\r\n'), 'md5', hashlib.md5(raw).hexdigest().upper())
print('probe count', t.count('if (curt.GetValue((uint32_t)0) >= 0) { return false; }'))
# 与 v717 的差异行数
a = io.open(os.path.join(ROOT, 'ops', 'radius', 'v717-spfix', 'op_kernel', 'radius.cpp'),
            encoding='utf-8', newline='').read()
da, db = a.split('\n'), t.split('\n')
import difflib
d = [l for l in difflib.unified_diff(da, db, lineterm='', n=0)]
print('diff hunks lines', len(d))
for l in d:
    print(l[:140])
