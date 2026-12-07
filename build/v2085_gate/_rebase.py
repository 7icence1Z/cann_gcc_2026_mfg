# -*- coding: utf-8 -*-
# 一次性重基：`ops/radius/v2085-c6-pfx256/` = **v2072-t11-combo** + 只替换 `RadiusUbDirect` 函数体。
#
# 为什么重基（用户/lead 2026-11-30 更新）：T15 (`v2083-us4-slim`) 判题 c2 = `cpu_timeout`，
#   根因在 T15 自己的改动 3（`tvBx == 1u` → `tvBx >= 1u`，把人往 `RadiusSmallDirect` 里引）。
#   **v2083 不是干净底座** ⇒ 本包必须挂在 `v2072-t11-combo` 上，绝不继承 v2083 的任何改动。
#
# 为什么"整函数替换"是安全的（已核）：`RadiusUbDirect` 在 v2072 与 v2083 里**逐字节相同**
#   （md5 `e98c2c71968fee7cc4fc8994a67da9a2`，20 430 B）⇒ v2085 里那版编好的 `RadiusUbDirect`
#   可以直接搬进 v2072，等价于"v2072 + 只改 RadiusUbDirect"。
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SIG = 'inline bool RadiusUbDirect'


def split_fn(text):
    L = text.split('\n')
    s = None
    for i, l in enumerate(L):
        if SIG in l:
            s = i - 1                     # template<...> 在上一行
            break
    if s is None:
        raise SystemExit('找不到 RadiusUbDirect')
    e = None
    for i in range(s + 3, len(L)):
        if L[i] == '}':
            e = i
            break
    if e is None:
        raise SystemExit('找不到 RadiusUbDirect 的收尾 }')
    return L, s, e


def fn_text(path):
    L, s, e = split_fn(pathlib.Path(path).read_text(encoding='utf-8'))
    return '\n'.join(L[s:e + 1])


def main():
    base = ROOT / 'ops' / 'radius' / 'v2072-t11-combo' / 'op_kernel' / 'radius.cpp'
    mine = ROOT / 'ops' / 'radius' / 'v2085-c6-pfx256' / 'op_kernel' / 'radius.cpp'
    newfn = fn_text(mine)
    if 'B1 = 256' not in newfn or 'qb + 16 <= gn' not in newfn:
        raise SystemExit('v2085 里的 RadiusUbDirect 不含本次唯一改动，拒绝重基（先确认改到哪了）')
    L, s, e = split_fn(base.read_text(encoding='utf-8'))
    out = L[:s] + newfn.split('\n') + L[e + 1:]
    dst = ROOT / 'ops' / 'radius' / 'v2085-c6-pfx256' / 'op_kernel' / 'radius.cpp'
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out))
    print('写回 %s' % dst)
    print('  旧 v2085 行数 %d，新 v2085 行数 %d' % (len(L) + (len(newfn.split('\n')) - (e + 1 - s)), len(out)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
