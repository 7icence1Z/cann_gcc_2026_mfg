#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""lint_aicore_cast.py —— 本地静态检查：AICore 函数里禁止 `unsigned <-> 浮点` 强转。

为什么需要它
------------
2026-11-25 判题机实证（sid 6b0677a785ad43bbe0e43891，v980 全 8 格 Compile Error）：

    radius.cpp:1096:68: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
            for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }
    radius.cpp:1101:34: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
                Adds(ftd, ft, (float)(st * len), (int32_t)cnt);

`build/` 里所有本地 shim（`build/research/2dtile/shim2dt.h`、`build/hostwin/stub/**`）
都**不实现**这条编译器语义 ⇒ 五门全绿也照样编译不过。这是盲点清单第 4 条。
本脚本是这条规则的**唯一本地探测器**（近似，不是编译器；它只能发现，不能证明不存在）。

检测什么
--------
`(float)(EXPR)` / `(double)(EXPR)` / `half(...)` / `static_cast<float>(EXPR)`
其中 EXPR（去掉最外层括号后）**引用了无符号量**：
  * 一个在**同一文件里**被声明成 `uint8/16/32/64_t`、`size_t`、`unsigned`(含 `unsigned int/char`) 的标识符；
  * 或一个 `u` / `U` / `ul` / `ull` 后缀整数字面量（`1024u`、`sizeof(...)u` 之类不算，后者单独放行）。
**放行**（已合规）：
  * EXPR 以 `(int32_t)` / `(int64_t)` / `(int)` / `(ptrdiff_t)` 强转开头（外层已有符号中转）；
  * EXPR 是无符号量再乘除/加减**全部有符号**量 —— 本脚本判断不了，会误报，故只按"引用了无符号标识符"判，
    并**在输出里标 `[heuristic]`**，由人复看。

用法
----
    python -B build\\freesmall-tabfloat\\lint_aicore_cast.py ops\\radius\\v981-tabfloatfix
    python -B build\\freesmall-tabfloat\\lint_aicore_cast.py --all      # 扫 ops\\radius 下所有包(只读)
退出码：0 = 没发现；1 = 发现可疑点。

⚠️ 本脚本**只读**，不写任何文件，不碰 ops/ 下任何内容。
⚠️ 它是近似检查：`(float)(e * st)` 里 `e` 是 `uint32_t` ⇒ 抓得到；但 `(float)(a.i)` 里
   `a.i` 的字段类型若来自别的头文件 ⇒ 抓不到。**判题机编译日志仍是唯一权威。**
"""
import os
import re
import sys

UINT_TYPES = r'(?:uint8_t|uint16_t|uint32_t|uint64_t|size_t|unsigned(?:\s+(?:int|char|long|short))?\b)'
RE_DECL = re.compile(r'\b' + UINT_TYPES + r'\s+([A-Za-z_]\w*)')
RE_CAST = re.compile(r'(?:\(\s*(?:float|double|half)\s*\)|static_cast\s*<\s*(?:float|double|half)\s*>|'
                     r'\b(?:half)\s*\()\s*\(')
RE_UINT_LIT = re.compile(r'\b(?:0[xX][0-9a-fA-F]+|\d+)(?:[uU](?:ll|LL|l|L)?|[uU])\b')
RE_SIGNED_WRAP = re.compile(r'^\s*\(\s*(?:int32_t|int64_t|int|long|ptrdiff_t|int16_t)\s*\)')


def strip_comments(text):
    """把注释替换成等长空白（保留行号/列号）。字符串字面量保持原样。"""
    out = list(text)
    i, n = 0, len(text)
    state = None  # None / 'line' / 'block' / 'str' / 'chr'
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ''
        if state is None:
            if c == '/' and nxt == '/':
                state = 'line'
                out[i] = out[i + 1] = ' '
                i += 2
                continue
            if c == '/' and nxt == '*':
                state = 'block'
                out[i] = out[i + 1] = ' '
                i += 2
                continue
            if c == '"':
                state = 'str'
            elif c == "'":
                state = 'chr'
            i += 1
        elif state == 'line':
            if c == '\n':
                state = None
            else:
                out[i] = ' '
            i += 1
        elif state == 'block':
            if c == '*' and nxt == '/':
                out[i] = out[i + 1] = ' '
                i += 2
                state = None
                continue
            if c != '\n':
                out[i] = ' '
            i += 1
        elif state in ('str', 'chr'):
            if c == '\\':
                i += 2
                continue
            if (state == 'str' and c == '"') or (state == 'chr' and c == "'"):
                state = None
            i += 1
    return ''.join(out)


def balanced_paren(text, open_idx):
    """text[open_idx] == '('，返回与之配对的 ')' 的下标；失败返回 -1。"""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                return i
    return -1


def line_of(text, idx):
    return text.count('\n', 0, idx) + 1


def col_of(text, idx):
    return idx - (text.rfind('\n', 0, idx) + 1) + 1


def scan(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        raw = f.read()
    text = strip_comments(raw)
    uints = set(RE_DECL.findall(text))
    findings = []
    for m in RE_CAST.finditer(text):
        open_idx = m.end() - 1          # 指向 '('
        close_idx = balanced_paren(text, open_idx)
        if close_idx < 0:
            continue
        expr = text[open_idx + 1:close_idx]
        if not expr.strip():
            continue
        if RE_SIGNED_WRAP.match(expr):
            continue                     # 已合规：外层已有 (int32_t) 中转
        hit = []
        for ident in uints:
            if re.search(r'(?<![\w.])' + re.escape(ident) + r'(?!\w)', expr):
                hit.append('无符号标识符 `%s`' % ident)
        if RE_UINT_LIT.search(expr):
            hit.append('无符号字面量 `%s`' % RE_UINT_LIT.search(expr).group(0))
        if not hit:
            continue
        findings.append({
            'line': line_of(text, m.start()),
            'col': col_of(text, m.start()),
            'expr': expr.strip(),
            'why': ' + '.join(hit),
            'src': raw.split('\n')[line_of(text, m.start()) - 1].strip(),
        })
    return findings


def walk_packages(root):
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if not os.path.isdir(d):
            continue
        k = os.path.join(d, 'op_kernel')
        if os.path.isdir(k):
            for fn in sorted(os.listdir(k)):
                if fn.endswith('.cpp'):
                    yield os.path.join(k, fn)


def main(argv):
    if '--all' in argv:
        targets = list(walk_packages(os.path.join('ops', 'radius')))
    elif len(argv) >= 2:
        p = argv[1]
        if os.path.isdir(p):
            targets = [os.path.join(p, 'op_kernel', f)
                       for f in sorted(os.listdir(os.path.join(p, 'op_kernel')))
                       if f.endswith('.cpp')]
        else:
            targets = [p]
    else:
        print(__doc__)
        return 2

    total = 0
    for t in targets:
        fs = scan(t)
        total += len(fs)
        if not fs:
            continue
        print('== %s : %d 处可疑 ==' % (t, len(fs)))
        for f in fs:
            print('  L%d:%d [heuristic] %s' % (f['line'], f['col'], f['why']))
            print('      %s' % f['src'][:150])
            print('      修法: 在 (float) 之后加一层 (int32_t) 中转，或把中间量声明成 int32_t')
    print('RESULT: %s (%d 处可疑 / %d 个文件)' %
          ('FAIL' if total else 'OK', total, len(targets)))
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
