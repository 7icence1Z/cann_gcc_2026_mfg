#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""b38 helper: print line ranges of a UTF-8 file with 1-based numbers.
Usage: python -B build/b38/show.py <file> <start> <end> [<start2> <end2> ...]
"""
import sys


def main(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if len(argv) < 4:
        print(__doc__)
        return 2
    path = argv[1]
    with open(path, 'rb') as f:
        text = f.read().decode('utf-8')
    lines = text.split('\n')
    nums = [int(x) for x in argv[2:]]
    for k in range(0, len(nums) - 1, 2):
        s, e = nums[k], nums[k + 1]
        print('==== %s L%d-L%d ====' % (path, s, e))
        for i in range(max(1, s), min(len(lines), e) + 1):
            print('%5d| %s' % (i, lines[i - 1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
