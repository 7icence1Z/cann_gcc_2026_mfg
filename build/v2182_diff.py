"""v2182 · 只读 diff 小工具（difflib，UTF-8，无 git 依赖）。

用法：
    python -B build/v2182_diff.py <old> <new> [上下文行数]
"""
import sys
import difflib

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
old, new = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 3
a = open(old, encoding='utf-8', newline='').read().split('\n')
b = open(new, encoding='utf-8', newline='').read().split('\n')
d = list(difflib.unified_diff(a, b, old, new, n=n, lineterm=''))
print('\n'.join(d))
print('--- 统计：old %d 行 / new %d 行 / diff %d 行 ---' % (len(a), len(b), len(d)))
