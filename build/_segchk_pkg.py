# -*- coding: utf-8 -*-
"""判题包「上传后能不能编过」的本地静态体检 —— 第 219 炮 Compile Error 换来的门禁。

## 为什么需要它

平台只上传 **4 个文件**（v441 NOTES §1 定案）：

    op_kernel/radius.cpp      -> kernel_cpp
    op_kernel/radius_tiling.h -> tiling_h
    op_kernel/tiling_key_radius.h -> tiling_key_h
    op_host/radius.cpp        -> host_cpp

而本地的 `_suite_vec.py` / `_suite_seg.py` / `hostsim` 只抽 `[CORE-BEGIN]..[CORE-END]`
里的标量/向量核心，用的是 **harness 自己那份 `RadiusCoreArgs`**，从不编译
`KernelRadius::Process()` / `Init(tiling)` 那段 ⇒ 内核里任何 `td.X` / `td_.X`
只要 `RadiusTilingData` 里没有，**本地永远看不见，上机就是 Compile Error**。

第 219 炮 `v543-segvec`（sid `6b027c4d…`，见该包 NOTES §9）就是这么炸的：
内核是从 devlab 孪生 `_pkg543`（**WR511 仪器版**，host+tiling 都带 `diag`）恢复的，
而判题包自己的 `radius_tiling.h` 没有 `diag` ⇒ `args_.diag = td.diag;` 与
`if ((td_.diag & 4u) != 0u)` 两处 "no member named 'diag'"。

## 检查什么

1. `radius_tiling.h` 里 `struct RadiusTilingData` 的成员集合；
2. 内核里每一个 `td.<成员>` / `td_.<成员>` 都必须在上面这一集合里；
3. host 里每一个 `tiling-><成员>` 也必须在集合里；
4. 内核/host 的 `#include "..."` 不得指向 4 文件之外的本地头（v441 的 5 文件坑）；
5. 包里是否有 4 文件之外的源文件（只告警：CMakeLists/NOTES.md 不随包上传）。

用法：
    python -X utf8 -B build\\_segchk_pkg.py ops/radius/v543-segvec [更多包...]
退出码 0 = 全部 `PKG OK`。
"""

import io
import os
import re
import sys

KERNEL = os.path.join('op_kernel', 'radius.cpp')
TILING = os.path.join('op_kernel', 'radius_tiling.h')
TKEY = os.path.join('op_kernel', 'tiling_key_radius.h')
HOST = os.path.join('op_host', 'radius.cpp')
UPLOAD = [KERNEL, TILING, TKEY, HOST]
# 平台自带的系统头 / 框架头，允许 include
SYS_OK = ('kernel_operator', 'kernel_tiling', 'kernel_utils', 'tikcfw', 'cstdint',
          'stdint', 'cmath', 'cstdio', 'limits', 'type_traits')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as f:
        return f.read()


def struct_members(text, name):
    """取 `struct <name> { ... };` 大括号里的成员名（按 '类型 名字;' 扫）。"""
    m = re.search(r'struct\s+' + name + r'\s*\{(.*?)\n\};', text, re.S)
    if not m:
        m = re.search(r'struct\s+' + name + r'\s*\{(.*?)\n\}\s*;', text, re.S)
    if not m:
        return None
    body = m.group(1)
    body = re.sub(r'//[^\n]*', '', body)          # 去行注释
    body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
    out = []
    for decl in body.split(';'):
        decl = decl.strip()
        if not decl:
            continue
        mm = re.match(r'^[A-Za-z_][\w:<>,\s\*&]*?[\s\*&]([A-Za-z_]\w*)$', decl)
        if mm:
            out.append(mm.group(1))
    return out


def line_of(text, pos):
    return text.count('\n', 0, pos) + 1


def strip_comments(text):
    """把注释换成等长空白（保留换行 ⇒ 行号不变）。

    必须做：解释性注释里会引用 `td.diag` 这种字样（本包 L2340 就是这样），
    直接按正则扫会把注释当代码报 FAIL（第一版检查器真的误报了一次）。
    """
    def blank(m):
        s = m.group(0)
        return ''.join('\n' if ch == '\n' else ' ' for ch in s)
    text = re.sub(r'/\*.*?\*/', blank, text, flags=re.S)
    text = re.sub(r'//[^\n]*', blank, text)
    return text


