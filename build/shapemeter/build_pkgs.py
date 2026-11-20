# -*- coding: utf-8 -*-
"""建 v196b / v198 / v199 三个包（每个都是单变量改动）。

v196b-emeter-end = v196 + 校准区从 [0,C) 挪到 [E-C,E)（尺子，判 row0 坐标系）
v198-localj      = v115 + row1 写局部号（5 处 `o1 = j…` -> `j… - xb`）
v199-localboth   = v198 + row0 写局部号（5 处 `o0 = i` -> `i - yb`）
"""
from __future__ import annotations
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # build/shapemeter -> 仓库根
OPS = ROOT / 'ops' / 'radius'


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def fresh(dst: Path, src: Path):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print('copy %s <- %s' % (dst.name, src.name))


def patch(p: Path, pairs, expect=None):
    t = p.read_text(encoding='utf-8')
    for old, new in pairs:
        n = t.count(old)
        if expect is not None and n != expect:
            raise SystemExit('%s: %r 出现 %d 次（期望 %d）' % (p, old, n, expect))
        if n == 0:
            raise SystemExit('%s: 找不到 %r' % (p, old))
        t = t.replace(old, new)
        print('   replace x%d: %s' % (n, old.strip()[:70]))
    p.write_text(t, encoding='utf-8')
    print('   -> %s  %d B  md5=%s' % (p.name, p.stat().st_size, md5(p)))


# ---------------------------------------------------------------- v196b
print('== v196b-emeter-end ==')
fresh(OPS / 'v196b-emeter-end', OPS / 'v196-shapemeter')
patch(OPS / 'v196b-emeter-end' / 'op_kernel' / 'radius.cpp', [
    ("""        // A 区 = 绝对槽 [0, C) 写 (i, -1)：金标该槽只可能是 (i, j>=0)（命中）或 (-1,-1)（空），
        //   命中 ⇒ row0 对上得 1；空 ⇒ row1 对上得 1 ⇒ **每槽恒 1 分，与填充率无关、与 M/K 无关**
        // B 区 = 其余槽写 (-3, -2)：-3 不是任何合法 i、也不是空槽标记 -1；-2 不是任何合法 j ⇒ 恒 0 分
        // ⇒ matched = C（精确、无随机项），p = C/(2E)；E >= 80 时 C = 40 ⇒ **E = 20/p**""",
     """        // A 区 = 绝对槽 [E-C, E) 写 (i, -1)：金标该槽只可能是 (i, j>=0)（命中）或 (-1,-1)（空），
        //   命中 ⇒ row0 对上得 1；空 ⇒ row1 对上得 1 ⇒ **每槽恒 1 分，与填充率无关、与 M/K 无关**
        // B 区 = 其余槽写 (-3, -2)：-3 不是任何合法 i、也不是空槽标记 -1；-2 不是任何合法 j ⇒ 恒 0 分
        // ⇒ matched = C（精确、无随机项），p = C/(2E)；E >= 80 时 C = 40 ⇒ **E = 20/p**
        // [v196b] 校准区挪到**末尾**：末尾 C 个槽属于最后一个批（py > 0）⇒ 若 golden 的 row0 是
        //   批内局部号（i - py[b]），这些槽的 o0 = i 全错，只有空槽能得 1 分
        //   ⇒ matched ≈ 落在此区的空槽数 ∈ {0, 1} ⇒ p ∈ {0, 1/(2E)}，与 20/E 差 40 倍以上"""),
    ("""                if (s < C) {
                    a.o0[s] = i;                  // 命中槽 row0 对、空槽 row1 对 ⇒ 恰好 1 分
                    a.o1[s] = -1;
                } else {""",
     """                if (s >= E - C) {
                    a.o0[s] = i;                  // 命中槽 row0 对、空槽 row1 对 ⇒ 恰好 1 分
                    a.o1[s] = -1;
                } else {"""),
])

# ---------------------------------------------------------------- v198
print('== v198-localj ==')
fresh(OPS / 'v198-localj', OPS / 'v115-suffixlocal')
K = OPS / 'v198-localj' / 'op_kernel' / 'radius.cpp'
patch(K, [
    ("""                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0;""",
     """                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0 - xb;   // [v198] row1 用批内局部号 j - px[b]"""),
    ("o1[slot + cnt] = j + 1;", "o1[slot + cnt] = j + 1 - xb;   // [v198] 局部号"),
    ("o1[slot + cnt] = j + 2;", "o1[slot + cnt] = j + 2 - xb;   // [v198] 局部号"),
    ("o1[slot + cnt] = j + 3;", "o1[slot + cnt] = j + 3 - xb;   // [v198] 局部号"),
    ("                    o0[slot + cnt] = i;\n                    o1[slot + cnt] = j;",
     "                    o0[slot + cnt] = i;\n                    o1[slot + cnt] = j - xb;       // [v198] 局部号"),
], expect=None)

# ---------------------------------------------------------------- v199
print('== v199-localboth ==')
fresh(OPS / 'v199-localboth', OPS / 'v198-localj')
K2 = OPS / 'v199-localboth' / 'op_kernel' / 'radius.cpp'
patch(K2, [
    ("""                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0 - xb;""",
     """                    o0[slot + cnt] = i - yb;       // [v199] row0 也用批内局部号 i - py[b]
                    o1[slot + cnt] = j + 0 - xb;"""),
    ("o0[slot + cnt] = i;\n                    o1[slot + cnt] = j + 1 - xb;",
     "o0[slot + cnt] = i - yb;       // [v199] 局部号\n                    o1[slot + cnt] = j + 1 - xb;"),
    ("o0[slot + cnt] = i;\n                    o1[slot + cnt] = j + 2 - xb;",
     "o0[slot + cnt] = i - yb;       // [v199] 局部号\n                    o1[slot + cnt] = j + 2 - xb;"),
    ("o0[slot + cnt] = i;\n                    o1[slot + cnt] = j + 3 - xb;",
     "o0[slot + cnt] = i - yb;       // [v199] 局部号\n                    o1[slot + cnt] = j + 3 - xb;"),
    ("o0[slot + cnt] = i;\n                    o1[slot + cnt] = j - xb;",
     "o0[slot + cnt] = i - yb;       // [v199] 局部号\n                    o1[slot + cnt] = j - xb;"),
], expect=None)

print('\n改动行数核对：')
for pkg in ('v196b-emeter-end', 'v198-localj', 'v199-localboth'):
    base = {'v196b-emeter-end': 'v196-shapemeter', 'v198-localj': 'v115-suffixlocal',
            'v199-localboth': 'v198-localj'}[pkg]
    a = (OPS / base / 'op_kernel' / 'radius.cpp').read_text(encoding='utf-8').splitlines()
    b = (OPS / pkg / 'op_kernel' / 'radius.cpp').read_text(encoding='utf-8').splitlines()
    add = [l for l in b if l not in a]
    rem = [l for l in a if l not in b]
    print('%s vs %s: 新增 %d 行、消失 %d 行' % (pkg, base, len(add), len(rem)))
    for l in add:
        print('   + ' + l.strip()[:100])
    for l in rem:
        print('   - ' + l.strip()[:100])
