# -*- coding: utf-8 -*-
"""建 `ops/radius/v1700-bd10`（唯一作用：复制 v940-c2vec 的内核三文件 + 写一份改一行的 host）。

纪律：
  * `v940-c2vec` 与 `v1700-bd40` 一个字节都不碰（本脚本只**读**它们）。
  * 所有写盘走 `newline='\n'` ⇒ CRLF 必须是 0（AGENTS §7 1b）。
  * host 的新行**逐字**与任务书给定的一致；L155 之所以是 155，是因为在原 L149 之前插 6 行注释。
用法: python -X utf8 -B build/_mk_bd10.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
PARENT = os.path.join(OPS, 'v940-c2vec')
PKG = os.path.join(OPS, 'v1700-bd10')

CAP_OLD = '        int32_t cap = wide_axis ? block_dim : 20;'
CAP_NEW = '        int32_t cap = wide_axis ? block_dim : (m >= 40 ? 10 : 20);'

# 6 行注释（插在原 cap 行之前 ⇒ 新 cap 落在 L155，与任务书要求的行号一致）
COMMENT = [
    '        // ===== [v1700-bd10 · 本发唯一变量] 窄轴 cap：`m >= 40 ? 10 : 20`（内核一字未动，md5 与 v940 相同）=====',
    '        // 依据 = v1700-bd40 的判题读数（sid 6b08453f85ad43bbe088bde3，8/8 Pass）：窄格 20→40 后四格全翻倍',
    '        //   c1 8.850→22.660、c2 7.240→14.507、c7 8.983→17.640、c8 7.297→17.004；c2 机身逐位不变（m=20）。',
    '        //   ⇒ 块税 7.267/20 = 0.363 µs/块（910B2 旧拟合 0.0812 的 4.5×），且 40 块 = 两波 ⇒ 910B4 实为 ~20 AIV 核。',
    '        // 本发反向：c1/c7（m=75）20→10；c2/c8（m=20）被本谓词留在 20 = **同发内对照**；c3~c6 走 wide_axis 不变。',
    '        // 双向读数（build/_bd10_math.py 可复算）：线性外推 c1 7.60（+8.17 分）vs 20 块以下曲线变平 c1 11.23（−8.54 分）。',
]


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    assert not os.path.exists(PKG), '已存在，绝不覆盖既有包: %s' % PKG
    os.makedirs(os.path.join(PKG, 'op_kernel'))
    os.makedirs(os.path.join(PKG, 'op_host'))

    # ① 内核三文件：逐字节复制（父包 = v940-c2vec；与 v1700-bd40 的那三个文件逐字节相同）
    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        src = os.path.join(PARENT, rel)
        dst = os.path.join(PKG, rel)
        raw = io.open(src, 'rb').read()
        assert b'\r\n' not in raw, '父包文件含 CRLF: %s' % rel
        io.open(dst, 'wb').write(raw)
        print('  复制 %-28s %7d B  md5 %s' % (rel, len(raw), md5(raw)))

    # ② host：读父包文本（保留行尾原样），只替换那一行 + 插 6 行注释
    hp = os.path.join(PARENT, 'op_host/radius.cpp')
    raw = io.open(hp, 'rb').read()
    assert b'\r\n' not in raw, '父包 host 含 CRLF'
    lines = raw.decode('utf-8').split('\n')
    idx = [i for i, l in enumerate(lines) if l == CAP_OLD]
    assert len(idx) == 1, '父包 cap 行不是唯一的: %r' % idx
    at = idx[0]                      # 0-based；父包 L149 ⇒ at == 148
    print('  父包 cap 行在 L%d（0-based %d），新行将落在 L%d' % (at + 1, at, at + 1 + len(COMMENT)))
    out = lines[:at] + COMMENT + [CAP_NEW] + lines[at + 1:]
    txt = '\n'.join(out)
    assert '\r' not in txt
    io.open(os.path.join(PKG, 'op_host/radius.cpp'), 'w', encoding='utf-8', newline='\n').write(txt)

    # ③ 自检
    print('\n== 自检 ==')
    tot = 0
    for dirpath, _dn, fn in os.walk(PKG):
        for f in sorted(fn):
            p = os.path.join(dirpath, f)
            b = io.open(p, 'rb').read()
            rel = os.path.relpath(p, PKG).replace('\\', '/')
            assert b'\r\n' not in b, 'CRLF: %s' % rel
            if f.endswith(('.cpp', '.h')):
                tot += len(b)
            print('  %-32s %7d B  md5 %s  CRLF=%d' % (rel, len(b), md5(b), b.count(b'\r\n')))
            t = b.decode('utf-8')
            for bad in ('PRINTF', 'getenv'):
                assert bad not in t, '%s 出现在 %s' % (bad, rel)
    print('  .cpp/.h 合计 %d B (< 390 KB: %s)' % (tot, tot < 390 * 1024))

    # host 里 workspace 仍严格 0
    host = io.open(os.path.join(PKG, 'op_host/radius.cpp'), encoding='utf-8').read()
    assert 'currentWorkspace[0] = 0;' in host
    print('  workspace: currentWorkspace[0] = 0 ✓')

    # ④ 与父包 / bd40 的差分行数（只报，不改）
    import difflib
    for other in ('v940-c2vec', 'v1700-bd40'):
        o = io.open(os.path.join(OPS, other, 'op_host/radius.cpp'), encoding='utf-8').read().split('\n')
        n = host.split('\n')
        diff = [l for l in difflib.unified_diff(o, n, lineterm='', n=0)][2:]
        print('  host vs %-11s 差分 %d 行（含 +++/--- 头）' % (other, len(diff)))
        for l in diff:
            print('     ' + l)
    return 0


sys.exit(main())
