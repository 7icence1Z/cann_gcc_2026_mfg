#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按标题切片打印五份 revive 报告的关键结论段（不整份读）。

用法：
    python -B build/revive-synth/slice.py <report.md> <标题前缀> [<标题前缀> ...]
标题前缀按 `## `/`### ` 之后的文字做 startswith 匹配；命中后打印到下一个同级或更高级标题为止。
"""
import io
import sys


def load(path):
    raw = io.open(path, 'rb').read()
    text = raw.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
    return text.split('\n')


def level(line):
    n = 0
    for ch in line:
        if ch == '#':
            n += 1
        else:
            break
    return n if 0 < n <= 6 and line[n:n + 1] == ' ' else 0


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    path = sys.argv[1]
    wants = sys.argv[2:]
    lines = load(path)
    heads = [(i, level(l), l.strip()) for i, l in enumerate(lines) if level(l)]
    for idx, (i, lv, title) in enumerate(heads):
        body = title[lv + 1:].strip()
        if not any(body.startswith(w) for w in wants):
            continue
        end = len(lines)
        for j, lv2, _ in heads[idx + 1:]:
            if lv2 <= lv:
                end = j
                break
        print('=' * 78)
        print(path)
        print('-' * 78)
        print('\n'.join(lines[i:end]).rstrip())
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main())
