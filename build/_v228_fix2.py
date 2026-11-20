# -*- coding: utf-8 -*-
"""① 终检脚本的口径修正（只对 4 个上传文件 + NOTES 要求 LF；其余 4 个非上传文件要求与 v218 逐字节相同）；
② 在 NOTES §3 末尾补一句"op_host/CMakeLists.txt 的 CRLF 是照抄基线、不在 4 文件上传集里"。"""
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- ① 终检脚本 ----
p = os.path.join(ROOT, 'build', '_v228_09_final_check.py')
s = io.open(p, 'r', encoding='utf-8').read()
old = """    ok = True
    rows = []
    for rel in FILES:
        p = os.path.join(VDIR, rel)
        data = open(p, 'rb').read()
        cr = data.count(b'\\r\\n')
        bare_cr = data.count(b'\\r') - cr
        ctrl = sorted({b for b in data if b < 0x20 and b not in (0x0a, 0x09)})
        want_md5, want_n = MD5[rel]
        got_md5, got_n = md5(p), len(data)
        good = (cr == 0 and bare_cr == 0 and not ctrl and got_md5 == want_md5
                and got_n == want_n)
        ok = ok and good
        rows.append('%-30s %s %6d B  crlf=%d bare_cr=%d ctrl=%s  %s'
                    % (rel, got_md5, got_n, cr, bare_cr, ctrl, 'OK' if good else 'FAIL'))
"""
new = """    # 口径：tools/pack_gate.py 的 A6 只查 **4 个上传文件**（radius.cpp / *_tiling.h /
    # tiling_key_*.h / op_host/*.cpp）。其余 4 个（两个 CMakeLists、README）不在上传集里，
    # 只要求与 v218 **逐字节相同**（即 CRLF 状况照抄基线，不引入新差异）。
    UPLOAD4 = {'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
               'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'}
    ok = True
    rows = []
    for rel in FILES:
        p = os.path.join(VDIR, rel)
        data = open(p, 'rb').read()
        cr = data.count(b'\\r\\n')
        bare_cr = data.count(b'\\r') - cr
        ctrl = sorted({b for b in data if b < 0x20 and b not in (0x0a, 0x09)})
        want_md5, want_n = MD5[rel]
        got_md5, got_n = md5(p), len(data)
        if rel in UPLOAD4:
            rule = '上传文件：须 LF-only'
            good = (cr == 0 and bare_cr == 0 and not ctrl and got_md5 == want_md5
                    and got_n == want_n)
        else:
            rule = '非上传：须与 v218 逐字节同'
            good = (got_md5 == want_md5 and got_n == want_n)
        ok = ok and good
        rows.append('%-30s %s %6d B  crlf=%d bare_cr=%d ctrl=%s  %s  [%s]'
                    % (rel, got_md5, got_n, cr, bare_cr, ctrl,
                       'OK' if good else 'FAIL', rule))
"""
assert s.count(old) == 1
s = s.replace(old, new)
assert '\r' not in s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

# ---- ② NOTES §3 补一句 ----
p = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'NOTES.md')
s = io.open(p, 'r', encoding='utf-8').read()
anchor = '全部文件 LF-only（`\\r\\n` 计数 = 0，无 0x00–0x1F 控制字符，除 `\\n`/`\\t`）。'
assert s.count(anchor) == 1, s.count(anchor)
note = ('行尾与 CRLF 的准确口径（避免误读）：`tools/pack_gate.py` 的 A6 行尾检查只覆盖 **4 个上传文件**\n'
        '（`op_kernel/radius.cpp` / `op_kernel/radius_tiling.h` / `op_kernel/tiling_key_radius.h` / `op_host/radius.cpp`），\n'
        '这四个在 v228 里都是 **LF-only、0 处 CRLF**（另有 `NOTES.md` 也是 LF-only）。\n'
        '不在上传集里的 `op_host/CMakeLists.txt` **带 24 处 CRLF**，但那是与 v218 **逐字节相同**的照抄\n'
        '（md5 `8FE847F485347A13C04F6FACA721C014`，v218 的门禁同样 PASS），我**故意不动**它以免破坏"其余 7 文件逐字节不变"这条。\n'
        '⇒ 上传面（4 文件）零 CRLF；`README.md` / 两个 `CMakeLists.txt` 不进编译面。')
s = s.replace(anchor, anchor + '\n\n' + note)
assert '\r' not in s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched final_check + NOTES §3')