def check_pkg(pkg):
    print('=' * 78)
    print('PKG: %s' % pkg)
    bad = []
    warn = []
    for rel in UPLOAD:
        p = os.path.join(pkg, rel)
        if not os.path.isfile(p):
            bad.append('缺上传文件: %s' % rel)
    if bad:
        for b in bad:
            print('  FAIL  %s' % b)
        print('RESULT: PKG FAIL (%s)' % pkg)
        return 1

    tiling_text = read(os.path.join(pkg, TILING))
    members = struct_members(tiling_text, 'RadiusTilingData')
    if members is None:
        print('  FAIL  在 %s 里找不到 struct RadiusTilingData' % TILING)
        print('RESULT: PKG FAIL (%s)' % pkg)
        return 1
    mset = set(members)
    print('  tiling 成员(%d): %s' % (len(mset), ' '.join(members)))

    # -- 2/3 成员访问核对 ---------------------------------------------------
    ktext = read(os.path.join(pkg, KERNEL))
    htext = read(os.path.join(pkg, HOST))
    kcode = strip_comments(ktext)
    hcode = strip_comments(htext)
    for tag, text, rel, pat in (
            ('kernel', kcode, KERNEL, r'\btd_?\s*\.\s*([A-Za-z_]\w*)'),
            ('host  ', hcode, HOST, r'\btiling\s*->\s*([A-Za-z_]\w*)')):
        seen = {}
        for mm in re.finditer(pat, text):
            seen.setdefault(mm.group(1), []).append(line_of(text, mm.start()))
        for name, lines in sorted(seen.items()):
            if name not in mset:
                bad.append('%s 用了 `%s.%s`，但 RadiusTilingData 没有该成员（L%s）'
                           % (tag, 'td' if tag == 'kernel' else 'tiling->', name,
                              ','.join(str(x) for x in lines[:6])))
        print('  %s 引用 tiling 成员 %d 个' % (tag.strip(), len(seen)))

    # -- 4 头文件闭包 -------------------------------------------------------
    #   只查**同目录本地头**（不含 '/'）：平台框架头走子目录（register/、tiling/platform/…），
    #   一定存在；v441 踩的坑是自建同目录头 `radius_probe.h` 不随包上传。
    for rel, text in ((KERNEL, kcode), (HOST, hcode)):
        for mm in re.finditer(r'#\s*include\s*"([^"]+)"', text):
            inc = mm.group(1)
            base = os.path.basename(inc)
            if '/' in inc.replace('\\', '/') or any(s in base for s in SYS_OK):
                continue
            cand = [r for r in UPLOAD if os.path.basename(r) == base]
            if not cand:
                bad.append('%s 里 `#include "%s"` 指向 4 个上传文件之外（平台不会上传）'
                           % (rel, inc))
            elif not os.path.isfile(os.path.join(pkg, cand[0])):
                bad.append('%s 里 `#include "%s"` 找不到对应上传文件' % (rel, inc))

    # -- 5 包内多余源文件（只告警）------------------------------------------
    for root, _dirs, files in os.walk(pkg):
        for f in files:
            full = os.path.relpath(os.path.join(root, f), pkg).replace('\\', '/')
            if full in [u.replace('\\', '/') for u in UPLOAD]:
                continue
            if f.endswith(('.cpp', '.h', '.hpp')):
                warn.append('4 文件之外的源文件: %s（不随包上传，若被 include 会编错）' % full)

    for w in warn:
        print('  WARN  %s' % w)
    if bad:
        for b in bad:
            print('  FAIL  %s' % b)
        print('RESULT: PKG FAIL (%s)  <%d 处>' % (pkg, len(bad)))
        return 1
    print('RESULT: PKG OK (%s)' % pkg)
    return 0


def main(argv):
    pkgs = argv[1:]
    if not pkgs:
        root = os.path.join('ops', 'radius')
        pkgs = [os.path.join(root, d) for d in sorted(os.listdir(root))
                if os.path.isdir(os.path.join(root, d))]
    rc = 0
    for p in pkgs:
        rc |= check_pkg(p.rstrip('\\/'))
    print('=' * 78)
    print('RESULT: ALL PKG OK' if rc == 0 else 'RESULT: PKG FAIL 总数=%d' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
