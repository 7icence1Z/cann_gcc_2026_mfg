# -*- coding: utf-8 -*-
"""v2220-harvest-pack 生成器（只新建 build/v2220_harvest/ 与 ops/radius/v2220-harvest-pack/）。

合入三项互相正交的真提速（审计 build/v2220_dropped_wins/REPORT.md）：
  E1 c3 `as` 还原闸            —— v2188 的 `as = ceil256(al)` 只在 `DD==2 && FP16` 上恢复
  E2 `v2195-c4-batchtail`      —— `!spOK` 臂逐查询串行尾批化（7 hunk 逐字移植）
  E3 `v2141` c6 批阶梯 + 零重扫 —— `RadiusUbDirect` 慢路 5 hunk 逐字移植

全部改动都是「整块文本替换」，每个 old 块都断言在目标文件里**恰好出现一次**，
且替换前先断言它逐字等于源包的对应区间（防并发串味 / 防锚点漂移）。
写文件一律 newline='\\n'。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v2220-harvest-pack'
SRC = 'v2217-c4c5-ignlane'
DSTDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']


def read_lines(pkg, rel):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, rel)
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def md5(txt):
    return hashlib.md5(txt.encode('utf-8')).hexdigest()


def block(lines, a, b):
    """1-based 闭区间 [a, b]。"""
    return lines[a - 1:b]


def once_replace(text, old_block, new_block, tag):
    old = '\n'.join(old_block)
    new = '\n'.join(new_block)
    n = text.count(old)
    assert n == 1, '%s: old 块命中 %d 次（必须 1 次）' % (tag, n)
    print('  [%s] old %d 行 → new %d 行（%+d 行 / %+d B）' %
          (tag, len(old_block), len(new_block),
           len(new_block) - len(old_block), len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    return text.replace(old, new)


def main():
    src = {rel: read_lines(SRC, rel) for rel in FILES}
    # ---------------- 锚点/源区间断言 ----------------
    k = src['op_kernel/radius.cpp']
    v2192 = read_lines('v2192-ms-tail3del', 'op_kernel/radius.cpp')
    v2195 = read_lines('v2195-c4-batchtail', 'op_kernel/radius.cpp')
    v2188 = read_lines('v2188-c3-bulkarm', 'op_kernel/radius.cpp')
    v2136 = read_lines('v2136-c2-thin-unlock', 'op_kernel/radius.cpp')
    v2141 = read_lines('v2141-c6-vec', 'op_kernel/radius.cpp')

    assert block(k, 5038, 5141) == block(v2192, 4902, 5005), 'E2 锚点区不等于 v2192'
    assert block(k, 3180, 3227) == block(v2136, 3180, 3227), 'E3 锚点区不等于 v2136'
    assert block(v2141, 3364, 3460) == block(k, 3228, 3324), 'E3 后置上下文不等'
    print('锚点自检: E2/E3 目标区间与源包逐字相同 ✓')

    # E1 的原始行（v2217 L4919）与 v2188 的对应写法
    assert 'const int32_t as = (al > 0u) ? (int32_t)al : 256;' in k[4918], 'E1 锚点行不符: %r' % k[4918]
    assert 'const int32_t as = (int32_t)((al + 255u) & ~255u);' in v2188[4814], 'E1 v2188 写法不符: %r' % v2188[4814]

    text = '\n'.join(k)

    # ---------------- E1：c3 `as` 还原闸 ----------------
    old1 = [k[4918]]
    new1 = [
        '                // ===== [v2220 · C3AS] c3（`DD == 2 && FP16`）的 `as` 还原闸 =====',
        '                //   审计 #1（`build/v2220_dropped_wins/REPORT.md` §B2）：`v2188` 用 `as = ceil256(al)`',
        '                //   （c3 的 `al64 = 576` ⇒ `as = 768`），`v2192` 随 `v2177` 改成 `as = al`（576）',
        '                //   ⇒ `[PLAT]` c3 60.386 → 65.500 µs。本包只在该格（c3 的编译期签名）恢复旧写法，',
        '                //   其余格一律保持 `as = al`（逐字节不动）。',
        '                //   安全性：`al64 % 64 == 0` ⇒ `ceil256(al64) % 64 == 0` ⇒ 槽基址 `tq*as*4` 仍 256 B 对齐；',
        '                //   `TbB = pcap/as` 保证 `nb*as <= pcap`（`u.dd`/`u.msk` 的 4096 lane 界不变）。',
        '                const int32_t as = ((DD == 2) && FP16 && (al > 0u))',
        '                                   ? (int32_t)((al + 255u) & ~255u)          // [v2188] c3 档：ceil256(al)',
        '                                   : ((al > 0u) ? (int32_t)al : 256);        // [v2177] 其余格：as = al',
    ]
    text = once_replace(text, old1, new1, 'E1 c3-as')

    # ---------------- E2：batchtail（7 hunk 合并成 1 个整块替换）----------------
    old2 = block(k, 5037, 5141)          # `} else {` + 104 行 !spOK 臂
    new2 = block(v2195, 4901, 5048)      # `} else {` + 40 行批化头 + 107 行臂
    text = once_replace(text, old2, new2, 'E2 batchtail')

    # ---------------- E3：c6 批阶梯 + 零重扫 ----------------
    old3 = block(k, 3180, 3227)
    new3 = block(v2141, 3180, 3363)
    text = once_replace(text, old3, new3, 'E3 c6-ladder')

    # ---------------- 写盘 ----------------
    os.makedirs(os.path.join(DSTDIR, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DSTDIR, 'op_kernel'), exist_ok=True)
    out = {}
    for rel in FILES:
        if rel == 'op_kernel/radius.cpp':
            data = text
        else:
            data = '\n'.join(src[rel])
        with io.open(os.path.join(DSTDIR, rel), 'w', encoding='utf-8', newline='\n') as f:
            f.write(data)
        b = data.encode('utf-8')
        out[rel] = (len(b), hashlib.md5(b).hexdigest(), data.count('\r'))
        print('  %-30s %7d B  md5 %s  CR=%d' % (rel, len(b), out[rel][1], out[rel][2]))
    tot = sum(v[0] for v in out.values())
    print('  4 文件合计 %d B（红线 < 390000，余 %d）' % (tot, 390000 - tot))
    assert tot < 390000
    print('RESULT: WROTE %s' % DSTDIR)


if __name__ == '__main__':
    main()
