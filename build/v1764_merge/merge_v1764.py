# -*- coding: utf-8 -*-
"""v1764-all-in-one = v1761-c5-1packet + (v1760->v1762 的 c3 专属 NB/WSLOT/oIX hunk)
                                        + (v1760->v1763 的 µs 四格整行向量落盘 hunk)

做法：从 `git diff --no-index -U3` 取 hunks，按「旧块在目标文件里必须唯一出现」的规则
逐块做字面替换（不做模糊匹配、不猜偏移）。两条自检：
  ① 把 h2 打到 v1760 上必须逐字节等于 v1762；把 h3 打到 v1760 上必须逐字节等于 v1763。
  ② 两种施加顺序（h2→h3 与 h3→h2）结果必须逐字节相同。
  ③ v1761 只在 L1714 之后动（cells 臂），故合并结果 [0,1713) 必须等于 base+h2+h3，
     [1713,EOF) 必须逐字节等于 v1761。
输出恒 LF（newline='\\n'），写前统计 \\r 与控制字符。
"""
import io
import os
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = os.path.join(OPS, 'v1760-base-10x8', 'op_kernel', 'radius.cpp')
V1761 = os.path.join(OPS, 'v1761-c5-1packet', 'op_kernel', 'radius.cpp')
V1762 = os.path.join(OPS, 'v1762-c3-nb4k-wslot', 'op_kernel', 'radius.cpp')
V1763 = os.path.join(OPS, 'v1763-us4-vecrow', 'op_kernel', 'radius.cpp')
OUT = os.path.join(OPS, 'v1764-all-in-one', 'op_kernel', 'radius.cpp')


def read_lines(path):
    with io.open(path, 'rb') as f:
        raw = f.read()
    assert b'\r' not in raw, '%s 含 CR' % path
    text = raw.decode('utf-8')
    lines = text.split('\n')
    assert lines[-1] == '', '%s 不以换行结尾' % path
    return lines[:-1]


def diff_hunks(a_path, b_path):
    out = subprocess.run(
        ['git', '-c', 'core.autocrlf=false', 'diff', '--no-index', '-U3', '--', a_path, b_path],
        cwd=ROOT, capture_output=True)
    if out.returncode not in (0, 1):
        raise SystemExit('git diff 失败: %r' % (out.stderr[:400],))
    text = out.stdout.decode('utf-8')
    hunks, cur = [], None
    for ln in text.split('\n'):
        if ln.startswith('@@'):
            if cur is not None:
                hunks.append(cur)
            cur = {'head': ln, 'old': [], 'new': []}
            continue
        if cur is None:
            continue
        if ln.startswith(('diff --git', 'index ', '--- ', '+++ ')):
            continue
        if ln.startswith('\\'):          # "\ No newline at end of file"
            continue
        if ln.startswith('-'):
            cur['old'].append(ln[1:])
        elif ln.startswith('+'):
            cur['new'].append(ln[1:])
        elif ln.startswith(' '):
            cur['old'].append(ln[1:])
            cur['new'].append(ln[1:])
        elif ln == '':
            continue
        else:
            raise SystemExit('无法解析的 patch 行: %r' % ln)
    if cur is not None:
        hunks.append(cur)
    return hunks


def apply_hunks(lines, hunks, tag):
    lines = list(lines)
    for h in hunks:
        old, new = h['old'], h['new']
        if not old:
            raise SystemExit('%s: 空 old 块 %s' % (tag, h['head']))
        hit = [i for i in range(len(lines) - len(old) + 1) if lines[i:i + len(old)] == old]
        if len(hit) != 1:
            raise SystemExit('%s: %s 在目标里命中 %d 次（必须恰好 1 次）' % (tag, h['head'], len(hit)))
        i = hit[0]
        lines[i:i + len(old)] = new
    return lines


def check(cond, msg):
    if not cond:
        raise SystemExit('FAIL: ' + msg)
    print('  OK  ' + msg)


def main():
    base, v1761, v1762, v1763 = (read_lines(p) for p in (BASE, V1761, V1762, V1763))
    # v1761 只在 L1714 之后动
    pre = 1713
    check(v1761[:pre] == base[:pre], 'v1761 前 %d 行与 v1760 逐字节相同' % pre)
    check(v1761[pre:] != base[pre:], 'v1761 自 L%d 起确有改动' % (pre + 1))

    h2 = diff_hunks(BASE, V1762)
    h3 = diff_hunks(BASE, V1763)
    print('hunks: v1762=%d  v1763=%d' % (len(h2), len(h3)))

    check(apply_hunks(base, h2, 'h2/base') == v1762, 'h2 打到 v1760 上 == v1762（逐字节）')
    check(apply_hunks(base, h3, 'h3/base') == v1763, 'h3 打到 v1760 上 == v1763（逐字节）')

    m23 = apply_hunks(apply_hunks(v1761, h2, 'h2/v1761'), h3, 'h3/(v1761+h2)')
    m32 = apply_hunks(apply_hunks(v1761, h3, 'h3/v1761'), h2, 'h2/(v1761+h3)')
    check(m23 == m32, '两种施加顺序结果逐字节相同（h2、h3 全正交）')
    merged = m23

    expect_pre = apply_hunks(apply_hunks(base, h2, 'h2/base'), h3, 'h3/(base+h2)')
    check(merged[:pre] == expect_pre[:pre], '合并结果前 %d 行 == v1760+h2+h3' % pre)
    tail = len(merged) - (len(v1761) - pre)      # 插入行使尾部起点右移，按长度反推
    check(tail >= pre, '尾部起点不早于 %d' % pre)
    check(merged[tail:] == v1761[pre:],
          '合并结果尾部（第 %d 行起，共 %d 行）== v1761 自 L%d 起（cells 臂改动原样保留）'
          % (tail + 1, len(merged) - tail, pre + 1))

    text = '\n'.join(merged) + '\n'
    check('\r' not in text, '输出无 CR（LF-only）')
    check(all(ord(c) >= 0x20 or c == '\n' for c in text), '输出无控制字符（除 \\n）')
    check(len(text.encode('utf-8')) < 390 * 1024, '源码 < 390 KB')
    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('写入 %s' % OUT)
    print('  %d 行 / %d B' % (len(merged), len(text.encode('utf-8'))))


if __name__ == '__main__':
    main()
