# -*- coding: utf-8 -*-
# =====================================================================
# [v2096-c6-ubfold-kpad32] 打包器
#
# 从父包 `v2072-t11-combo` **逐字节**复制 4 个文件，只把
#   `op_kernel/radius.cpp` 里 `RadiusUbDirect<,>` 这**一个函数**（含它的注释块）整段替换成
#   `_fn_v2096.txt`（M1：4-Query 全平面折叠 + `Gather` 查询广播；M2：慢路命中槽批量向量写）。
#   另 3 个文件（op_host/radius.cpp、radius_tiling.h、tiling_key_radius.h）**一个字节都不碰**。
#
# 硬纪律：所有输出 `newline='\n'`（Windows 上默认换行会被 pre_submit 的 A6 整包拦下）。
# 用法：python -X utf8 -B build/v2096_gate/build_v2096.py
# =====================================================================
import hashlib
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
PKG_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2096-c6-ubfold-kpad32')
FN = os.path.join(HERE, '_fn_v2096.txt')
DRV_SRC = os.path.join(ROOT, 'build', 'v2092_gate', 'drv2092.cpp')
DRV_DST = os.path.join(HERE, 'drv2096.cpp')
STUB_SRC = os.path.join(ROOT, 'build', 'v2092_gate', '_sortstub.h')
STUB_DST = os.path.join(HERE, '_sortstub.h')

SIG = '__aicore__ inline bool RadiusUbDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
ENDLN = '#endif  // RADIUS_HAVE_VEC'
FROZEN = [os.path.join('op_host', 'radius.cpp'),
          os.path.join('op_kernel', 'radius_tiling.h'),
          os.path.join('op_kernel', 'tiling_key_radius.h')]
KERNEL = os.path.join('op_kernel', 'radius.cpp')
MAXTOT = 399360

PROBE = '''#ifdef V2096_MPROBE
    fprintf(stderr, "PROBE q=%lld m1grp=%lld m1lane=%lld fastq=%lld slowq=%lld m2chunk=%lld m2selv=%lld m2nh=%lld m2vec=%lld m2tail=%lld\\n",
            g_p296_q, g_p296_m1grp, g_p296_m1lane, g_p296_fastq, g_p296_slowq, g_p296_m2chunk,
            g_p296_m2selv, g_p296_m2nh, g_p296_m2vec, g_p296_m2tail);
#endif'''


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def main():
    os.makedirs(os.path.join(PKG_CHILD, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(PKG_CHILD, 'op_host'), exist_ok=True)

    # ---- 1) 3 个冻结文件：二进制逐字节复制 ----
    for rel in FROZEN:
        with io.open(os.path.join(PKG_PARENT, rel), 'rb') as f:
            b = f.read()
        with io.open(os.path.join(PKG_CHILD, rel), 'wb') as f:
            f.write(b)
        assert md5(os.path.join(PKG_CHILD, rel)) == md5(os.path.join(PKG_PARENT, rel)), rel

    # ---- 2) 内核：只换 `RadiusUbDirect` 这一段 ----
    ps = rd(os.path.join(PKG_PARENT, KERNEL))
    assert '\r' not in ps
    fn = rd(FN).replace('\r\n', '\n').replace('\r', '\n')
    assert '\r' not in fn
    fn = fn.rstrip('\n')
    assert fn.endswith('}'), '函数文本必须以 } 结尾'

    lines = ps.split('\n')
    si = [i for i, l in enumerate(lines) if l.startswith(SIG)]
    assert len(si) == 1, '签名行命中 %d 次' % len(si)
    si = si[0]
    sj = si
    if sj - 1 >= 0 and lines[sj - 1].startswith('template <'):
        sj -= 1            # 函数签名的 `template <int DD, bool FP16>` 一并换掉
    while sj - 1 >= 0 and lines[sj - 1].lstrip().startswith('//'):
        sj -= 1
    ei = [i for i in range(si, len(lines)) if lines[i].startswith(ENDLN)]
    assert ei, '找不到函数结束锚点'
    ei = ei[0]
    old = '\n'.join(lines[sj:ei])
    assert 'RadiusUbDirect' in old and old.count('__aicore__') == 1, '替换区边界可疑'
    assert old.count('template <') == 1, '替换区跨了多个 template'
    prefix = '\n'.join(lines[:sj]) + '\n'
    suffix = '\n'.join(lines[ei:])
    new = prefix + fn + '\n' + suffix
    wr(os.path.join(PKG_CHILD, KERNEL), new)

    # ---- 3) 驱动：只改探针块（globals g_p296_* + V2096_MPROBE）----
    d = rd(DRV_SRC)
    d2, nsub = re.subn(r'#ifdef V2092_MPROBE.*?#endif', lambda m: PROBE, d, count=1, flags=re.S)
    assert nsub == 1, '驱动探针块未命中'
    wr(DRV_DST, d2)
    with io.open(STUB_SRC, 'rb') as f:
        b = f.read()
    with io.open(STUB_DST, 'wb') as f:
        f.write(b)

    # ---- 4) 自检 ----
    print('child = %s' % PKG_CHILD)
    tot = 0
    bad = 0
    for rel in [KERNEL] + FROZEN:
        p = os.path.join(PKG_CHILD, rel)
        b = io.open(p, 'rb').read()
        crlf = b.count(b'\r\n')
        tot += len(b)
        bad += crlf
        print('  %-32s %7d B  CRLF=%d  md5=%s' % (rel.replace('\\', '/'), len(b), crlf, hashlib.md5(b).hexdigest()[:12]))
    print('  total = %d B (< %d : %s)   CRLF total = %d' % (tot, MAXTOT, 'OK' if tot < MAXTOT else '[X]', bad))
    assert bad == 0, 'CRLF 非零'
    assert tot < MAXTOT, '超 390 KB'
    for rel in FROZEN:
        assert md5(os.path.join(PKG_CHILD, rel)) == md5(os.path.join(PKG_PARENT, rel))
    # 函数外逐字节相同（前缀/后缀 = 父包原样拷贝，此处独立复核）
    cs = rd(os.path.join(PKG_CHILD, KERNEL))
    pi, pj = len(prefix), len(ps) - len(suffix)
    ci, cj = len(prefix), len(cs) - len(suffix)
    print('  函数外相同：前缀 %s / 后缀 %s（父函数区 %d B → 子 %d B）'
          % ('OK' if cs[:ci] == ps[:pi] else '[X]', 'OK' if cs[cj:] == ps[pj:] else '[X]',
             len(ps[pi:pj].encode('utf-8')), len(cs[ci:cj].encode('utf-8'))))
    assert cs[:ci] == ps[:pi] and cs[cj:] == ps[pj:]
    assert cs.count('// ======== [v2096 ') == 1
    assert cs.count('// ======== [v1982 · 模块 M3]') == 0
    assert 'yi.GetValue' in cs  # 慢路仍用（yy0/yy1），确认没把慢路一起删了
    print('BUILD OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
