# -*- coding: utf-8 -*-
"""v2325-us4-slim 生成器：从 v2323-v2202-best 的 kernel 生成「瘦身」版 kernel。

三件事，全部零语义变更：
  1. 去掉全行 `//` 注释与行尾 `//` 注释、去掉空行（纯文本，不参与编译）。
     - 跳过 `#` 预处理行、跳过含 `"` 的行（static_assert 消息）、跳过含 `/*` 的行（本包 0 处）。
  2. 删掉 `RadiusRunSegVecF32`（L2245-2266）：全文件**零调用点**（只在 L5960 注释里被提到）。
  3. 两处 `RadiusTile4Scan` 调用点加 `&& !SMALL_US` 闸：
     该臂在 µs 四格的准入式里**结构性恒 false**（D=3 ⇒ L1253 早退；c2 `seg&&bx>1` ⇒ 外层 `(!a.seg||bx==1)` 就进不去；
     c8 `by>1` ⇒ L1265 `a.by != 1` 早退）⇒ µs TU 不再实例化这 407 行，ms TU 一字不动。

用法: python -X utf8 -B build/v2325_slim.py            # 生成并自检
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2323-v2202-best')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2325-us4-slim')
K = 'op_kernel/radius.cpp'

HEADER = (
    '// ===== v2325-us4-slim =====\n'
    '// 血统: ops/radius/v2323-v2202-best (kernel md5 2dff59733beb, 338 609 B, 6 084 行)\n'
    '// 唯一变量: 体积瘦身（① 去注释/空行 ② 删零调用点的 RadiusRunSegVecF32 ③\n'
    '//          RadiusTile4Scan 不进 µs TU）。三件都不改任何一条执行路径，逐格行为与 v2323 相同。\n'
    '// 历史注释全部留在 ops/radius/v2325-us4-slim/NOTES.md，源码内不再保留。\n'
)


def md5(b):
    return hashlib.md5(b).hexdigest()


def strip_text(text):
    """去注释 + 去空行，返回 (新文本, 统计)。"""
    out = []
    full = 0
    trail = 0
    blank = 0
    for line in text.splitlines():
        st = line.lstrip()
        if st.startswith('#'):
            out.append(line)
            continue
        if '[CORE-' in line:   # `run_suite.py` 靠 `[CORE-BEGIN]/[CORE-END]` 切核心段，必须原样保留
            out.append(line)
            continue
        if not st:
            blank += 1
            continue
        if '"' in line or '/*' in line or line.rstrip().endswith('\\'):
            out.append(line)
            continue
        i = line.find('//')
        if i < 0:
            out.append(line)
            continue
        code = line[:i].rstrip()
        if not code:
            full += 1
            continue
        trail += 1
        out.append(code)
    return '\n'.join(out), full, trail, blank


def main():
    ks = io.open(os.path.join(SRC, K), encoding='utf-8', newline='').read()
    orig = len(ks.encode('utf-8'))
    assert '\r' not in ks, '源包已是 CRLF，先查'
    print('源 %s : %d B / %d 行  md5 %s' % (K, orig, ks.count('\n'), md5(ks.encode('utf-8'))))

    # ---- 1. 删 RadiusRunSegVecF32（零调用点）----
    # 整个 `#ifdef RADIUS_HAVE_VEC  template <int DD>  <函数>  #endif` 三件套一起删，
    # 否则会剩下一对 `#ifdef template<int DD>` + `#endif`（第一次就是这么炸的：SmallDirect 被 #ifdef 吞掉）。
    lines = ks.split('\n')
    idx = [i for i, l in enumerate(lines) if '__aicore__ inline bool RadiusRunSegVecF32(' in l]
    assert len(idx) == 1, 'RadiusRunSegVecF32 定义不唯一: %d' % len(idx)
    i_sig = idx[0]
    j = i_sig - 1
    assert lines[j].strip().startswith('template'), '签名上一行不是 template: ' + lines[j][:80]
    j -= 1
    assert lines[j].strip() == '#ifdef RADIUS_HAVE_VEC', '#ifdef 锚点不对: ' + lines[j][:80]
    k = i_sig
    while not lines[k].lstrip().startswith('#endif'):
        k += 1
    seg = '\n'.join(lines[j:k + 1])
    assert seg.count('{') == seg.count('}'), '函数体括号不配对，拒绝删'
    assert seg.count('RadiusRunSegVecF32') == 1, '删除段里还有别的函数'
    for l in lines[:j] + lines[k + 1:]:
        if 'RadiusRunSegVecF32' in l:
            assert l.lstrip().startswith('//'), '仍有活调用点，拒绝删: ' + l[:90]
    del lines[j:k + 1]
    ks = '\n'.join(lines)
    print('  - 删除 RadiusRunSegVecF32 三件套: %d B / %d 行（零调用点，已断言）'
          % (len(seg.encode('utf-8')), seg.count('\n') + 1))

    # ---- 2. Tile4Scan 两处调用加 !SMALL_US ----
    hits = 0
    for fp16 in ('false', 'true'):
        old = ('            if constexpr (!USE_CSR) {\n'
               '                if (RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '            }' % fp16)
        new = ('            if constexpr (!USE_CSR && !SMALL_US) {   // [v2325] µs TU 不实例化该臂\n'
               '                if (RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '            }' % fp16)
        assert ks.count(old) == 1, 'Tile4Scan<%s> 调用点锚点不唯一' % fp16
        ks = ks.replace(old, new)
        hits += 1
    print('  - Tile4Scan 调用点加闸: %d 处' % hits)

    # ---- 3. 去注释 / 空行 ----
    body, full, trail, blank = strip_text(ks)
    print('  - 去注释: 全行 %d / 行尾 %d / 空行 %d' % (full, trail, blank))
    body = HEADER + body.lstrip('\n') + '\n'

    # ---- 4. 落盘 ----
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        s = io.open(os.path.join(SRC, rel), 'rb').read()
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        io.open(d, 'wb').write(s)
        assert md5(io.open(d, 'rb').read()) == md5(s)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    with io.open(os.path.join(DST, K), 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)

    # ---- 5. 自检 ----
    kb = io.open(os.path.join(DST, K), 'rb').read()
    txt = kb.decode('utf-8')
    tot = 0
    for rel in ('op_host/radius.cpp', K, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        tot += os.path.getsize(os.path.join(DST, rel))
    print('')
    print('新 kernel : %d B / %d 行  md5 %s' % (len(kb), txt.count('\n'), md5(kb)))
    print('压缩      : %d B -> %d B  (-%.1f%%)' % (orig, len(kb), (orig - len(kb)) * 100.0 / orig))
    print('4 文件合计: %d B   (310 KB 门 %d / 390 KB 红线 %d)'
          % (tot, 310 * 1024, 390 * 1024))
    print('CRLF %d / BOM %s / 控制字符 %s / U+FFFD %d'
          % (kb.count(b'\r\n'), kb[:3] == b'\xef\xbb\xbf',
             [c for c in txt if ord(c) < 0x20 and c not in '\n\t'], txt.count('\ufffd')))
    for bad in ('PRINTF', 'printf', 'fprintf', 'stdio', 'stderr', 'getenv', 'cout'):
        assert bad not in txt, '违禁 token: ' + bad
    assert txt.count('RadiusRunSegVecF32') == 1   # 只许留在文首说明里
    assert txt.count('RadiusTile4Scan') == 4, txt.count('RadiusTile4Scan')   # 文首 1 + 定义 1 + 调用 2
    for t in ('RadiusSmallDirect', 'RadiusUbDirect', 'RadiusGlobalCSR', 'RadiusQueryCells'):
        assert t in txt, '误删了活臂: ' + t
    print('RESULT: OK')
    return 0


sys.exit(main())
