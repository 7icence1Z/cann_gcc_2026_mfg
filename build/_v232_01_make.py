# -*- coding: utf-8 -*-
"""[v232] 造包：ops/radius/v232-nextstart/ = v218 的 7 个文件逐字节 + 只改 op_kernel/radius.cpp。

唯一变量：环绕起点 px[b] -> px[b+1]（下一批的批界；t==bx 时用 px[bx] == n）。
文本一律 LF-only（写盘显式 newline='\\n'），写完逐个断言 b'\\r\\n' not in data
（底座自带的 op_host/CMakeLists.txt 24 处 CRLF 原样保留，只在报告里标出）。
产出：build/_v232_01_make.log（+ 一份 unified diff 供 NOTES §1 引用）。
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v232-nextstart')
LOG = os.path.join(ROOT, 'build', '_v232_01_make.log')
DIFF = os.path.join(ROOT, 'build', '_v232_01_kernel.diff')

FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
    'op_kernel/radius.cpp',
]

OLD = """            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {"""

NEW = """            if (b < a.bx) {
                // [v232] 唯一变量：环绕起点从 px[b] 挪到 **px[b+1]**（下一批的批界）。
                //   t == bx 时取 px[bx]（题面 L267/L268 明文 ptr_x[Bx] = N）⇒ 最后一批
                //   的环绕退化成 0,1,…,n-1 纯升序（环绕下 n ≡ 0）。环绕循环本身不用动：
                //   xb == n 时 pass 0 扫 [n, n) 为空、pass 1 扫 [0, n) 升序。
                //   ★ 用例 1 构造性安全（读代码确认，非推测）：用例 1 实测 bx₁ = by₁ = 1
                //     （v215-bxby 读数 65），而 args_.seg = (td.bx > 1u)：bx == 1 时本
                //     分支整段**不执行**，xb 恒为 0 ⇒ 与 v218 逐位相同。即便 seg 为真，
                //     px = [0, n] ⇒ xb = px[1] = n ⇒ 扫描序仍是 0,1,…,n-1（第二重保险；
                //     ign=1 时真正兜住口径的是 seg 门控，见 NOTES §1.4）。
                const int64_t t = b + 1;
                xb = a.px[(t < a.bx) ? t : a.bx];
                if (xb > a.n) { xb = a.n; }   // 判题输入违约（px[b+1] > n）时的兜底
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {"""

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5b(data):
    return hashlib.md5(data).hexdigest().upper()


def main():
    if not os.path.isdir(SRC):
        raise SystemExit('missing base package %s' % SRC)
    src_kernel = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    raw = open(src_kernel, 'rb').read()
    text = raw.decode('utf-8')
    say('=' * 92)
    say('[v232] 造包 —— 底座 %s' % os.path.relpath(SRC, ROOT))
    say('=' * 92)
    say('底座 kernel : %d B  md5=%s' % (len(raw), md5b(raw)))
    assert md5b(raw) == 'B2B1D4F8AA337BFDFD45E0F6627F824A', '底座 kernel md5 变了！'
    assert text.count(OLD) == 1, 'patch anchor 不唯一/不存在: %d 次' % text.count(OLD)
    new_text = text.replace(OLD, NEW)

    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    for rel in FILES:
        if rel == 'op_kernel/radius.cpp':
            continue
        data = open(os.path.join(SRC, rel), 'rb').read()
        with open(os.path.join(DST, rel), 'wb') as fh:
            fh.write(data)
        assert md5b(open(os.path.join(DST, rel), 'rb').read()) == md5b(data)
    with io.open(os.path.join(DST, 'op_kernel/radius.cpp'), 'w',
                 encoding='utf-8', newline='\n') as fh:
        fh.write(new_text)

    # ---- 逐文件核对
    say('')
    say('%-28s %9s %9s  %-34s %s' % ('file', 'src B', 'dst B', 'md5', 'same'))
    for rel in FILES:
        s = open(os.path.join(SRC, rel), 'rb').read()
        d = open(os.path.join(DST, rel), 'rb').read()
        say('%-28s %9d %9d  %s  %s%s'
            % (rel, len(s), len(d), md5b(d), s == d,
               '' if rel != 'op_kernel/radius.cpp' else '  <== 唯一改动'))
    say('')

    # ---- LF 断言
    say('LF 断言（op_kernel/radius.cpp 必须 0 处 CRLF；其它文件按底座原样）:')
    bad = 0
    for rel in FILES:
        d = open(os.path.join(DST, rel), 'rb').read()
        n_crlf = d.count(b'\r\n')
        n_cr = d.count(b'\r')
        tag = 'CRLF=%d CR=%d' % (n_crlf, n_cr)
        if rel == 'op_kernel/radius.cpp':
            ok = (n_crlf == 0 and n_cr == 0)
            bad += 0 if ok else 1
            say('  %-28s %-18s %s' % (rel, tag,
                                      'OK (LF-only)' if ok else 'FAIL'))
        else:
            say('  %-28s %-18s %s' % (rel, tag,
                                      'OK (与底座逐字节相同)' if n_cr == 0
                                      else '底座原样保留（见 NOTES §5 说明）'))
    assert bad == 0

    # ---- NOTES.md 也要 LF-only（稍后写）
    say('')

    # ---- 尺寸 / md5 / 行数
    d = open(os.path.join(DST, 'op_kernel/radius.cpp'), 'rb').read()
    nlines = d.count(b'\n')
    say('新 kernel : %d B  %d 行  md5=%s' % (len(d), nlines, md5b(d)))
    say('')

    # ---- 最小 diff
    a = text.splitlines(True)
    b = new_text.splitlines(True)
    ud = list(difflib.unified_diff(a, b, 'v218/op_kernel/radius.cpp',
                                   'v232/op_kernel/radius.cpp', n=3))
    plus = sum(1 for ln in ud if ln.startswith('+') and not ln.startswith('+++'))
    minus = sum(1 for ln in ud if ln.startswith('-') and not ln.startswith('---'))
    say('最小 diff：+%d 行 / -%d 行（改动行数 = %d/%d）'
        % (plus, minus, plus + minus, nlines))
    say('')
    for ln in ud:
        say(ln.rstrip('\n'))
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(''.join(ud))
    if b'\r' in open(DIFF, 'rb').read():
        raise SystemExit('diff 文件含 CR')

    say('')
    say('说明：除 op_kernel/radius.cpp 的 %d 行外，其余 7 个文件与 v218 逐字节相同；'
        % (plus + minus))
    say('      8 个文件合计 %d B（不含 NOTES.md）。' % sum(
        os.path.getsize(os.path.join(DST, r)) for r in FILES))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v232_01_make.log  +  build/_v232_01_kernel.diff')
    return 0


if __name__ == '__main__':
    sys.exit(main())
